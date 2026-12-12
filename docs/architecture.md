# IdentityHub AI — Architecture

**Updated:** 2026-12-12

**Scope:** Accepted project boundaries, the implemented Python AI components and synthetic Java ticket API, and proposed system design.

The [product overview](../README.md) describes business scenarios, target capabilities and implementation status. This document details component responsibilities, security boundaries and unresolved implementation decisions. Use the [ADR template](decisions/0000-template.md) when a consequential mechanism is selected.

## Status and authority

| Category | Current position |
|---|---|
| Accepted project requirements and boundaries | Keycloak owns identity management. Java owns business authorization, durable actions and approval enforcement; Python owns AI orchestration without independent authorization authority. Tenant isolation and explicit approval of agent-requested business writes are required. |
| Proposed architecture | Service topology, tenant model, delegation mechanism, storage layout, workflow framework, client authentication and deployment details below require decisions before their implementation. |
| Accepted ADRs | [Offline classification](decisions/0002-offline-ticket-classification.md) · [Read-only ticket lookup](decisions/0003-read-only-ticket-lookup.md) · [Classification CLI and local inference](decisions/0009-classification-cli-and-local-inference.md) · [Python service package layout](decisions/0010-python-service-package-layout.md) · [Java ticket API](decisions/0011-enterprise-ticket-api.md) |
| Implemented functionality | The Python classifier builds a bounded request, calls the injected provider once, and validates the response. The local MCP adapter exposes the synthetic lookup over stdio, and trusted startup configuration can select the Java-backed handler without a synthetic fallback. The model-selected workflow requires the proposed ticket ID to be the only distinct ID in the question, reads through an injected asynchronous boundary, revalidates the result and returns a fixed answer with a safe audit outcome. The Ollama adapter defaults to the classification schema and accepts a trusted response schema. The Java service exposes a read-only ticket API in an explicit loopback profile, and a bounded Python client reads it over HTTP. |
| Verified results | On 2026-12-09 all 388 Python tests and 17 Java tests passed offline. Python exercised all four synthetic access outcomes against the executable Java JAR. Two clean JAR builds produced matching SHA-256 hashes. On 2026-12-12, all 423 Python tests passed offline, and the reusable cross-process check passed against the executable JAR. It returned `OPEN` for permitted `T-1042`; forbidden `T-1043`, cross-tenant `T-2042` and missing `T-9999` returned unavailable. A cancelled lookup reaped its MCP child, a rejected proposal started no MCP child, a stopped Java API produced the fixed lookup failure, and the check confirmed MCP child exit and Java port closure. The workflow suite also covers caller cancellation during lookup. The Java suite passed 17 tests offline. |

The diagram and requirements below describe the target system. The model-selected workflow is implemented for deterministic offline verification, including a reusable cross-process check through the real MCP child and executable Java JAR. Live model evaluation and authenticated service integration are still planned.

## Product scope and engineering requirements

Build one coherent assistant for the synthetic tenants AtlasCo and BorealWorks: cited document Q&A, authorized ticket lookup and explicitly approved workflow actions. Tenant isolation covers business data, documents, citations, conversation memory, workflow state and caches.

Backend requirements include clear Java API contracts, transactions, concurrency, migrations, resilience, performance and diagnosable failures. Identity capabilities target OAuth/OIDC, SAML, federation and MFA, with Keycloak Authenticator/Event Listener/User Storage SPIs where integration requirements justify extensions. AI integration, structured outputs, MCP, RAG, bounded agents, memory, evaluation and AI security are central capabilities. Distributed eventing, clustering and cloud deployment remain conditional on operational requirements.

Initial delivery targets secure read-only business access, followed by cited document retrieval and approved workflow actions. Expanded federation/SPI coverage, Infinispan clustering, Kubernetes, AWS/Azure and multi-region deployment require explicit scope, operational justification and verification. No production-scale or compliance claims follow from a local demonstration.

## Proposed logical design

The diagram shows responsibilities and trust crossings, not a list of services to create immediately.

