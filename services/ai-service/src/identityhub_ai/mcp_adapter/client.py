"""Discover and call the fixed synthetic ticket lookup server over stdio."""

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import Client, StdioServerParameters, stdio_client
from pydantic import ValidationError

from identityhub_ai.errors import InvalidLookupInputError, TicketLookupExecutionError
from identityhub_ai.mcp_adapter.contracts import LOOKUP_TOOL_NAME, TicketLookupResponse
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult

_PROTOCOL_VERSION = "2026-07-28"
_SERVER_MODULE = "identityhub_ai.mcp_adapter.server"
_REQUEST_TIMEOUT_SECONDS = 5.0


class TicketLookupDiscoveryError(RuntimeError):
    """The local server advertised an unexpected MCP contract."""


async def lookup_ticket(arguments: TicketLookupArguments) -> TicketLookupResult | None:
    """Return one validated ticket status or an unavailable result."""
    try:
        arguments = TicketLookupArguments.model_validate(arguments)
    except ValidationError:
        raise InvalidLookupInputError() from None

    try:
        async with _open_ticket_lookup_client() as client:
            # The session sends one call without the high-level client's follow-up rounds.
            result = await client.session.call_tool(LOOKUP_TOOL_NAME, arguments.model_dump(mode="json"))
    except TicketLookupDiscoveryError:
        raise
    except Exception:
        raise TicketLookupExecutionError() from None

    if result.is_error:
        raise TicketLookupExecutionError()
    try:
        ticket = TicketLookupResponse.model_validate(result.structured_content).ticket
    except ValidationError:
        raise TicketLookupExecutionError() from None
    if ticket is not None and ticket.ticket_id != arguments.ticket_id:
        raise TicketLookupExecutionError()
    return ticket


@asynccontextmanager
async def _open_ticket_lookup_client() -> AsyncIterator[Client]:
    # Start from the import root of this package in a source checkout or wheel install.
    parameters = StdioServerParameters(
        command=sys.executable,
        args=["-E", "-s", "-B", "-m", _SERVER_MODULE],
        cwd=Path(__file__).resolve().parents[2],
    )
    transport = stdio_client(parameters, errlog=sys.__stderr__)
    async with Client(transport, mode="auto", read_timeout_seconds=_REQUEST_TIMEOUT_SECONDS) as client:
        failure = await _discovery_failure(client)
        if failure is None:
            yield client
            return

    raise TicketLookupDiscoveryError(failure)


async def _discovery_failure(client: Client) -> str | None:
    if client.protocol_version != _PROTOCOL_VERSION:
        return "Unexpected MCP protocol revision."
    if client.server_capabilities.tools is None:
        return "MCP server did not advertise tools."

    listing = await client.list_tools()
    if listing.next_cursor is not None or len(listing.tools) != 1:
        return "Unexpected MCP tool listing."
    tool = listing.tools[0]
    if tool.name != LOOKUP_TOOL_NAME or tool.input_schema != TicketLookupArguments.model_json_schema():
        return "Unexpected MCP tool contract."
    return None
