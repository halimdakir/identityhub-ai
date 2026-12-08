# ADR-0003 — Read-only synthetic ticket lookup

The project owner accepted the deterministic, in-process design on 2026-12-06. The first implementation defines the argument and success-result contracts.

## Contract

`lookup_ticket` accepts a single `ticket_id`, formatted as `T-` followed by four ASCII digits. A successful read returns only `ticket_id` and `status`. The synthetic statuses are `OPEN`, `IN_PROGRESS` and `CLOSED`. Both models reject extra fields.

The parser accepts one JSON object. A lookup proposal uses `{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042"}}`. A decision to skip the lookup uses `{"decision":"no_tool"}`. The application defaults to a 1,024-byte UTF-8 reply limit and rejects duplicate keys, including duplicates inside arguments.

## Execution boundary

The workflow requests one decision from an injected provider and permits at most one lookup. A deterministic provider supplies either a structured JSON proposal or a decision to skip the tool. Application code bounds and validates the reply before dispatch. The caller context comes from the test application and travels directly to the lookup. The lookup checks the permitted ticket IDs and then reads the record keyed by tenant and ticket ID. It returns no ticket data for missing and inaccessible tickets. Java retains authority over business reads when the enterprise API is introduced.

An in-process handler allows offline verification of selection, argument validation and scoped access. The workflow applies a configurable five-second default deadline to the provider call. Late replies are discarded and caller cancellation propagates. The lookup is a synchronous in-memory read. Neither dependency is retried. The completion event contains a request ID, elapsed time, provider and lookup attempt counts, and a fixed outcome. Expected failures expose fixed messages. The original in-process decision deferred MCP discovery and transport.

## Local model evaluation

A structured JSON proposal arrives as generated text for the application to parse. Native tool calling uses tool definitions in a provider request and a distinct tool-call field in its response. Both require application-side validation and access checks. In the 2026-12-07 CPU probe, the pinned Qwen model returned one native `lookup_ticket` call with the expected ticket ID for a status question and zero calls for a general question. The structured interface selected the lookup for both questions. The evaluator stopped at selection. [Offline evaluation and local model results](../../tests/evaluation/ticket-lookup-v1.md)

## Local MCP adapter

On 2026-12-07 the project owner approved a local stdio client and server in `identityhub_ai.mcp_adapter`. Target MCP revision `2026-07-28` and the official Python SDK `mcp==2.3.0`. Use the plain SDK through an optional service extra named `mcp`. Stdio lets the client launch one fixed child and exercise discovery and serialization while reusing the direct lookup handler. An HTTP deployment would also require a listener and a network authentication design. [MCP revision](https://modelcontextprotocol.io/specification/2026-07-28) · [SDK release](https://github.com/modelcontextprotocol/python-sdk/releases/tag/v2.3.0)

**Dependency compatibility.** The SDK requires Python 3.10 or later, Pydantic 2.12.0 or later and, on Python 3.11, AnyIO 4.9 or later. The service uses CPython 3.11.9, `pydantic==2.14.4` and `anyio==4.16.0`. The SDK requires `mcp-types==2.3.0`, `httpx2>=2.10.0` and, on Windows, `pywin32>=311`. Ollama uses the separate `httpx==0.28.1` distribution. A metadata-only pip dry run on Windows x64 accepted all 20 existing pins alongside 21 additional wheel candidates, including the SDK. The optional lock includes the development baseline and all MCP requirements for CPython 3.11 on Windows x64. A hash-checked installation in the service virtual environment preserved all 20 existing pins. The SDK client and server classes imported successfully alongside Ollama's HTTP client, and all 324 existing regression tests passed. [MCP development lock](../../services/ai-service/requirements-mcp.lock) [SDK wheel metadata](https://pypi.org/pypi/mcp/2.3.0/json) · [HTTPX2 distribution](https://pypi.org/project/httpx2/)

**Discovery and transport.** The client uses the SDK's automatic `server/discover` probe and requires revision `2026-07-28` and the tools capability before proceeding. On this revision each request carries version and capability metadata. The SDK can fall back to the older `initialize` handshake, so the client must check the negotiated revision. It requires a single `lookup_ticket` entry with the expected argument schema and a complete `tools/list` response. Stdio uses one UTF-8 JSON-RPC message per line, with stdout reserved for protocol traffic and redacted diagnostics on stderr. Cancellation refers to the request ID. Closing stdin starts graceful child shutdown. [Version-specific SDK behavior](https://github.com/modelcontextprotocol/python-sdk/blob/v2.3.0/docs/protocol-versions.md) · [Stdio transport](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)

**Results and access.** An unknown tool or malformed RPC produces a JSON-RPC error. Invalid tool arguments or a rejected fixture status produce a tool result with `isError: true` and a fixed message. A valid read of a missing or inaccessible ticket returns a successful `structuredContent` value of `{"ticket":null}`. The client will validate the structured result against the existing ticket contract. [Tool results and errors](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)

The server binds `SyntheticCallerContext` at startup using a fixture tenant and permitted ticket IDs. The client supplies only `ticket_id`. The existing handler checks the permitted set and reads by tenant and ticket ID. Real user authentication belongs to the later Keycloak/OIDC integration, with Java enforcing authorization for business reads.

The adapter uses the SDK's `Server` handlers to advertise the Pydantic schemas and validate tool arguments before the lookup. The focused in-process tests verified the one-tool listing, fixture scope, structured results, and fixed errors. The service suite passed 336 offline tests. The stdio integration test launched the fixed server module, verified discovery at revision `2026-07-28`, and observed exit code `0` after the client closed. The offline suite with stdio discovery passed 343 tests. Ticket reads over stdio remain to be verified.
