"""Run the model-selected ticket read across real Java and MCP processes.

This check is separate from the offline pytest suite. It requires the executable
enterprise API JAR and a Java 25 runtime. From the repository root:

    .\\services\\ai-service\\.venv\\Scripts\\python.exe -I -B tests/e2e/model_selected_ticket_read.py

Set JAVA_HOME to the pinned Java 25 JDK or pass --java. The check starts the
fixture API on an ephemeral loopback port, uses the real MCP stdio client and a
deterministic provider, then verifies access outcomes, cancellation and failure
handling, rejected proposals and process cleanup.
"""

import argparse
import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from collections import deque
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[2]
_SERVICE_SRC = _ROOT / "services" / "ai-service" / "src"
sys.path.insert(0, str(_SERVICE_SRC))

try:
    import anyio
    import httpx  # noqa: F401  # The MCP server child needs HTTPX for the Java backend.
    from identityhub_ai.errors import InvalidModelResponseError, TicketLookupExecutionError
    from identityhub_ai.mcp_adapter import client as mcp_client
    from identityhub_ai.providers.fake_provider import FakeProvider
    from identityhub_ai.tools.ticket_lookup import (
        TicketLookupAnswer,
        TicketLookupArguments,
        TicketLookupResult,
    )
    from identityhub_ai.tools.ticket_lookup_workflow import TicketLookupWorkflow
except ModuleNotFoundError as error:
    raise SystemExit(
        "Install the optional MCP and HTTPX dependencies in the service environment."
    ) from error

_STARTUP_TIMEOUT_SECONDS = 60.0
_SHUTDOWN_TIMEOUT_SECONDS = 10.0
_EXIT_TIMEOUT_SECONDS = 5.0
_PORT_CLOSE_TIMEOUT_SECONDS = 15.0
_SERVER_MODULE = "identityhub_ai.mcp_adapter.server"
_WORKFLOW_LOGGER = "identityhub_ai.ticket_lookup_workflow"
# T-1043 is forbidden for the AtlasCo caller, T-2042 belongs to another tenant
# and T-9999 is missing. Both backends return unavailable for all three cases.
_ACCESS_CASES = (
    ("T-1042", "OPEN"),
    ("T-1043", None),
    ("T-2042", None),
    ("T-9999", None),
)
_STARTED_PATTERN = re.compile(r"Tomcat started on port (\d+) \(http\)")

TicketReader = Callable[[TicketLookupArguments], Awaitable[TicketLookupResult | None]]
OpenProcess = Callable[..., Awaitable[Any]]


class _Audit(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.INFO)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class _McpRecorder:
    """Record the real server child without replacing the transport."""

    def __init__(self) -> None:
        self.processes: list[Any] = []
        self.commands: list[list[str]] = []
        self._open_process: OpenProcess | None = None

    def install(self) -> None:
        self._open_process = anyio.open_process

        async def record(*args: Any, **kwargs: Any) -> Any:
            assert self._open_process is not None
            process = await self._open_process(*args, **kwargs)
            command = args[0] if args else kwargs["command"]
            self.commands.append([str(part) for part in command])
            self.processes.append(process)
            return process

        anyio.open_process = record

    def restore(self) -> None:
        if self._open_process is not None:
            anyio.open_process = self._open_process
            self._open_process = None


def _expect(actual: object, expected: object, message: str) -> None:
    if actual != expected:
        raise RuntimeError(f"{message}: expected {expected!r}, got {actual!r}.")


def _events(audit: _Audit, logger_name: str) -> logging.LogRecord:
    records = [record for record in audit.records if record.name == logger_name]
    _expect(len(records), 1, f"{logger_name} event count")
    return records[0]


def _reader(port: int) -> TicketReader:
    async def read_ticket(arguments: TicketLookupArguments) -> TicketLookupResult | None:
        return await mcp_client.lookup_ticket(arguments, java_port=port)

    return read_ticket


def _proposal(ticket_id: str) -> str:
    return json.dumps(
        {"decision": "lookup_ticket", "arguments": {"ticket_id": ticket_id}},
        separators=(",", ":"),
    )


