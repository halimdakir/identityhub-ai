"""Discover the fixed synthetic ticket lookup server over stdio."""

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from mcp import Client, StdioServerParameters, stdio_client

from identityhub_ai.tools.ticket_lookup import TicketLookupArguments

_PROTOCOL_VERSION = "2026-07-28"
_SERVER_MODULE = "identityhub_ai.mcp_adapter.server"
_REQUEST_TIMEOUT_SECONDS = 5.0


class TicketLookupDiscoveryError(RuntimeError):
    """The local server advertised an unexpected MCP contract."""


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
    if tool.name != "lookup_ticket" or tool.input_schema != TicketLookupArguments.model_json_schema():
        return "Unexpected MCP tool contract."
    return None