```mermaid
flowchart LR
    Client["CLI / later React UI"] -->|"sign-in"| KC["Keycloak"]
    Client -->|"authenticated request / explicit approval"| Java["Java enterprise-api"]
    Java -->|"issuer and signing-key validation"| KC
    Java -->|"authenticated, scoped user context"| AI["Python ai-service"]
    AI -->|"authorized context only"| Model["Stub / approved model provider"]
    AI -->|"tenant and document ACL checks"| Retrieval[("Retrieval and checkpoint storage")]
    AI -->|"validated tool proposal"| MCP["MCP adapter"]
    MCP -->|"scoped business call; Java rechecks"| Java
    Java -->|"tickets, approvals and audit"| Business[("Business storage")]
```

Java's public entry points and business tool endpoints can belong to one application. MCP is an adapter boundary; it does not automatically need a separate deployable gateway. PostgreSQL may host separate local databases/schemas, but shared infrastructure does not imply shared credentials or unrestricted table access.

| Component | Responsibility | Must not do |
|---|---|---|
| Keycloak | Authentication, token issuance and identity lifecycle; advanced extensions and federation in their milestones | Replace business resource/operation authorization |
| Java enterprise-api | Business validation, tenant/resource permissions, ticket APIs, authoritative approvals, durable actions, idempotency and business audit events | Trust a prompt, UI state or Python checkpoint as approval |
| Python ai-service | Provider adapter, structured parsing, retrieval, bounded orchestration, evaluation and workflow checkpoints | Invent entitlements, grant permissions or bypass Java for business writes |
| MCP adapter | Discover and expose allowlisted, typed capabilities backed by protected APIs | Treat tool annotations as access controls or use a universal privileged credential |
| Retrieval/storage | Store provenance, chunks, embeddings and ACL metadata; enforce trusted access constraints before model use | Expose snippets or citations before checking access |
| React/TypeScript client, later | Present chat, citations, tool outcomes and exact action proposals; collect explicit confirmation | Hold provider secrets or become the only authorization/approval check |

The exact propagation of Java-owned policy into retrieval remains a decision. Python must enforce verified constraints, fail closed when context cannot be validated, and never independently widen access.

## Trust boundaries and controls to implement

| Crossing | Required control and verification |
|---|---|
| Client to Java | Authenticate the caller; validate token signature, issuer, audience, expiry and relevant scopes/roles; resolve trusted tenant membership and resource permissions. Choose SPA/PKCE versus BFF/session design before browser implementation, including XSS/CSRF implications. |
| Java to Keycloak | Pin an approved issuer and client/audience contract; define key rotation, availability and session/revocation behavior. Do not accept arbitrary issuer/JWKS URLs from requests. |
| Java to Python | Authenticate the workload and bind a verifiable subject, tenant, permissions/context lifetime and request correlation. Plain user/tenant headers or service identity alone are insufficient delegation. |
| AI/MCP to Java tools | Validate allowlisted tool names and schemas, authenticate and authorize each operation, bound output/time/cost, and recheck current permissions at execution. |
| Retrieval to tenant data | Apply tenant and document ACL constraints before content reaches a provider; enforce access to source/citation endpoints and handle permission changes and deletion. |
| AI to provider | Send only the minimum authorized synthetic content; never user access/refresh tokens or application credentials as prompt content. Define provider data handling and approve live calls and spending explicitly. |
| Workflow to approval/action | Keep Java's approval and action state authoritative; enforce identity/action binding, expiry, replay prevention, idempotency and safe crash recovery. |
| Services to storage/telemetry | Use restricted roles, explicit data/migration ownership and bounded retention. Redact logs, traces and audit payloads; do not expose credentials or document bodies. |

Initial provider and tool prototypes use deterministic stubs and synthetic fixtures in isolated development environments. Development endpoints remain restricted to that context. Before shared/exposed use, require the relevant authentication and authorization boundaries, with no development bypass carried forward.

## Proposed read and write flows

