from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest

pytest.importorskip("mcp", reason="MCP adapter tests require the optional MCP lock")

import anyio
from anyio.abc import Process
from mcp import types

from identityhub_ai.errors import InvalidLookupInputError
from identityhub_ai.mcp_adapter import client as adapter
from identityhub_ai.mcp_adapter.contracts import TicketLookupResponse
from identityhub_ai.mcp_adapter.server import _lookup_fixture
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult, TicketStatus

pytestmark = pytest.mark.asyncio


async def test_discovers_lookup_and_closes_stdio_child(monkeypatch: pytest.MonkeyPatch) -> None:
    children: list[Process] = []
    open_process = anyio.open_process

    async def record_child(*args: Any, **kwargs: Any) -> Process:
        process = await open_process(*args, **kwargs)
        children.append(process)
        return process

    monkeypatch.setattr(anyio, "open_process", record_child)
    async with adapter._open_ticket_lookup_client() as client:
        child, = children
        assert child.returncode is None
        assert client.session.discover_result is not None
        assert client.protocol_version == "2026-07-28"
        assert client.server_capabilities.tools is not None

    assert child.returncode == 0


@pytest.mark.parametrize(("ticket_id", "expected_status"), [
    pytest.param("T-1042", "OPEN", id="permitted"),
    pytest.param("T-1043", None, id="forbidden"),
    pytest.param("T-2042", None, id="cross-tenant"),
    pytest.param("T-9999", None, id="missing"),
])
async def test_stdio_lookup_matches_the_direct_handler(
    ticket_id: str, expected_status: TicketStatus | None,
) -> None:
    lookup, caller = _lookup_fixture()
    arguments = TicketLookupArguments(ticket_id=ticket_id)
    direct_result = lookup.lookup(arguments, caller=caller)
    stdio_result = await adapter.lookup_ticket(arguments)
    expected = TicketLookupResult(ticket_id=ticket_id, status=expected_status) if expected_status else None

    assert stdio_result == direct_result == expected


async def test_invalid_lookup_arguments_never_open_stdio(monkeypatch: pytest.MonkeyPatch) -> None:
    open_client = Mock()
    monkeypatch.setattr(adapter, "_open_ticket_lookup_client", open_client)
    invalid = TicketLookupArguments.model_construct(ticket_id="INVALID")

    with pytest.raises(InvalidLookupInputError, match=r"^Ticket lookup input is invalid\.$"):
        await adapter.lookup_ticket(invalid)

    open_client.assert_not_called()


@pytest.mark.parametrize(("revision", "tools", "message"), [
    ("2025-11-25", types.ToolsCapability(), "Unexpected MCP protocol revision."),
    ("2026-07-28", None, "MCP server did not advertise tools."),
])
async def test_rejects_incompatible_session_before_listing(
    monkeypatch: pytest.MonkeyPatch, revision: str, tools: types.ToolsCapability | None, message: str,
) -> None:
    sdk = MagicMock()
    sdk.__aenter__.return_value = sdk
    sdk.protocol_version = revision
    sdk.server_capabilities = types.ServerCapabilities(tools=tools)
    sdk.list_tools = AsyncMock()
    monkeypatch.setattr(adapter, "Client", Mock(return_value=sdk))

    with pytest.raises(adapter.TicketLookupDiscoveryError) as error:
        async with adapter._open_ticket_lookup_client():
            pytest.fail("The client accepted an incompatible session")

    assert str(error.value) == message
    sdk.list_tools.assert_not_awaited()
    sdk.__aexit__.assert_awaited_once_with(None, None, None)


_TOOL = types.Tool(
    name="lookup_ticket",
    input_schema=TicketLookupArguments.model_json_schema(),
    output_schema=TicketLookupResponse.model_json_schema(),
)


@pytest.mark.parametrize(("tools", "cursor"), [
    pytest.param(
        [_TOOL.model_copy(update={"name": "other_tool"})],
        None,
        id="unexpected-tool",
    ),
    pytest.param(
        [_TOOL.model_copy(update={"input_schema": {"type": "object"}})],
        None,
        id="unexpected-schema",
    ),
    pytest.param([_TOOL.model_copy(update={"output_schema": None})], None, id="missing-result-schema"),
    pytest.param(
        [
            _TOOL,
            types.Tool(name="other_tool", input_schema={"type": "object"}),
        ],
        None,
        id="additional-tool",
    ),
    pytest.param(
        [_TOOL],
        "another-page",
        id="paginated-listing",
    ),
])
async def test_rejects_unexpected_tool_listing(
    monkeypatch: pytest.MonkeyPatch, tools: list[types.Tool], cursor: str | None,
) -> None:
    sdk = MagicMock()
    sdk.__aenter__.return_value = sdk
    sdk.protocol_version = "2026-07-28"
    sdk.server_capabilities = types.ServerCapabilities(tools=types.ToolsCapability())
    sdk.list_tools = AsyncMock(return_value=types.ListToolsResult(tools=tools, next_cursor=cursor))
    monkeypatch.setattr(adapter, "Client", Mock(return_value=sdk))

    with pytest.raises(adapter.TicketLookupDiscoveryError, match=r"^Unexpected MCP tool"):
        async with adapter._open_ticket_lookup_client():
            pytest.fail("The client accepted an unexpected tool listing")

    sdk.__aexit__.assert_awaited_once_with(None, None, None)
