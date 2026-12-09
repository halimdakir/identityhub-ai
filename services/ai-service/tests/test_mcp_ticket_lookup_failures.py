import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, TextIO
from uuid import UUID

import pytest

pytest.importorskip("mcp", reason="MCP adapter tests require the optional MCP lock")

import anyio
from anyio.abc import Process
from mcp import StdioServerParameters, stdio_client, types
from mcp.client.stdio import TransportStreams
from pydantic import ValidationError

from identityhub_ai.errors import TicketLookupExecutionError, TicketLookupTimeoutError
from identityhub_ai.mcp_adapter import client as adapter
from identityhub_ai.mcp_adapter.contracts import TicketLookupLimits
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments


_ARGUMENTS = TicketLookupArguments(ticket_id="T-1042")
_PEER = Path(__file__).with_name("fixtures") / "mcp_ticket_peer.py"
StartPeer = Callable[[str], tuple[Path, list[Process]]]


@pytest.fixture
def start_peer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> StartPeer:
    trace = tmp_path / "requests.txt"
    children: list[Process] = []
    open_process = anyio.open_process

    def select(scenario: str) -> tuple[Path, list[Process]]:
        async def launch(command: list[str], **kwargs: Any) -> Process:
            assert command[-2:] == ["-m", "identityhub_ai.mcp_adapter.server"]
            child = await open_process([*command[:-2], str(_PEER), scenario, str(trace)], **kwargs)
            children.append(child)
            return child

        monkeypatch.setattr(anyio, "open_process", launch)
        return trace, children

    return select


@pytest.mark.asyncio
@pytest.mark.parametrize(("scenario", "outcome"), [
    ("wrong-id", "invalid_result"),
    ("poisoned-status", "invalid_result"),
    ("poisoned-text", "invalid_result"),
    ("oversized", "invalid_result"),
    ("oversized-frame", "protocol_error"),
    ("tool-error", "tool_error"),
])
async def test_bad_reply_fails_after_one_call_and_redacts_diagnostics(
    start_peer: StartPeer, scenario: str, outcome: str,
    caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str],
) -> None:
    trace, children = start_peer(scenario)
    caplog.set_level(logging.INFO)
    with pytest.raises(TicketLookupExecutionError, match=r"^Ticket lookup failed\.$"):
        await adapter.lookup_ticket(_ARGUMENTS)

    call, = trace.read_text(encoding="utf-8").splitlines()
    assert call.startswith("call ")
    child, = children
    assert child.returncode == 0
    event, = [rec for rec in caplog.records if rec.name == adapter.__name__]
    assert event.msg == "mcp_ticket_lookup_finished"
    assert event.outcome == outcome and event.tool_attempts == 1
    assert UUID(event.request_id).version == 4 and event.elapsed_ms >= 0
    output = capfd.readouterr()
    for private in ("synthetic-private-diagnostic", "T-1042", "T-1043", "AtlasCo"):
        assert private not in caplog.text + str(event.__dict__) + output.err + output.out


@pytest.mark.asyncio
@pytest.mark.parametrize("end", ["timeout", "caller-cancel"])
async def test_pending_call_cancels_the_matching_request_and_reaps_the_child(
    start_peer: StartPeer, end: str, caplog: pytest.LogCaptureFixture,
) -> None:
    trace, children = start_peer("wait")
    caplog.set_level(logging.INFO, logger=adapter.__name__)
    limits = TicketLookupLimits(timeout_seconds=6 if end == "timeout" else 30)
    async with asyncio.timeout(12):
        if end == "timeout":
            with pytest.raises(TicketLookupTimeoutError, match=r"^Ticket lookup timed out\.$"):
                await adapter.lookup_ticket(_ARGUMENTS, limits=limits)
        else:
            async with asyncio.TaskGroup() as group:
                task = group.create_task(adapter.lookup_ticket(_ARGUMENTS, limits=limits))
                while not trace.exists():
                    await asyncio.sleep(0.01)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task

    call, cancel = trace.read_text(encoding="utf-8").splitlines()
    assert call.startswith("call ")
    assert cancel == call.replace("call ", "cancel ")
    child, = children
    assert child.returncode == 0
    event, = [rec for rec in caplog.records if rec.name == adapter.__name__]
    assert event.outcome == ("cancelled" if end == "caller-cancel" else "timeout")
    assert event.tool_attempts == 1


@pytest.mark.asyncio
async def test_cancellation_during_transport_exit_waits_for_child_cleanup(
    start_peer: StartPeer, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, children = start_peer("valid")
    closing, release, closed = asyncio.Event(), asyncio.Event(), asyncio.Event()

    @asynccontextmanager
    async def pause_before_close(params: StdioServerParameters, errlog: TextIO) -> AsyncIterator[TransportStreams]:
        async with stdio_client(params, errlog=errlog) as streams:
            yield streams
            closing.set()
            await release.wait()
        closed.set()

    monkeypatch.setattr(adapter, "stdio_client", pause_before_close)
    async with asyncio.timeout(12), asyncio.TaskGroup() as group:
        task = group.create_task(adapter.lookup_ticket(_ARGUMENTS, limits=TicketLookupLimits(timeout_seconds=30)))
        try:
            await closing.wait()
            task.cancel()
            await asyncio.sleep(0)
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task

    child, = children
    assert closed.is_set() and child.returncode == 0


def test_complete_result_limit_counts_utf8_bytes_at_the_boundary() -> None:
    reply = types.CallToolResult(content=[], structured_content={"ticket": None}, _meta={"label": "é"})
    length = len(reply.model_dump_json(by_alias=True).encode("utf-8"))
    assert adapter._read_result(reply, _ARGUMENTS, length) is None
    with pytest.raises(TicketLookupExecutionError):
        adapter._read_result(reply, _ARGUMENTS, length - 1)


@pytest.mark.parametrize("settings", [
    {"timeout_seconds": 0}, {"timeout_seconds": float("inf")}, {"max_result_bytes": True},
])
def test_rejects_invalid_local_limits(settings: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        TicketLookupLimits.model_validate(settings)
