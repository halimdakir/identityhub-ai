import asyncio
import logging

import pytest

pytest.importorskip("mcp", reason="Model-selected MCP tests require the optional MCP lock")
pytest.importorskip("httpx", reason="Model-selected MCP tests require the optional HTTPX lock")

from identityhub_ai.mcp_adapter import client as adapter
from identityhub_ai.providers.fake_provider import FakeProvider
from identityhub_ai.tools.ticket_lookup import TicketLookupAnswer, TicketLookupArguments
from identityhub_ai.tools.ticket_lookup_workflow import TicketLookupWorkflow

pytestmark = pytest.mark.asyncio

_LOOKUP = '{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042"}}'
_QUESTION = "What is the status of ticket T-1042?"
_LOGGER = "identityhub_ai.ticket_lookup_workflow"


@pytest.mark.parametrize(("http_status", "body", "expected"), [
    pytest.param(
        200, b'{"ticket_id":"T-1042","status":"CLOSED"}',
        TicketLookupAnswer(ticket_id="T-1042", status="CLOSED"), id="found",
    ),
    pytest.param(
        404, b'{"code":"TICKET_UNAVAILABLE"}',
        TicketLookupAnswer(ticket_id="T-1042", status=None), id="unavailable",
    ),
])
async def test_model_selected_read_uses_mcp_and_java_status(
    caplog: pytest.LogCaptureFixture, http_status: int, body: bytes,
    expected: TicketLookupAnswer,
) -> None:
    caplog.set_level(logging.INFO, logger=_LOGGER)
    requests: list[bytes] = []

    async def reply(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            requests.append(await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 2))
            headers = (
                f"HTTP/1.1 {http_status} {'OK' if http_status == 200 else 'Not Found'}\r\n"
                "Content-Type: application/json\r\n"
                f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
            )
            writer.write(headers.encode("ascii") + body)
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    async with await asyncio.start_server(reply, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]

        async def read_ticket(arguments: TicketLookupArguments):
            return await adapter.lookup_ticket(arguments, java_port=port)

        result = await TicketLookupWorkflow(FakeProvider(_LOOKUP), read_ticket).run(_QUESTION)

    request, = requests
    assert request.startswith(b"GET /api/v1/tickets/T-1042 HTTP/1.1\r\n")
    assert result == expected
    event, = [record for record in caplog.records if record.name == _LOGGER]
    assert (event.outcome, event.provider_attempts, event.lookup_attempts) == (
        "unavailable" if expected.status is None else "success", 1, 1,
    )