For a read, Java validates the caller and requested access before invoking Python with authenticated, scoped context. Python validates the response/tool proposal, enforces retrieval constraints from the accepted policy model and uses the least permitted context. Java authorizes any business tool lookup again. Citations must refer to retrieved, authorized sources; insufficient evidence produces abstention.

For an agent-requested write:

1. Python produces a proposal with a bounded, validated action and arguments.
2. Java validates the proposed business operation and stores its authoritative proposal/approval state.
3. The client presents the exact action for explicit confirmation. Confirmation is authenticated and bound to the approver, tenant, normalized action, expiry and relevant resource version.
4. At execution, Java rechecks current authorization, approval validity and action identity. A changed action or stale approval cannot silently authorize a new operation.
5. Java durably records the action outcome and idempotency result, with approval consumption and the business write in one transaction where feasible. Audit durability must be designed with the same failure cases.
6. Python records the workflow outcome using the Java result. After a timeout or crash, reconcile through the idempotency contract before retrying. Cancellation does not roll back an already committed action.

Approval schema, transaction boundaries, reapproval rules, compensation and any outbox are proposed mechanisms pending ADRs. Model text, tool results and Python checkpoints cannot create an authorized approval record by themselves.

## Data ownership, lifecycle and ingestion

Proposed ownership is Java for business data, approvals and business audit; Python for retrieval indexes and orchestration checkpoints; Keycloak for its own identity store. Assign separate database roles and migration ownership. Decide where tenant membership and document ACL policy are authoritative before persistence integration.

Retain source identifiers, checksums, document versions and chunk provenance. Validate file types and sizes, bound extraction time, reject unsupported inputs and prevent documents from causing unrestricted external fetches. Treat extracted content and tool results as untrusted even when the source is authorized.

Specify update, deletion and permission-revocation propagation across documents, chunks, embeddings, citations, memory, checkpoints and caches. Cache keys and state access must reflect tenant, subject/permissions and relevant versions. Define backup/restore and retention expectations when storage is introduced.

Start with synthetic fixtures and PostgreSQL/pgvector as the roadmap's storage direction, adding full-text retrieval for comparison. Row-level security, schema separation and graph storage are decisions to evaluate, not protections already implemented.

## Evaluation, security and observability from the first milestone

| Stage | Evidence to introduce |
|---|---|
| Provider integration | Deterministic fixtures; input, malformed-response, no-key, timeout and provider-failure checks; redaction check; request ID, elapsed time, error category and available usage/cost counters |
| First tools / MCP | Versioned selection/argument cases; unknown tool, invalid schema, unauthorized request and poisoned-result tests; tool-call outcomes and correlation |
| Java/IAM integration | JUnit/integration checks for missing/invalid/expired tokens, wrong issuer/audience, scope/ACL failures and cross-tenant substitution; end-to-end request traces |
| Retrieval | Labeled source questions, recall/relevance, groundedness, citation and abstention evaluation; injection, cross-tenant and document-ACL denial; update/delete/revocation tests |
| Agents, approvals and memory | Bounded steps/budgets, forged/expired/replayed approvals, changed permissions, ambiguous failures, restart recovery, duplicate-write prevention and memory isolation/deletion |
| Operational readiness | Baseline latency/cost, capacity and failure tests, OpenTelemetry across services, CI/security scans, dashboards, runbooks and deployment evidence |

Use pytest/JUnit and curated synthetic fixtures as their modules appear. Version evaluation cases, expected behavior, model/prompt/tool/dataset settings and limitations. Keep deterministic tests separate from explicitly approved live evaluations. Choose quality/performance thresholds after baselines; any unauthorized read/write observed in regression is a failure. Test success does not prove universal isolation.

Threat modeling begins with each new boundary. Security regression testing, evaluation and observability are continuous requirements. Introduce CI when repeatable tests exist and expand coverage as components are integrated.

## Alternatives and unresolved decisions

