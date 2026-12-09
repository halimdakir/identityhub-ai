from typing import cast
from unittest.mock import Mock

import pytest

pytest.importorskip("mcp", reason="MCP adapter tests require the optional MCP lock")

from mcp import Client, MCPError, types

from identityhub_ai.mcp_adapter.server import create_ticket_lookup_server
from identityhub_ai.tools.synthetic_ticket_lookup import SyntheticCallerContext, SyntheticTicketLookup
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketStatus

pytestmark = pytest.mark.asyncio

_CALLER = SyntheticCallerContext("AtlasCo", frozenset({"T-1042", "T-2042", "T-9999"}))


@pytest.fixture
def lookup() -> SyntheticTicketLookup:
    return SyntheticTicketLookup({
        ("AtlasCo", "T-1042"): "OPEN",
        ("AtlasCo", "T-1043"): "IN_PROGRESS",
        ("BorealWorks", "T-1042"): "CLOSED",
        ("BorealWorks", "T-2042"): "IN_PROGRESS",
    })


def _client(lookup: SyntheticTicketLookup) -> Client:
    server = create_ticket_lookup_server(lookup, caller=_CALLER)
    return Client(server, mode="2026-07-28", read_timeout_seconds=5)


async def test_server_advertises_only_the_read_only_lookup(lookup: SyntheticTicketLookup) -> None:
    async with _client(lookup) as client:
        tool, = (await client.list_tools()).tools

    assert tool.name == "lookup_ticket"
    assert tool.annotations is not None and tool.annotations.read_only_hint is True
    assert tool.input_schema == TicketLookupArguments.model_json_schema()
    assert tool.output_schema is not None and tool.output_schema["required"] == ["ticket"]


@pytest.mark.parametrize(("ticket_id", "expected"), [
    pytest.param("T-1042", {"ticket_id": "T-1042", "status": "OPEN"}, id="permitted"),
    pytest.param("T-1043", None, id="same-tenant-without-permission"),
    pytest.param("T-2042", None, id="other-tenant-with-permitted-id"),
    pytest.param("T-9999", None, id="missing-with-permitted-id"),
])
async def test_lookup_uses_the_bound_scope(
    lookup: SyntheticTicketLookup, ticket_id: str, expected: dict[str, str] | None,
) -> None:
    async with _client(lookup) as client:
        result = await client.call_tool("lookup_ticket", {"ticket_id": ticket_id})

    assert result.is_error is False
    assert result.structured_content == {"ticket": expected}


@pytest.mark.parametrize("arguments", [
    pytest.param({}, id="missing-id"),
    pytest.param({"ticket_id": 1042}, id="integer-id"),
    pytest.param({"ticket_id": "bad-id"}, id="invalid-id-format"),
    pytest.param({"ticket_id": "T-1042", "tenant_id": "BorealWorks"}, id="injected-tenant"),
    pytest.param(
        {"ticket_id": "T-1043", "permitted_ticket_ids": ["T-1043"]}, id="injected-permissions",
    ),
])
async def test_invalid_arguments_never_reach_lookup(
    lookup: SyntheticTicketLookup, monkeypatch: pytest.MonkeyPatch, arguments: dict[str, object],
) -> None:
    spy = Mock(wraps=lookup.lookup)
    monkeypatch.setattr(lookup, "lookup", spy)
    async with _client(lookup) as client:
        result = await client.call_tool("lookup_ticket", arguments)

    spy.assert_not_called()
    assert result.is_error is True
    assert result.structured_content is None
    assert result.content == [types.TextContent(type="text", text="Invalid ticket lookup arguments.")]


async def test_unknown_tool_never_reaches_lookup(
    lookup: SyntheticTicketLookup, monkeypatch: pytest.MonkeyPatch,
) -> None:
    spy = Mock(wraps=lookup.lookup)
    monkeypatch.setattr(lookup, "lookup", spy)
    async with _client(lookup) as client:
        with pytest.raises(MCPError, match=r"^Unknown tool\.$") as error:
            await client.call_tool("unregistered_tool", {"ticket_id": "T-1042"})

    spy.assert_not_called()
    assert error.value.code == types.INVALID_PARAMS


async def test_invalid_fixture_status_produces_a_fixed_tool_error() -> None:
    lookup = SyntheticTicketLookup({("AtlasCo", "T-1042"): cast(TicketStatus, "INVALID")})
    async with _client(lookup) as client:
        result = await client.call_tool("lookup_ticket", {"ticket_id": "T-1042"})

    assert result.is_error is True
    assert result.structured_content is None
    assert result.content == [types.TextContent(type="text", text="Invalid ticket lookup result.")]


async def test_unexpected_lookup_failure_hides_handler_details(
    lookup: SyntheticTicketLookup, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(lookup, "lookup", Mock(side_effect=RuntimeError("private-fixture-detail")))
    async with _client(lookup) as client:
        result = await client.call_tool("lookup_ticket", {"ticket_id": "T-1042"})

    assert result.is_error and result.structured_content is None
    assert result.content == [types.TextContent(type="text", text="Ticket lookup failed.")]
    assert "private-fixture-detail" not in caplog.text
