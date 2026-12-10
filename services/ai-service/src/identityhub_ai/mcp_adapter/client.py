"""Discover and call the fixed synthetic ticket lookup server over stdio."""

import asyncio
import logging
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import anyio
from mcp import Client, StdioServerParameters, stdio_client, types
from mcp.client.stdio import TransportStreams
from pydantic import ValidationError

from identityhub_ai.errors import InvalidLookupInputError, TicketLookupExecutionError, TicketLookupTimeoutError
from identityhub_ai.mcp_adapter.contracts import LOOKUP_TOOL_NAME, TicketLookupLimits, TicketLookupResponse
from identityhub_ai.tools.ticket_lookup import TicketLookupArguments, TicketLookupResult

_PROTOCOL_VERSION = "2026-07-28"
_SERVER_MODULE = "identityhub_ai.mcp_adapter.server"
_DEFAULT_LIMITS = TicketLookupLimits()
_JAVA_LIMITS = TicketLookupLimits(timeout_seconds=10.0)
_logger = logging.getLogger(__name__)


class TicketLookupDiscoveryError(RuntimeError):
    """The local server advertised an unexpected MCP contract."""


async def lookup_ticket(
    arguments: TicketLookupArguments, *, limits: TicketLookupLimits | None = None, java_port: int | None = None,
) -> TicketLookupResult | None:
    """Return one validated ticket status. A trusted Java port selects the HTTP backend."""
    if java_port is not None and (type(java_port) is not int or not 1 <= java_port <= 65_535):
        raise ValueError("Java lookup port must be an integer from 1 to 65535.")
    if limits is None:
        limits = _DEFAULT_LIMITS if java_port is None else _JAVA_LIMITS
    limits = TicketLookupLimits.model_validate(limits)
    started = perf_counter()
    loop = asyncio.get_running_loop()
    expires_at = loop.time() + limits.timeout_seconds
    request_id = uuid4().hex
    attempts = 0
    outcome = "invalid_input"
    try:
        try:
            arguments = TicketLookupArguments.model_validate(arguments)
        except ValidationError:
            raise InvalidLookupInputError() from None

        outcome = "discovery_error"
        # Cancel this request while the SDK's pipe tasks can still flush its cancellation.
        async with asyncio.timeout_at(expires_at):
            async with _open_ticket_lookup_client(limits.timeout_seconds, java_port=java_port) as client:
                outcome = "protocol_error"
                attempts = 1
                try:
                    result = await client.session.call_tool(LOOKUP_TOOL_NAME, arguments.model_dump(mode="json"))
                except (ValidationError, RuntimeError):
                    outcome = "invalid_result"
                    raise
            outcome = "tool_error" if result.is_error else "invalid_result"
            ticket = _read_result(result, arguments, limits.max_result_bytes)
            if loop.time() >= expires_at:
                raise TimeoutError
        outcome = "unavailable" if ticket is None else "success"
        return ticket
    except (InvalidLookupInputError, TicketLookupDiscoveryError):
        raise
    except asyncio.CancelledError:
        outcome = "cancelled"
        raise
    except Exception:
        if loop.time() >= expires_at:
            outcome = "timeout"
            raise TicketLookupTimeoutError() from None
        raise TicketLookupExecutionError() from None
    finally:
        _logger.info("mcp_ticket_lookup_finished", extra={
            "request_id": request_id, "elapsed_ms": (perf_counter() - started) * 1000,
            "tool_attempts": attempts, "outcome": outcome,
        })


def _read_result(
    result: types.CallToolResult, arguments: TicketLookupArguments, max_bytes: int,
) -> TicketLookupResult | None:
    if result.is_error or len(result.model_dump_json(by_alias=True).encode("utf-8")) > max_bytes:
        raise TicketLookupExecutionError()
    try:
        response = TicketLookupResponse.model_validate(result.structured_content)
    except ValidationError:
        raise TicketLookupExecutionError() from None
    if response.ticket is not None and response.ticket.ticket_id != arguments.ticket_id:
        raise TicketLookupExecutionError()
    # The fixed server's optional text block is a copy of the validated response.
    if result.content and result.content != [types.TextContent(type="text", text=response.model_dump_json())]:
        raise TicketLookupExecutionError()
    return response.ticket


@asynccontextmanager
async def _stdio_transport(parameters: StdioServerParameters) -> AsyncIterator[TransportStreams]:
    # Keep the SDK pipe owner alive until the session has flushed and the child is reaped.
    ready, close = anyio.Event(), anyio.Event()
    streams: TransportStreams

    async def own_pipes() -> None:
        nonlocal streams
        with anyio.CancelScope(shield=True), open(os.devnull, "w", encoding="utf-8") as child_stderr:
            async with stdio_client(parameters, errlog=child_stderr) as streams:
                ready.set()
                await close.wait()

    async with anyio.create_task_group() as tasks:
        tasks.start_soon(own_pipes)
        try:
            await ready.wait()
            yield streams
        finally:
            close.set()


@asynccontextmanager
async def _open_ticket_lookup_client(
    timeout_seconds: float = _DEFAULT_LIMITS.timeout_seconds, *, java_port: int | None = None,
) -> AsyncIterator[Client]:
    # Start from the import root of this package in a source checkout or wheel install.
    args = ["-E", "-s", "-B", "-m", _SERVER_MODULE]
    if java_port is not None:
        args.extend(["--java-port", str(java_port)])
    parameters = StdioServerParameters(
        command=sys.executable,
        args=args,
        cwd=Path(__file__).resolve().parents[2],
    )
    async with Client(_stdio_transport(parameters), mode="auto", read_timeout_seconds=timeout_seconds) as client:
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
    if (
        tool.name != LOOKUP_TOOL_NAME
        or tool.input_schema != TicketLookupArguments.model_json_schema()
        or tool.output_schema != TicketLookupResponse.model_json_schema()
    ):
        return "Unexpected MCP tool contract."
    return None
