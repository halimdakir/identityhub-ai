"""Expose the synthetic ticket lookup through one local MCP tool."""

import asyncio

from mcp import MCPError, types
from mcp.server import Server, ServerRequestContext
from mcp.server.stdio import stdio_server
from pydantic import BaseModel, ConfigDict, ValidationError

from identityhub_ai.tools.synthetic_ticket_lookup import SyntheticCallerContext, SyntheticTicketLookup
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult

_TOOL_NAME = "lookup_ticket"


class TicketLookupResponse(BaseModel):
    """Structured MCP result for a found or unavailable ticket."""

    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    ticket: TicketLookupResult | None


def create_ticket_lookup_server(
    lookup: SyntheticTicketLookup, *, caller: SyntheticCallerContext,
) -> Server:
    """Bind the lookup and synthetic caller scope when the server is created."""

    async def list_tools(
        _context: ServerRequestContext, _params: types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=[
            types.Tool(
                name=_TOOL_NAME,
                description="Read the status of an available synthetic ticket.",
                input_schema=TicketLookupArguments.model_json_schema(),
                output_schema=TicketLookupResponse.model_json_schema(),
                annotations=types.ToolAnnotations(read_only_hint=True, open_world_hint=False),
            ),
        ])

    async def call_tool(
        _context: ServerRequestContext, params: types.CallToolRequestParams,
    ) -> types.CallToolResult:
        if params.name != _TOOL_NAME:
            raise MCPError(code=types.INVALID_PARAMS, message="Unknown tool.")

        try:
            arguments = TicketLookupArguments.model_validate(params.arguments or {})
        except ValidationError:
            return _tool_error("Invalid ticket lookup arguments.")

        try:
            response = TicketLookupResponse(ticket=lookup.lookup(arguments, caller=caller))
        except ValidationError:
            return _tool_error("Invalid ticket lookup result.")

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


async def main() -> None:
    lookup = SyntheticTicketLookup({
        ("AtlasCo", "T-1042"): "OPEN",
        ("AtlasCo", "T-1043"): "IN_PROGRESS",
        ("BorealWorks", "T-1042"): "CLOSED",
        ("BorealWorks", "T-2042"): "IN_PROGRESS",
    })
    caller = SyntheticCallerContext("AtlasCo", frozenset({"T-1042", "T-2042", "T-9999"}))
    server = create_ticket_lookup_server(lookup, caller=caller)
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
