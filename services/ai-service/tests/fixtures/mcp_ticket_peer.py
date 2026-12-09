"""Fixed synthetic responses for stdio failure tests."""

import asyncio
import sys
from pathlib import Path

from mcp import types
from mcp.server import ServerRequestContext
from mcp.server.context import CallNext, HandlerResult

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from identityhub_ai.mcp_adapter.server import _lookup_fixture, create_ticket_lookup_server
from identityhub_ai.mcp_adapter.stdio import MAX_RESPONSE_FRAME_BYTES, serve_stdio


async def main(scenario: str, trace: Path) -> None:
    lookup, caller = _lookup_fixture()
    server = create_ticket_lookup_server(lookup, caller=caller)

    def record(event: str) -> None:
        with trace.open("a", encoding="utf-8") as file:
            print(event, file=file)

    async def simulate(ctx: ServerRequestContext, call_next: CallNext) -> HandlerResult:
        if ctx.method == "notifications/cancelled":
            record(f"cancel {ctx.params['requestId']}")
        if ctx.method != "tools/call":
            return await call_next(ctx)
        record(f"call {ctx.request_id}")
        print("synthetic-private-diagnostic", file=sys.stderr, flush=True)
        if scenario == "wait":
            await asyncio.Event().wait()
        if scenario == "tool-error":
            return types.CallToolResult(
                is_error=True, content=[types.TextContent(type="text", text="synthetic-private-diagnostic")],
            )
        ticket = {"ticket_id": "T-1042", "status": "OPEN"}
        if scenario == "wrong-id":
            ticket["ticket_id"] = "T-1043"
        if scenario == "poisoned-status":
            ticket["status"] = "synthetic-private-diagnostic"
        text = []
        if scenario == "poisoned-text":
            text.append(types.TextContent(type="text", text="synthetic-private-diagnostic"))
        meta = {"padding": "é" * 600} if scenario == "oversized" else None
        if scenario == "oversized-frame":
            meta = {"padding": "x" * MAX_RESPONSE_FRAME_BYTES}
        return types.CallToolResult(content=text, structured_content={"ticket": ticket}, _meta=meta)

    server.middleware.append(simulate)
    await serve_stdio(server)


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1], Path(sys.argv[2])))
