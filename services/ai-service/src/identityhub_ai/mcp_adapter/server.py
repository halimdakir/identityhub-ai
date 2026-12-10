"""Expose the synthetic ticket lookup through one local MCP tool."""

import argparse
import asyncio
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING

from mcp import MCPError, types
from mcp.server import Server, ServerRequestContext
from pydantic import ValidationError

from identityhub_ai.mcp_adapter.contracts import LOOKUP_TOOL_NAME, TicketLookupResponse
from identityhub_ai.mcp_adapter.stdio import serve_stdio
from identityhub_ai.tools.synthetic_ticket_lookup import SyntheticCallerContext, SyntheticTicketLookup
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult

if TYPE_CHECKING:
    from identityhub_ai.tools.java_ticket_lookup import JavaTicketLookup


def create_ticket_lookup_server(
    lookup: SyntheticTicketLookup, *, caller: SyntheticCallerContext,
) -> Server:
    """Bind the lookup and synthetic caller scope when the server is created."""

    async def read_ticket(arguments: TicketLookupArguments) -> TicketLookupResult | None:
        return lookup.lookup(arguments, caller=caller)

    return _create_server(read_ticket)


def create_java_ticket_lookup_server(lookup: "JavaTicketLookup") -> Server:
    """Bind the HTTP lookup whose caller scope and authorization live in Java."""
    return _create_server(lookup.lookup)


def _create_server(
    read_ticket: Callable[[TicketLookupArguments], Awaitable[TicketLookupResult | None]],
) -> Server:
    async def list_tools(
        _context: ServerRequestContext, _params: types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[
            types.Tool(
                name=LOOKUP_TOOL_NAME,
                description="Read the status of an available synthetic ticket.",
                input_schema=TicketLookupArguments.model_json_schema(),
                output_schema=TicketLookupResponse.model_json_schema(),
                annotations=types.ToolAnnotations(read_only_hint=True, open_world_hint=False),
            ),
        ])

    async def call_tool(
        _context: ServerRequestContext, params: types.CallToolRequestParams,
    ) -> types.CallToolResult:
        if params.name != LOOKUP_TOOL_NAME:
            raise MCPError(code=types.INVALID_PARAMS, message="Unknown tool.")

        try:
            arguments = TicketLookupArguments.model_validate(params.arguments or {})
        except ValidationError:
            return _tool_error("Invalid ticket lookup arguments.")

        try:
            response = TicketLookupResponse(ticket=await read_ticket(arguments))
        except ValidationError:
            return _tool_error("Invalid ticket lookup result.")
        except Exception:
            return _tool_error("Ticket lookup failed.")

        return types.CallToolResult(
            content=[types.TextContent(type="text", text=response.model_dump_json())],
            structured_content=response.model_dump(mode="json"),
        )

    return Server("identityhub-ticket-lookup", on_list_tools=list_tools, on_call_tool=call_tool)


def _tool_error(message: str) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=message)],
        is_error=True,
    )


def _lookup_fixture() -> tuple[SyntheticTicketLookup, SyntheticCallerContext]:
    lookup = SyntheticTicketLookup({
        ("AtlasCo", "T-1042"): "OPEN",
        ("AtlasCo", "T-1043"): "IN_PROGRESS",
        ("BorealWorks", "T-1042"): "CLOSED",
        ("BorealWorks", "T-2042"): "IN_PROGRESS",
    })
    caller = SyntheticCallerContext("AtlasCo", frozenset({"T-1042", "T-2042", "T-9999"}))
    return lookup, caller


async def main(java_port: int | None = None) -> None:
    if java_port is None:
        lookup, caller = _lookup_fixture()
        server = create_ticket_lookup_server(lookup, caller=caller)
    else:
        # HTTPX is needed only when the operator explicitly selects Java.
        from identityhub_ai.tools.java_ticket_lookup import JavaTicketLookup, JavaTicketLookupConfig

        server = create_java_ticket_lookup_server(JavaTicketLookup(JavaTicketLookupConfig(port=java_port)))
    await serve_stdio(server)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Serve the synthetic ticket lookup over MCP stdio.", allow_abbrev=False)
    parser.add_argument("--java-port", type=int, help="Select the Java backend at this IPv4 loopback port.")
    options = parser.parse_args()
    if options.java_port is not None and not 1 <= options.java_port <= 65_535:
        parser.error("--java-port must be from 1 to 65535")
    asyncio.run(main(options.java_port))
