# ADR-0002 — Asynchronous offline ticket classification

- **Date:** 2026-12-03
- **Status:** Accepted
- **Acceptance:** The project owner approved the component design, with asynchronous provider/classifier methods, configurable limits and incremental timeout/cancellation handling.
- **Implementation status:** The in-process async classifier uses the validated request and result models and enforces the raw UTF-8 response limit before parsing. Offline tests cover successful classifications and typed input, provider and response failures. The classifier enforces a cooperative provider deadline. Offline tests verify caller cancellation and redacted classification logs.

## Context and problem

Introduce an IT support ticket classification component under `services/ai-service/`. It must isolate provider behavior, validate structured responses and support deterministic offline verification with synthetic data.

## Requirements and constraints

- Use Python 3.11.9, confirmed by local inspection and the project owner's terminal verification. The package requires Python 3.11 or newer; other interpreter versions have not been verified.
- Use an isolated environment at `services/ai-service/.venv/`. The verified lock targets CPython 3.11 on Windows x64; regenerate and verify it for other Python minor versions or platforms.
- Prioritize Pydantic 2, pytest and pytest-asyncio. Verify compatibility and pin exact dependencies before adding them to the package manifest and a lock file. Defer Ruff and mypy.
- Keep this component an in-process library. FastAPI, LangChain, LangGraph, MCP, databases, Docker and live provider integrations are outside this scope.

## Options considered

1. Synchronous provider/classifier methods: simpler initial execution, but later asynchronous I/O would require changing the contract.
2. Asynchronous methods using standard-library `asyncio`: selected to establish awaitable provider boundaries and support cooperative timeouts and cancellation.
3. An abstract provider base class: viable, but a `Protocol` permits typed substitution without requiring shared inheritance.

## Decision

Use a `src/identityhub_ai/` package with module-local tests. The approved contracts are:

| Component | Responsibility |
|---|---|
| `ClassificationLimits` | Immutable Pydantic configuration with strict positive integers for the five size limits; reject unknown configuration fields. |
| `ModelRequest` | Immutable Pydantic model separating required `instructions`, `company_policy` and `user_input` strings; reject invalid types, blank or oversized content and extra fields. |
| `ModelProvider` | A `Protocol` declaring `async generate(request: ModelRequest) -> str`; return raw JSON text. |
| `FakeProvider` | Implement async `generate()` with a configured deterministic response or provider error; allow malformed response fixtures and retain only the last request plus a call count for inspection. |
| `TicketClassification` | Pydantic model requiring exactly `category`, `priority` and `summary`; enforce allowed values and a non-empty, whitespace-trimmed string summary. |
| `TicketClassifier` | Inject the provider, company policy and limits; `async classify(user_input: str) -> TicketClassification` builds the request, awaits one provider call and validates the response. Instructions come from application code. |
| Explicit errors | Distinguish invalid input, provider failure, provider timeout and invalid model response without exposing payloads. |

`ModelProvider` describes the awaitable method without requiring providers to inherit from it. It is a typing contract, not runtime response validation. The caller must validate returned text, which may contain malformed JSON.

`FakeProvider(response=...)` selects unchanged response text; `FakeProvider(error_type=ProviderError)` selects failure. Exactly one mode is required. Empty strings are valid responses; `None` represents an absent response. The error type must be a `ProviderError` class or subclass constructible without arguments. Missing, conflicting or invalid configuration is rejected during construction. Empty, malformed and oversized response fixtures remain available for caller validation tests.

Each instance starts with `call_count=0` and `last_request=None`. Every executed call increments the count and replaces the recorded request before returning or raising. Failure mode creates a fresh exception each time, avoiding reuse of exception objects and their accumulated tracebacks. Selecting `ProviderTimeoutError` simulates that error category only; it does not enforce a deadline. The async method completes without I/O or an artificial delay. Ordinary object displays omit payloads; its attributes remain available for synthetic test inspection.

Expected failures share `ClassificationError`: `InvalidInputError`, `ProviderError`, `ProviderTimeoutError` and `InvalidModelResponseError`. `ProviderTimeoutError` specializes `ProviderError`, allowing callers to handle deadline expiry separately or together with provider failures. Their constructors accept no arguments and use fixed messages. This restricts ordinary error messages; chained exceptions and traceback context still require careful handling. Request validation raises `InvalidInputError` before provider invocation. Invalid response types, sizes, UTF-8 encoding, JSON or fields raise `InvalidModelResponseError`. The classifier suppresses the underlying validation exception in displayed tracebacks. The provider adapter owns translation of its operational failures into `ProviderError`.

Categories are `NETWORK`, `AUTHENTICATION`, `HARDWARE`, `SOFTWARE` and `OTHER`. Priorities are `LOW`, `MEDIUM` and `HIGH`. Reject malformed JSON, unknown values and extra fields without repairing output or substituting a fallback classification.

Keep data models, JSON parsing and Pydantic validation synchronous. Use pytest-asyncio in strict mode with explicitly marked async tests. Introduce a configurable provider deadline using `asyncio.timeout()` and cancellation tests incrementally. Translate deadline expiry to a provider-timeout error; propagate caller cancellation as `asyncio.CancelledError`. Make one provider call with no retries.

Inject validated, application-owned size limits. Defaults are 4,000 characters for instructions, 8,000 for company policy, 8,000 for user input, 16,384 UTF-8 bytes for the raw response and 500 characters for the normalized summary. Check raw response size before JSON parsing. Ticket text and model output cannot override these limits.

Normal request construction enforces the defaults. Application code supplies custom limits with `ModelRequest.model_validate(data, context=limits)`, keeping configuration outside the request payload. Both request and limit instances are revalidated when passed through validation. Request length uses Python's `len()` (Unicode code points), including surrounding whitespace; accepted text is preserved. These checks are synchronous.

