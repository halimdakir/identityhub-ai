import asyncio
import logging
import socket
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

pytest.importorskip("mcp", reason="Java-backed MCP tests require the optional MCP lock")
pytest.importorskip("httpx", reason="Java-backed MCP tests require the optional HTTPX lock")

from identityhub_ai.errors import TicketLookupExecutionError
from identityhub_ai.mcp_adapter import client as adapter
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult

pytestmark = pytest.mark.asyncio

_ARGUMENTS = TicketLookupArguments(ticket_id="T-1042")


async def test_stdio_child_discovery_and_lookup_use_the_selected_loopback_port() -> None:
    requests: list[bytes] = []

    async def reply(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            requests.append(await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2))
            # Use a status different from the in-memory fixture for this ticket.
            body = b'{"ticket_id":"T-1042","status":"CLOSED"}'
            headers = (
                "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            )
            writer.write(headers.encode("ascii") + body)
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async with await asyncio.start_server(reply, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        result = await adapter.lookup_ticket(_ARGUMENTS, java_port=port)

    assert result == TicketLookupResult(ticket_id="T-1042", status="CLOSED")
    request, = requests
    assert request.startswith(b"GET /api/v1/tickets/T-1042 HTTP/1.1\r\n")


async def test_unreachable_java_is_a_tool_failure_over_stdio(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger=adapter.__name__)
    with socket.socket() as reserved_port:
        # Reserve a port without listening so no other server can answer the test request.
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            reserved_port.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        reserved_port.bind(("127.0.0.1", 0))
        with pytest.raises(TicketLookupExecutionError, match=r"^Ticket lookup failed\.$"):
            await adapter.lookup_ticket(_ARGUMENTS, java_port=reserved_port.getsockname()[1])

    event, = [record for record in caplog.records if record.name == adapter.__name__]
    assert event.outcome == "tool_error" and event.tool_attempts == 1


@pytest.mark.parametrize("port", [False, "8080", 0, 65_536])
async def test_invalid_java_port_never_starts_stdio(port: int, monkeypatch: pytest.MonkeyPatch) -> None:
    open_client = Mock()
    monkeypatch.setattr(adapter, "_open_ticket_lookup_client", open_client)

    with pytest.raises(ValueError, match="Java lookup port"):
        await adapter.lookup_ticket(_ARGUMENTS, java_port=port)

    open_client.assert_not_called()


async def test_stdio_entry_point_rejects_an_invalid_port_without_serving() -> None:
    child = await asyncio.create_subprocess_exec(
        sys.executable, "-E", "-s", "-B", "-m", "identityhub_ai.mcp_adapter.server", "--java-port", "0",
        cwd=Path(adapter.__file__).resolve().parents[2],
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(child.communicate(), 10)
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()

    assert child.returncode == 2
    assert stdout == b""
    assert b"--java-port must be from 1 to 65535" in stderr