The selected split pairs Java/Spring business APIs and transactions with Python model integration and retrieval orchestration. It adds interservice contracts, authentication and tracing requirements while keeping business authority in Java. An all-Java implementation would reduce runtime and interservice complexity; an all-Python implementation could also consolidate deployment but would replace the selected Java/Spring business layer. Neither alternative removes the need to separate business authorization from AI orchestration. Changes require an architectural decision supported by technical and operational evidence.

The following ADR topics include unresolved product design questions. The local inference benchmark verified the pinned client, runtime and model combination and informed the initial 35-second Ollama deadline. [CPU benchmark](../tests/evaluation/ollama-cpu-baseline.md)

| ADR topic | Decision to resolve and meaningful alternative |
|---|---|
| 0001 — Scope and boundaries | Document the accepted responsibility split and decide process/API boundaries; compare one Java API plus one Python service with further decomposition and single-language alternatives |
| 0002 — Provider adapter | Initial offline design accepted; live-provider SDK, data handling and operational budgets remain to be selected and verified against a framework-based alternative |
| [0003 — Read-only ticket lookup](decisions/0003-read-only-ticket-lookup.md) | The synthetic lookup and its optional stdio adapter are implemented and verified with MCP `2026-07-28` and the official Python SDK `mcp==2.3.0`. Trusted startup selection can bind the same tool to the Java-backed handler. |
| 0004 — Identity/tenant model | Shared realm versus realm per tenant; membership/ACL authority, scoped delegation, revocation and browser authentication |
| 0005 — RAG data model | PostgreSQL/pgvector/full-text versus separate vector storage; schema/role ownership, migrations, ACL propagation and row-level security |
| 0006 — Agent orchestration | Persisted bounded state machine versus LangGraph; authoritative approval schema, checkpoints, replay, recovery and retention |
| 0007 — Graph adoption | Relational joins/hybrid retrieval versus Neo4j/GraphRAG on a labeled relationship question set; keep/reject based on evidence |
| 0008 — Operations | Compose and CI first; workload, latency, cost and availability targets; criteria and authorization for Kubernetes/cloud, backups and eventing |

Python 3.11.9 and optional MCP SDK 2.3.0 were verified on Windows x64. Stdio tests covered discovery, scoped reads, protocol errors, invalid results, size limits, timeout, cancellation and subprocess cleanup. With MCP imports disabled for the test process, all 324 existing tests passed and the four MCP test modules skipped. Verify official release documentation, compatibility and security support before introducing dependencies, and record tested versions and integration results.

## Implementation milestones and repository structure

The Python service groups classification, concrete model providers and read-only ticket tools under `services/ai-service/src/identityhub_ai/`. Shared contracts and the CLI entry point live at the package root. Other application and infrastructure directories are introduced with their first implementation artifacts.

| Timing | Paths and purpose |
|---|---|
| Documentation foundation | `README.md`, `.gitignore`, `docs/architecture.md` and `docs/decisions/` |
| Provider integration | `services/ai-service/`, including its own tests and dependency definition |
| Evaluation fixtures and baselines | `data/synthetic/`, `tests/evaluation/`; keep curated cases/baselines trackable |
| Java integration | `services/enterprise-api/`; `tests/e2e/` when cross-component scenarios exist |
| Local IAM and infrastructure | `keycloak/realm-config/`, `infra/compose/` |
| Repeatable automated checks | `.github/workflows/` |
| Advanced IAM / client milestones | `keycloak/providers/`, `frontend/` |
| Justified later operational work | `infra/kubernetes/` and a cloud infrastructure path when selected |

Module tests stay with their modules; shared evaluation and end-to-end tests justify root test directories. Store generated local models, indexes, uploads, conversations and raw evaluation runs in ignored `data/local/`, `.cache/` or `artifacts/local/` when those capabilities are introduced.

Avoid separate gateway, approval, graph, cache or broker services without a demonstrated boundary or operational need. LangGraph, Spring AI, Redis, Kafka, Neo4j, Kubernetes and cloud deployment require defined requirements, comparison with simpler alternatives and measurable verification criteria. Adoption must not imply functionality or operational guarantees that have not been implemented and verified.
