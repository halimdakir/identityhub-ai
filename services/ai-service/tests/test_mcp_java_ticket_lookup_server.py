import pytest

pytest.importorskip("mcp", reason="Java-backed MCP tests require the optional MCP lock")
httpx = pytest.importorskip("httpx", reason="Java-backed MCP tests require the optional HTTPX lock")

from mcp import Client, MCPError, types

from identityhub_ai.mcp_adapter.contracts import TicketLookupResponse
from identityhub_ai.mcp_adapter.server import create_java_ticket_lookup_server
from identityhub_ai.tools.java_ticket_lookup import JavaTicketLookup, JavaTicketLookupConfig
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments

pytestmark = pytest.mark.asyncio

_ARGUMENTS = {"ticket_id": "T-1042"}


def _client(transport: httpx.MockTransport) -> Client:
    lookup = JavaTicketLookup(JavaTicketLookupConfig(port=12345), transport=transport)
    return Client(create_java_ticket_lookup_server(lookup), mode="2026-07-28", read_timeout_seconds=5)


async def test_java_backend_advertises_the_existing_read_only_contract() -> None:
    def handle(_request: httpx.Request) -> httpx.Response:
        pytest.fail("Discovery must not call Java")

    async with _client(httpx.MockTransport(handle)) as client:
        tool, = (await client.list_tools()).tools

    assert tool.name == "lookup_ticket"
    assert tool.input_schema == TicketLookupArguments.model_json_schema()
    assert tool.output_schema == TicketLookupResponse.model_json_schema()
    assert tool.annotations is not None and tool.annotations.read_only_hint is True


@pytest.mark.parametrize(("http_status", "body", "ticket"), [
    pytest.param(200, {"ticket_id": "T-1042", "status": "CLOSED"},
                 {"ticket_id": "T-1042", "status": "CLOSED"}, id="found"),
    pytest.param(404, {"code": "TICKET_UNAVAILABLE"}, None, id="unavailable"),
])
async def test_java_result_is_authoritative(
    http_status: int, body: dict[str, str], ticket: dict[str, str] | None,
) -> None:
    requests: list[httpx.Request] = []

    async def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(http_status, json=body)

    async with _client(httpx.MockTransport(handle)) as client:
        result = await client.call_tool("lookup_ticket", _ARGUMENTS)

    request, = requests
    assert request.method == "GET"
    assert str(request.url) == "http://127.0.0.1:12345/api/v1/tickets/T-1042"
    assert result.is_error is False
    assert result.structured_content == {"ticket": ticket}


@pytest.mark.parametrize("reply", [
    pytest.param(httpx.ConnectError("synthetic backend detail"), id="connection-error"),
    pytest.param(httpx.Response(503, text="synthetic backend detail"), id="java-error"),
    pytest.param(httpx.Response(200, json={"ticket_id": "T-1043", "status": "OPEN"}), id="wrong-ticket"),
])
async def test_java_failure_is_a_fixed_tool_error_without_fallback(
    reply: httpx.Response | httpx.HTTPError, caplog: pytest.LogCaptureFixture,
) -> None:
    attempts = 0

    def handle(_request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if isinstance(reply, httpx.HTTPError):
            raise reply
        return reply

    async with _client(httpx.MockTransport(handle)) as client:
        # The in-memory backend can return T-1042. A fallback would turn this failure into success.
        result = await client.call_tool("lookup_ticket", _ARGUMENTS)

    assert attempts == 1
    assert result.is_error is True and result.structured_content is None
    assert result.content == [types.TextContent(type="text", text="Ticket lookup failed.")]
    assert "synthetic backend detail" not in caplog.text


async def test_unsupported_tool_and_caller_scope_never_reach_java() -> None:
    def handle(_request: httpx.Request) -> httpx.Response:
        pytest.fail("Invalid tool calls must not reach Java")

    async with _client(httpx.MockTransport(handle)) as client:
        with pytest.raises(MCPError, match=r"^Unknown tool\.$"):
            await client.call_tool("other_tool", _ARGUMENTS)
        result = await client.call_tool("lookup_ticket", {**_ARGUMENTS, "tenant_id": "BorealWorks"})

    assert result.is_error is True
    assert result.content == [types.TextContent(type="text", text="Invalid ticket lookup arguments.")]
