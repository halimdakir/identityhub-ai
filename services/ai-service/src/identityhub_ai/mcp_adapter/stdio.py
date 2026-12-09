"""Bound incoming stdio frames and report framing errors through the SDK."""

import json
import os
import sys
from collections.abc import AsyncIterator
from typing import Never, TextIO

import anyio
from anyio.streams.memory import MemoryObjectSendStream
from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.shared.message import SessionMessage
from pydantic import ValidationError


MAX_REQUEST_FRAME_BYTES = 16_384  # Includes the line ending.
MAX_RESPONSE_FRAME_BYTES = 32_768


def _error(code: int, message: str, request_id: types.RequestId | None = None) -> SessionMessage:
    return SessionMessage(types.JSONRPCError(
        jsonrpc="2.0", id=request_id, error=types.ErrorData(code=code, message=message),
    ))


def _invalid_number(_constant: str) -> Never:
    raise ValueError("Invalid JSON number.")


class _RequestLines(anyio.AsyncFile[str]):
    """Deliver bounded, valid UTF-8 envelopes to the SDK and route errors to its writer."""

    def __init__(self, source: TextIO, errors: MemoryObjectSendStream[SessionMessage]) -> None:
        super().__init__(source)
        self._source = source.buffer
        self._errors = errors

    async def __aiter__(self) -> AsyncIterator[str]:
        async with self._errors:
            while line := await anyio.to_thread.run_sync(self._source.readline, MAX_REQUEST_FRAME_BYTES + 1):
                if len(line) > MAX_REQUEST_FRAME_BYTES:
                    await self._errors.send(_error(types.INVALID_REQUEST, "Request frame too large."))
                    return
                try:
                    text = line.decode("utf-8")
                    envelope = json.loads(text, parse_constant=_invalid_number)
                except (ValueError, RecursionError):
                    await self._errors.send(_error(types.PARSE_ERROR, "Parse error."))
                    continue
                try:
                    if isinstance(envelope, dict) and "method" in envelope and "id" in envelope:
                        # An invalid request ID must not fall through to the SDK's notification model.
                        types.JSONRPCRequest.model_validate_json(text, strict=True)
                    else:
                        types.jsonrpc_message_adapter.validate_json(text, strict=True)
                except ValidationError as error:
                    if error.errors(include_input=False, include_url=False)[0]["type"] == "json_invalid":
                        await self._errors.send(_error(types.PARSE_ERROR, "Parse error."))
                        continue
                    request_id = envelope.get("id") if isinstance(envelope, dict) else None
                    if type(request_id) not in (str, int):
                        request_id = None
                    await self._errors.send(_error(types.INVALID_REQUEST, "Invalid request.", request_id))
                    continue
                yield text


async def serve_stdio(server: Server) -> None:
    outgoing, responses = anyio.create_memory_object_stream[SessionMessage]()
    lines = _RequestLines(sys.stdin, outgoing.clone())
    async with stdio_server(stdin=lines) as (requests, replies):

        async def forward_responses() -> None:
            async with responses:
                async for item in responses:
                    rpc = item.message
                    wire = rpc.model_dump_json(by_alias=True, exclude_unset=True) + os.linesep
                    if len(wire.encode("utf-8")) > MAX_RESPONSE_FRAME_BYTES:
                        item = _error(types.INTERNAL_ERROR, "Response frame too large.", getattr(rpc, "id", None))
                    await replies.send(item)

        async with replies, anyio.create_task_group() as tasks:
            tasks.start_soon(forward_responses)
            await server.run(requests, outgoing, server.create_initialization_options())
