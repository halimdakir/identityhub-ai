# ADR-0003 — Read-only synthetic ticket lookup

The project owner accepted the deterministic, in-process design on 2026-12-06. The first implementation defines the argument and success-result contracts.

## Contract

`lookup_ticket` accepts a single `ticket_id`, formatted as `T-` followed by four ASCII digits. A successful read returns only `ticket_id` and `status`. The synthetic statuses are `OPEN`, `IN_PROGRESS` and `CLOSED`. Both models reject extra fields.

The parser accepts one JSON object. A lookup proposal uses `{"decision":"lookup_ticket","arguments":{"ticket_id":"T-1042"}}`. A decision to skip the lookup uses `{"decision":"no_tool"}`. The application defaults to a 1,024-byte UTF-8 reply limit and rejects duplicate keys, including duplicates inside arguments.

## Execution boundary

The workflow requests one decision from an injected provider and permits at most one lookup. A deterministic provider supplies either a structured JSON proposal or a decision to skip the tool. Application code bounds and validates the reply before dispatch. The caller context comes from the test application and travels directly to the lookup. The lookup checks the permitted ticket IDs and then reads the record keyed by tenant and ticket ID. It returns no ticket data for missing and inaccessible tickets. Java retains authority over business reads when the enterprise API is introduced.

An in-process handler allows offline verification of selection, argument validation and scoped access. The workflow applies a configurable five-second default deadline to the provider call. Late replies are discarded and caller cancellation propagates. The lookup is a synchronous in-memory read. Neither dependency is retried. The completion event contains a request ID, elapsed time, provider and lookup attempt counts, and a fixed outcome. Expected failures expose fixed messages. MCP discovery and transport are later integration decisions.

## Local model evaluation

A structured JSON proposal arrives as generated text for the application to parse. Native tool calling uses tool definitions in a provider request and a distinct tool-call field in its response. Both require application-side validation and access checks. The existing Ollama benchmark exercised classification with a JSON Schema. Before closing the offline milestone, assess whether the pinned runtime and model can support a small selection experiment, identify which interface it would exercise and seek separate authorization for inference. A claim of native support requires evidence specific to that interface and model.
