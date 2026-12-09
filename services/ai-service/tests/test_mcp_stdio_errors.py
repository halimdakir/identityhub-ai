import asyncio
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("mcp", reason="MCP adapter tests require the optional MCP lock")

from mcp import types

from identityhub_ai.mcp_adapter.stdio import MAX_REQUEST_FRAME_BYTES


@pytest.mark.asyncio
async def test_stdio_protocol_errors_preserve_ids_and_tool_errors_are_results() -> None:
    child = await asyncio.create_subprocess_exec(
        sys.executable, "-E", "-s", "-B", "-m", "identityhub_ai.mcp_adapter.server",
        cwd=Path(__file__).resolve().parents[1] / "src", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    assert child.stdin and child.stdout and child.stderr

    async def exchange(frame: bytes) -> dict:
        child.stdin.write(frame)
        await child.stdin.drain()
        return json.loads(await child.stdout.readline())

    def request(method: str, **params: object) -> bytes:
        meta = {types.PROTOCOL_VERSION_META_KEY: "2026-07-28", types.CLIENT_CAPABILITIES_META_KEY: {}}
        message = {"jsonrpc": "2.0", "id": 7, "method": method, "params": {"_meta": meta, **params}}
        return (json.dumps(message) + "\n").encode()

    try:
        async with asyncio.timeout(15):
            for frame, code, request_id in [
                (b"{\n", types.PARSE_ERROR, None),
                (b"\xff\n", types.PARSE_ERROR, None),
                (b'{"jsonrpc":"2.0","method":"tools/list","id":NaN}\n', types.PARSE_ERROR, None),
                (b"{}\n", types.INVALID_REQUEST, None),
                (b'{"jsonrpc":"2.0","id":false,"method":"tools/list"}\n', types.INVALID_REQUEST, None),
                (b'{"jsonrpc":"1.0","id":12,"method":"tools/list"}\n', types.INVALID_REQUEST, 12),
            ]:
                reply = await exchange(frame)
                assert reply["id"] == request_id and reply["error"]["code"] == code

            for frame, code in [
                (request("unknown_method"), types.METHOD_NOT_FOUND),
                (request("tools/call"), types.INVALID_PARAMS),
                (request("tools/call", name="unknown_tool"), types.INVALID_PARAMS),
                (request("tools/list", _meta={types.PROTOCOL_VERSION_META_KEY: "2026-07-28"}), types.INVALID_PARAMS),
                (request("tools/list", _meta={
                    types.PROTOCOL_VERSION_META_KEY: "2000-01-01", types.CLIENT_CAPABILITIES_META_KEY: {},
                }), types.UNSUPPORTED_PROTOCOL_VERSION),
            ]:
                reply = await exchange(frame)
                assert reply["id"] == 7 and reply["error"]["code"] == code

            reply = await exchange(request("tools/call", name="lookup_ticket", arguments={"ticket_id": "private-fixture"}))
            assert reply["id"] == 7 and reply["result"]["isError"] is True
            assert reply["result"]["content"] == [{"type": "text", "text": "Invalid ticket lookup arguments."}]
            assert "private-fixture" not in str(reply)

            listing = request("tools/list").rstrip(b"\n")
            reply = await exchange(listing.ljust(MAX_REQUEST_FRAME_BYTES - 1) + b"\n")
            assert reply["id"] == 7 and "result" in reply
            reply = await exchange(listing.ljust(MAX_REQUEST_FRAME_BYTES + 1))  # No newline needed to enforce the cap.
            assert reply["id"] is None and reply["error"]["code"] == types.INVALID_REQUEST
            assert await child.wait() == 0
            assert b"private-fixture" not in await child.stderr.read()
    finally:
        child.stdin.close()
        if child.returncode is None:
            child.kill()
            await child.wait()