async def _read_java_port(child: Any) -> int:
    assert child.stdout is not None
    tail: deque[str] = deque(maxlen=20)

    async def wait_for_port() -> int:
        while line := await child.stdout.readline():
            text = line.decode("utf-8", "replace").rstrip()
            tail.append(text)
            match = _STARTED_PATTERN.search(text)
            if match:
                return int(match.group(1))
        raise RuntimeError(
            f"Java exited with code {child.returncode} before reporting a listening port. "
            f"Last output: {' | '.join(tail) or '(none)'}."
        )

    try:
        return await asyncio.wait_for(wait_for_port(), _STARTUP_TIMEOUT_SECONDS)
    except TimeoutError:
        raise RuntimeError(
            f"Java did not report a listening port within {_STARTUP_TIMEOUT_SECONDS:.0f} seconds. "
            f"Last output: {' | '.join(tail) or '(none)'}."
        ) from None


async def _drain_output(stream: Any) -> None:
    while await stream.readline():
        pass


async def _start_java(java: Path, jar: Path, work: Path) -> tuple[Any, int]:
    home, tmp = work / "home", work / "tmp"
    home.mkdir()
    tmp.mkdir()
    child = await asyncio.create_subprocess_exec(
        str(java),
        f"-Duser.home={home}",
        f"-Djava.io.tmpdir={tmp}",
        "-jar",
        str(jar),
        "--spring.profiles.active=synthetic",
        "--server.port=0",
        "--spring.main.banner-mode=off",
        cwd=work,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.STDOUT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        port = await _read_java_port(child)
    except BaseException:
        await _stop_java(child)
        raise
    print(f"Java fixture API listening on 127.0.0.1:{port}.")
    return child, port


async def _stop_java(child: Any) -> None:
    if child.returncode is not None:
        return
    try:
        child.terminate()
    except ProcessLookupError:
        pass
    try:
        await asyncio.wait_for(child.wait(), _SHUTDOWN_TIMEOUT_SECONDS)
    except TimeoutError:
        child.kill()
        await asyncio.wait_for(child.wait(), _SHUTDOWN_TIMEOUT_SECONDS)


async def _wait_for_port_closed(port: int) -> None:
    # Windows can take several seconds to report refusal after the listener exits.
    # Use one bounded attempt so a short per-attempt timeout cannot mask the refusal.
    try:
        async with asyncio.timeout(_PORT_CLOSE_TIMEOUT_SECONDS):
            _, writer = await asyncio.open_connection("127.0.0.1", port)
    except ConnectionRefusedError:
        return
    except TimeoutError:
        raise RuntimeError(
            f"Loopback port {port} did not refuse connections within "
            f"{_PORT_CLOSE_TIMEOUT_SECONDS:.0f} seconds."
        ) from None
    else:
        writer.close()
        await writer.wait_closed()
        raise RuntimeError(f"Loopback port {port} is still accepting connections.")


async def _wait_for_mcp_exit(process: Any) -> None:
    if process.returncode is None:
        try:
            await asyncio.wait_for(process.wait(), _EXIT_TIMEOUT_SECONDS)
        except TimeoutError:
            raise RuntimeError("An MCP server child did not exit after its request.") from None
    _expect(process.returncode, 0, "MCP server child exit code")


async def _stop_mcp_children(processes: list[Any]) -> None:
    """Terminate any MCP child that survived a failed verification."""
    for process in processes:
        if process.returncode is not None:
            continue
        try:
            process.terminate()
        except ProcessLookupError:
            continue
        try:
            await asyncio.wait_for(process.wait(), _EXIT_TIMEOUT_SECONDS)
        except TimeoutError:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            try:
                await asyncio.wait_for(process.wait(), _EXIT_TIMEOUT_SECONDS)
            except TimeoutError:
                print(
                    "Warning: an MCP server child survived cleanup.",
                    file=sys.stderr,
                )


async def _run_access_cases(
    port: int, recorder: _McpRecorder, audit: _Audit,
) -> None:
    for ticket_id, status in _ACCESS_CASES:
        audit.records.clear()
        before = len(recorder.processes)
        provider = FakeProvider(_proposal(ticket_id))
        answer = await TicketLookupWorkflow(provider, _reader(port)).run(
            f"What is the status of ticket {ticket_id}?",
        )
        _expect(
            answer,
            TicketLookupAnswer(ticket_id=ticket_id, status=status),
            f"{ticket_id} answer",
        )
        _expect(provider.call_count, 1, f"{ticket_id} provider attempts")
        outcome = "unavailable" if status is None else "success"
        workflow_event = _events(audit, _WORKFLOW_LOGGER)
        _expect(workflow_event.outcome, outcome, f"{ticket_id} workflow outcome")
        _expect(workflow_event.provider_attempts, 1, f"{ticket_id} workflow provider attempts")
        _expect(workflow_event.lookup_attempts, 1, f"{ticket_id} workflow lookup attempts")
        adapter_event = _events(audit, mcp_client.__name__)
        _expect(adapter_event.outcome, outcome, f"{ticket_id} MCP outcome")
        _expect(adapter_event.tool_attempts, 1, f"{ticket_id} MCP attempts")
        _expect(len(recorder.processes), before + 1, f"{ticket_id} MCP child count")
        await _wait_for_mcp_exit(recorder.processes[-1])
        print(f"{ticket_id}: {outcome} ({answer.text})")


async def _run_cancelled_lookup_case(
    port: int, recorder: _McpRecorder, audit: _Audit,
) -> None:
    audit.records.clear()
    before = len(recorder.processes)
    provider = FakeProvider(_proposal("T-1042"))
    lookup_started = asyncio.Event()

    async def read_ticket(arguments: TicketLookupArguments) -> TicketLookupResult | None:
        lookup_started.set()
        return await mcp_client.lookup_ticket(arguments, java_port=port)

    task = asyncio.create_task(
        TicketLookupWorkflow(provider, read_ticket).run(
            "What is the status of ticket T-1042?",
        ),
    )
    try:
        async with asyncio.timeout(_STARTUP_TIMEOUT_SECONDS):
            await asyncio.wait_for(lookup_started.wait(), _EXIT_TIMEOUT_SECONDS)
            while len(recorder.processes) == before:
                await asyncio.sleep(0.01)
        task.cancel()
        try:
            await asyncio.wait_for(task, _EXIT_TIMEOUT_SECONDS)
        except asyncio.CancelledError:
            pass
        else:
            raise RuntimeError("A cancelled lookup completed normally.")
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    _expect(provider.call_count, 1, "Cancelled lookup provider attempts")
    _expect(len(recorder.processes), before + 1, "Cancelled lookup MCP child count")
    await _wait_for_mcp_exit(recorder.processes[-1])
    workflow_event = _events(audit, _WORKFLOW_LOGGER)
    _expect(workflow_event.outcome, "cancelled", "Cancelled lookup workflow outcome")
    _expect(workflow_event.provider_attempts, 1, "Cancelled lookup provider attempts")
    _expect(workflow_event.lookup_attempts, 1, "Cancelled lookup lookup attempts")
    print("Cancelled lookup: MCP child exited after cleanup.")


async def _run_rejected_proposal_case(
    port: int, recorder: _McpRecorder, audit: _Audit,
) -> None:
    audit.records.clear()
    before = len(recorder.processes)
    provider = FakeProvider(_proposal("T-2042"))
    try:
        await TicketLookupWorkflow(provider, _reader(port)).run(
            "What is the status of ticket T-1042?",
        )
    except InvalidModelResponseError as error:
        _expect(str(error), "Model response is invalid.", "Fixed invalid-response failure")
    else:
        raise RuntimeError("A proposal for a different ticket was not rejected.")

    _expect(provider.call_count, 1, "Rejected proposal provider attempts")
    _expect(len(recorder.processes), before, "Rejected proposal MCP child count")
    workflow_event = _events(audit, _WORKFLOW_LOGGER)
    _expect(workflow_event.outcome, "invalid_response", "Rejected proposal workflow outcome")
    _expect(workflow_event.provider_attempts, 1, "Rejected proposal provider attempts")
    _expect(workflow_event.lookup_attempts, 0, "Rejected proposal lookup attempts")
    print("Rejected proposal: no MCP child launched.")


async def _run_failure_case(
    port: int, recorder: _McpRecorder, audit: _Audit,
) -> None:
    audit.records.clear()
    before = len(recorder.processes)
    provider = FakeProvider(_proposal("T-1042"))
    try:
        await TicketLookupWorkflow(provider, _reader(port)).run(
            "What is the status of ticket T-1042?",
        )
    except TicketLookupExecutionError as error:
        _expect(str(error), "Ticket lookup failed.", "Fixed lookup failure")
    else:
        raise RuntimeError("A stopped Java API did not produce a fixed lookup failure.")

    workflow_event = _events(audit, _WORKFLOW_LOGGER)
    _expect(workflow_event.outcome, "lookup_error", "Failure workflow outcome")
    _expect(workflow_event.provider_attempts, 1, "Failure workflow provider attempts")
    _expect(workflow_event.lookup_attempts, 1, "Failure workflow lookup attempts")
    adapter_event = _events(audit, mcp_client.__name__)
    _expect(adapter_event.outcome, "tool_error", "Failure MCP outcome")
    _expect(adapter_event.tool_attempts, 1, "Failure MCP attempts")
    _expect(len(recorder.processes), before + 1, "Failure MCP child count")
    await _wait_for_mcp_exit(recorder.processes[-1])
    print("Stopped Java API: fixed lookup failure after one MCP attempt.")


def _verify_launches(recorder: _McpRecorder, port: int) -> None:
    _expect(len(recorder.processes), len(_ACCESS_CASES) + 2, "Total MCP child count")
    for command in recorder.commands:
        _expect(
            command[1:6],
            ["-E", "-s", "-B", "-m", _SERVER_MODULE],
            "MCP server command",
        )
        _expect(command[6:], ["--java-port", str(port)], "MCP Java port selection")
    _expect(
        all(process.returncode == 0 for process in recorder.processes),
        True,
        "MCP child cleanup",
    )


async def _check(java: Path, jar: Path) -> None:
    recorder, audit = _McpRecorder(), _Audit()
    loggers = [logging.getLogger(_WORKFLOW_LOGGER), logging.getLogger(mcp_client.__name__)]
    previous_levels = [(logger, logger.level) for logger in loggers]
    for logger in loggers:
        logger.setLevel(logging.INFO)
        logger.addHandler(audit)

    recorder.install()
    try:
        with tempfile.TemporaryDirectory(prefix="identityhub-java-") as temp:
            child, port = await _start_java(java, jar, Path(temp))
            drain = asyncio.create_task(_drain_output(child.stdout))
            try:
                await _run_access_cases(port, recorder, audit)
                await _run_cancelled_lookup_case(port, recorder, audit)
                await _run_rejected_proposal_case(port, recorder, audit)
            finally:
                await _stop_java(child)
                try:
                    await asyncio.wait_for(drain, _EXIT_TIMEOUT_SECONDS)
                except TimeoutError:
                    drain.cancel()
                    await asyncio.gather(drain, return_exceptions=True)
            await _wait_for_port_closed(port)
            print(f"Java child reaped; loopback port {port} is closed.")
            await _run_failure_case(port, recorder, audit)
            _verify_launches(recorder, port)
    finally:
        try:
            await _stop_mcp_children(recorder.processes)
        finally:
            recorder.restore()
            for logger, level in previous_levels:
                logger.removeHandler(audit)
                logger.setLevel(level)


def _resolve_java(parser: argparse.ArgumentParser, value: str | None) -> Path:
    if value is not None:
        candidate = Path(value)
    elif os.environ.get("JAVA_HOME"):
        candidate = Path(os.environ["JAVA_HOME"]) / "bin" / ("java.exe" if os.name == "nt" else "java")
    else:
        found = shutil.which("java")
        if found is None:
            parser.error("Java was not found. Set JAVA_HOME or pass --java.")
        candidate = Path(found)
    if not candidate.is_file():
        parser.error(f"Java executable not found at {candidate}. Set JAVA_HOME or pass --java.")
    return candidate.resolve()


def main() -> int:
    parser = argparse.ArgumentParser(description="Check the Java and MCP ticket read across processes.")
    parser.add_argument("--java", help="Path to the pinned Java 25 executable.")
    parser.add_argument(
        "--jar",
        type=Path,
        default=_ROOT / "services" / "enterprise-api" / "target" / "enterprise-api-0.1.0.jar",
        help="Path to the executable enterprise API JAR.",
    )
    options = parser.parse_args()
    java = _resolve_java(parser, options.java)
    jar = options.jar.expanduser().resolve()
    if not jar.is_file():
        parser.error(
            f"Executable JAR not found at {jar}. Build it first; see "
            "docs/decisions/0011-enterprise-ticket-api.md."
        )

    try:
        asyncio.run(_check(java, jar))
    except (OSError, RuntimeError) as error:
        print(f"Cross-process ticket read check failed: {error}", file=sys.stderr)
        return 1
    print("Cross-process ticket read check passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