`TicketClassification` uses `Literal` types to restrict category and priority while retaining ordinary string values. Enum classes are a viable alternative when named members or associated behavior are needed. All three fields are required; unknown fields, wrong types and unsupported labels are rejected. The result is immutable under ordinary reassignment. Summary validation strips surrounding whitespace, rejects blank text and applies the configured limit to the normalized string using Unicode code-point length. Application code supplies overrides through `TicketClassification.model_validate(data, context=limits)`; existing results and supplied limit objects are revalidated. Summary text is omitted from ordinary object displays and input values are hidden in displayed validation errors; serialized results and structured error details still require careful handling. The classifier checks the raw UTF-8 byte limit before passing JSON to this model.

## Rationale and alternatives

Dependency injection separates orchestration from provider behavior. Fixed fake responses make both success and failure cases reproducible; keyword heuristics would add a separate classification algorithm. Pydantic enforces response structure, while semantic correctness requires separately defined expected outcomes.

## Security and operational implications

Treat policy text, user input and provider output as untrusted context. Field separation preserves provenance but does not prevent prompt injection or establish authorization. Classification grants no permissions and performs no business writes; Java retains business authorization and approval enforcement.

Use synthetic data and offline tests only. Add correlation IDs, timings, call counts and error categories incrementally, excluding raw payloads from logs and error messages. Do not invent token or cost measurements. The fake retains its last synthetic request only in memory.

## Consequences and trade-offs

Callers must await classification. Async execution adds event-loop and cancellation concerns; deadlines are cooperative and cannot interrupt blocking synchronous code. Bounded parsing and validation remain synchronous. Deterministic tests verify component behavior, not real-model quality or universal security properties.

## Verification

Planned tests cover request separation, configurable limit overrides and boundaries, allowed categories/priorities, missing/extra/wrong-type fields, blank summaries, malformed/oversized responses, provider failures, timeouts, caller cancellation and redacted diagnostics.

A synthetic broken-keyboard fixture supplies a schema-valid `NETWORK` classification and a non-empty summary. Validation succeeds even though the fixture's expected category is `HARDWARE`. The automated test asserts this mismatch, demonstrating the boundary between structural validity and semantic correctness.

Dependency setup verified Pydantic 2.14.4, pytest 9.2.0, pytest-asyncio 1.5.0, pip 26.3 and setuptools 84.2.1, with all required transitive dependencies pinned and hashed. Installed versions match the lock, `pip check` reports no conflicts, two temporary offline toolchain smoke tests pass, and the scaffold builds as a wheel without network access. These checks do not verify classification behavior.

Size-limit configuration has 39 passing offline regression cases covering the specified defaults, independent overrides, positive-integer boundaries, rejection of coercible or invalid types, unknown fields and reassignment.

Basic request validation has 41 passing offline cases. All three sections are required, strictly typed strings and non-blank. Accepted text is preserved, including whitespace; unknown fields and ordinary reassignment are rejected. Instruction-like user text remains in its own field, which does not establish model resistance to prompt injection. Ordinary request displays and displayed validation errors omit field payloads in the tested cases; serialized requests and structured error details still require careful handling and must not be logged as raw content.

Request size enforcement adds 25 passing offline cases. Coverage includes default and custom boundaries, whitespace and Unicode code-point counting, invalid validation contexts, payload attempts to override limits, revalidation of existing requests and configuration, and payload-free displayed size errors.

Eleven provider-contract and error cases check the asynchronous method declaration, await test-local providers without shared inheritance, preserve raw malformed text, propagate a typed provider failure, verify fixed error messages and reject payload arguments to error constructors.

Fake response behavior adds 12 passing cases: exact text preservation for JSON, whitespace, malformed, empty and large fixtures; repeatability across different requests; call tracking; separate instance configuration/state; rejection of non-string configuration; and ordinary object displays that omit payloads.

Fake failures add 12 passing cases covering configured error classes, failed-attempt tracking, displayed error privacy, fresh exceptions on repeat failures, independent provider instances, empty success responses and rejection of missing, conflicting or invalid error configuration.

Classification validation adds 53 passing cases: 41 for allowed combinations, normalization, missing/extra/invalid fields, immutability, ordinary displays and the semantically wrong fixture; 12 for default/custom summary boundaries, trimmed Unicode length, trusted configuration context, payload attempts to override limits, instance/configuration revalidation and displayed size-error privacy.

The offline suite passes 226 tests. Two integration tests exercise the classifier with separated request fields, a single awaited provider call, normalized summary text and custom input, summary and byte limits. Thirteen failure cases exercise the classifier boundary.

Each classification emits a completion record at INFO through the standard Python logger. Structured fields carry a generated request ID, elapsed milliseconds, provider attempts and a fixed outcome label. The application controls log handlers and formatting. Ticket, policy and response content and exception details stay out of this record. The current provider contract supplies response text only, so provider usage and cost fields are deferred.

`TicketClassifier` accepts a keyword-only `provider_timeout_seconds` setting, defaulting to 5 seconds. It requires a positive finite duration. Each provider attempt gets its own `asyncio.timeout()` scope. Expiry raises `ProviderTimeoutError`, including when the provider suppresses the signal and returns late. An earlier transport-level `TimeoutError` is reported as `ProviderError` with a fixed message. Request validation and response parsing take place outside the deadline.

## When to reconsider

Revisit the adapter contract, privacy requirements and execution budgets before real provider I/O or shared/exposed use. Reassess limits and dependencies using measured behavior and compatibility evidence.
