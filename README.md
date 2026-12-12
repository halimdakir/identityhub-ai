# IdentityHub AI

**Secure Enterprise Knowledge & Workflow Assistant**

IdentityHub AI is a multi-tenant enterprise AI platform designed to connect employees with their organization's internal knowledge, business data and software systems through intelligent assistants.

The platform combines retrieval-augmented generation (RAG), large language models (LLMs), Model Context Protocol (MCP) and controlled AI agents with enterprise identity management, fine-grained authorization and auditable workflow execution.

Unlike a standalone chatbot, IdentityHub AI is designed to retrieve organization-specific information and interact with business services within the authenticated user's permissions. Sensitive actions require explicit approval before execution.

> **Project status:** In development. The in-process Python classifier accepts ticket text and returns a validated classification through an injected asynchronous provider. A read-only Java ticket API and a local MCP adapter are implemented for synthetic data. A model-selected read gates the proposed ticket ID against the question, reads through MCP and returns a fixed answer. The Ollama adapter keeps classification as its default response schema and accepts a trusted lookup schema. Live model evaluation and authenticated identity remain in progress.

## Business problem

Organizations often distribute their knowledge across documents, databases, internal applications and external services. Employees must search multiple systems to find information or complete routine tasks. Conventional AI assistants can help with discovery but may lack reliable source attribution, enterprise access controls and safeguards for business actions.

IdentityHub AI addresses these challenges through a unified conversational interface designed to:

- Retrieve relevant information from authorized enterprise sources.
- Generate grounded answers with traceable citations.
- Integrate AI assistants with existing business APIs and tools.
- Automate multi-step workflows within controlled execution boundaries.
- Protect organizational data through identity management, access control and tenant isolation.

## Product capabilities

The following capabilities form the target product scope.

| Capability | Description |
| --- | --- |
| Enterprise knowledge assistant | Ask natural-language questions about internal policies, manuals and documents, with source citations or explicit abstention when evidence is insufficient. |
| Intelligent retrieval | Ingest, chunk, index and search enterprise documents using embeddings, vector search and hybrid retrieval. |
| Enterprise tool integration | Discover and invoke narrowly scoped business tools through MCP and structured function calling. |
| Agentic workflows | Execute bounded, multi-step workflows with persisted state, controlled retries and safe recovery. |
| Human-in-the-loop approval | Present proposed sensitive actions for explicit approval and enforce authorization before execution. |
| Context and memory | Maintain conversational context and tenant-scoped persistent memory subject to access and retention policies. |
| Enterprise identity and access | Support SSO, MFA, OAuth 2.0, OpenID Connect, role- and resource-based authorization, and enterprise identity federation. |
| Multi-tenancy | Isolate documents, tickets, conversations, memory and other resources across organizations. |
| AI evaluation and observability | Measure retrieval quality, groundedness, tool execution, security regressions, latency and model usage costs. |
| Auditability | Record relevant access, approvals and business actions through redacted, traceable audit events. |

## Example business scenarios

The reference implementation uses two fictional organizations, **AtlasCo** and **BorealWorks**, with synthetic employees, policies, documents and support tickets.

### 1. Enterprise knowledge discovery

An employee asks: *“What is our company's remote working policy?”*

The assistant retrieves relevant sections from documents the employee is authorized to access, generates a grounded answer and returns citations to the original sources. If no sufficient authorized evidence exists, it abstains rather than inventing an answer.

### 2. Intelligent business data access

An employee asks: *“Show me my open IT support tickets.”*

The model proposes a typed tool call. The AI service validates its arguments and invokes an MCP tool backed by the enterprise API. The Java backend verifies the caller's permissions and tenant context before returning the requested records.

### 3. Controlled workflow automation

An employee asks: *“Create a follow-up ticket for my VPN problem.”*

The assistant retrieves the relevant ticket, prepares the proposed action and presents it for confirmation. The backend verifies approval, current authorization and action details before creating the ticket. The result is recorded and returned to the user. Idempotency and recovery mechanisms protect against duplicate actions during retries or interruptions.

### 4. Tenant isolation

An AtlasCo employee attempts to retrieve BorealWorks documents or support tickets. The trusted application and retrieval layers reject access regardless of what the prompt or model requests.

## System architecture

IdentityHub AI separates identity management, business authorization, AI orchestration and presentation. The architecture is designed to integrate AI with enterprise systems without giving the model independent authority to access data or perform actions.

```mermaid
flowchart TD
    USER["Enterprise users"] --> UI["Enterprise AI Portal<br/>React · TypeScript"]
    UI <-->|"OIDC login / SSO"| KC["Identity & Access Management<br/>Keycloak · OAuth 2.0 · OIDC · MFA"]
    UI -->|"Authenticated API requests"| API
    API -.->|"Trusted issuer / JWKS"| KC

    subgraph BACKEND["Enterprise application services"]
        API["Enterprise API<br/>Java · Spring Boot · Spring Security<br/>Business authorization · Approvals · Audit"]
        AI["AI Orchestration Service<br/>Python · FastAPI<br/>LLM integration · Agents · Memory"]
        API <-->|"Authenticated service calls / scoped delegation"| AI
        MCP["MCP Tool Adapter<br/>Typed tools · Validated execution"]
        AI -->|"MCP tool calls"| MCP
        MCP -->|"Authorized business API calls"| API
        RAG["Knowledge Retrieval<br/>Ingestion · Embeddings · Hybrid RAG<br/>Tenant and document access filtering"]
        AI <--> RAG
    end

    API <-->|"Business data / durable approvals"| DB[("PostgreSQL<br/>Business storage")]
    AI <-->|"Scoped memory / workflow checkpoints"| STATE[("AI state storage<br/>PostgreSQL")]
    RAG <-->|"Authorized retrieval"| VECTOR[("Knowledge index<br/>PostgreSQL · pgvector")]
    AI <-->|"Bounded inference / structured outputs"| LLM["LLM Provider<br/>OpenAI · Azure OpenAI · Alternatives"]
    RAG -.-> GRAPH["Optional graph retrieval<br/>Neo4j · GraphRAG"]

    OPS["Infrastructure & Operations<br/>Docker · CI/CD · OpenTelemetry<br/>Prometheus · Grafana"]
    OPS -.-> API
    OPS -.-> AI
    OPS -.-> KC

    classDef identity fill:#e8f4ec,stroke:#39845a,color:#173d27
    classDef backend fill:#e8f0fa,stroke:#4978ac,color:#193955
    classDef ai fill:#f1eafa,stroke:#9270c4,color:#382353
    classDef storage fill:#f7f0e2,stroke:#aa874b,color:#493719
    classDef optional fill:#f3f4f6,stroke:#8b919a,color:#374151,stroke-dasharray:5 4
    class KC identity
    class API,MCP backend
    class AI,RAG,LLM ai
    class DB,STATE,VECTOR storage
    class GRAPH optional
```

*Target logical architecture. Service boundaries, delegation mechanisms, storage ownership and deployment topology are subject to architectural validation. The MCP adapter and retrieval component are logical components, not necessarily independently deployed services. PostgreSQL stores are logical ownership boundaries and may share a local instance with distinct database roles. Optional graph retrieval is conditional.*

### Component responsibilities

| Component | Responsibility |
| --- | --- |
| Enterprise AI Portal | Conversational interface, source citations, workflow status and approval interactions. |
| Keycloak | Authentication, identity federation, SSO, MFA and token issuance. |
| Enterprise API | Business rules, resource and tenant authorization, transactional operations, durable approvals and business audit events. |
| AI Orchestration Service | Provider integration, prompt/context construction, structured outputs, retrieval orchestration, bounded agents and conversation management. |
| MCP Tool Adapter | Narrow, typed business capabilities exposed through MCP; delegates authoritative authorization and business execution to the enterprise API. |
| Knowledge Retrieval | Document ingestion, chunking, indexing, access-filtered retrieval, provenance and citations. |
| Persistence | Business records, vector indexes and AI workflow state with explicit ownership and restricted database access. |
| Infrastructure & Operations | Reproducible environments, automated verification, deployment, monitoring and tracing. |

## AI engineering

### Retrieval-augmented generation

The retrieval pipeline is designed to process synthetic enterprise documents, generate embeddings, index content and retrieve relevant evidence using semantic and keyword search. Tenant and document-level permissions must be enforced before retrieved content reaches the model. Answers should cite the actual evidence used or abstain when evidence is insufficient.

### Tool calling and MCP

Language models can propose structured tool calls, but trusted code validates tool names, argument schemas and execution constraints. MCP provides a standardized interface for interacting with enterprise capabilities. The enterprise API remains responsible for authorization and business operations; MCP is not a substitute for access control.

### Agents and workflow automation

Agents coordinate bounded sequences of retrieval, reasoning and tool execution. The workflow engine is designed to manage state, execution budgets, approval requirements, retries and recovery. Durable business writes remain under backend control.

### Evaluation

Evaluation is designed into the system from the first capability. Versioned synthetic cases and deterministic tests cover answer grounding, citation correctness, retrieval quality, structured output validation, tool selection and authorization failures. Explicitly authorized live-model evaluations complement these tests and measure quality, latency and usage cost.

## Security and trust model

**The AI model proposes; trusted application code authorizes and executes.**

- **Identity:** Keycloak authenticates users and issues tokens; resource servers verify trusted issuer, audience, signature, lifetime and applicable authorization constraints.
- **Tenant isolation:** Verified identity and resource policy determine access. Model-generated tenant identifiers or tool arguments cannot grant permissions.
- **Secure delegation:** Internal calls require authenticated service identity and trustworthy scoped user delegation. Service credentials alone do not authorize impersonation.
- **Retrieval security:** Enforce access permissions before model context construction and when accessing citations, memory, caches or resumed workflows.
- **AI safety:** Treat retrieved content, prompts, model output and tool results as untrusted. Validate outputs and constrain tool access, network access, execution budgets and outbound data.
- **Approval integrity:** Bind approvals to the user, tenant, exact action and expiry; recheck current permissions and relevant resource state at execution.
- **Data protection and audit:** Keep credentials and user tokens out of model prompts and logs. Apply retention and deletion policies to documents, embeddings, conversations, checkpoints and traces.

Security controls are intended to be verified through positive and negative tests, including cross-tenant access, prompt injection, revoked permissions and forged or expired approvals. Passing a finite test suite does not establish universal security guarantees.

## Technology stack

The following is the target technology direction. The initial Python module has verified dependency pins in its [package configuration](services/ai-service/pyproject.toml) and [lockfile](services/ai-service/requirements-dev.lock). Versions for other components remain to be selected and verified.

| Layer | Planned technologies |
| --- | --- |
| Frontend | React, TypeScript, Vite |
| Enterprise backend | Java, Spring Boot, Spring Security, REST APIs |
| Identity management | Keycloak, OAuth 2.0, OIDC, JWT/JWKS, PKCE, MFA, SAML and custom Java SPIs |
| AI service | Python, FastAPI, Pydantic, direct model SDKs |
| AI integration | LLM APIs, structured outputs, function calling, MCP, JSON-RPC |
| Data and retrieval | PostgreSQL, pgvector, embeddings, semantic and hybrid search |
| Testing and evaluation | JUnit, Pytest, Testcontainers, versioned AI evaluation datasets |
| Local infrastructure and CI | Docker, Docker Compose, GitHub Actions |
| Observability | OpenTelemetry, Prometheus, Grafana |

**Conditional extensions:** LangGraph for durable agent orchestration, Spring AI for Java-native AI integration, Neo4j/GraphRAG for relationship-aware retrieval, Redis/Infinispan for caching, Kafka for event-driven communication, Kubernetes and Azure/AWS for deployment. These will be introduced only when justified by the architecture and measurable requirements.

## Repository structure

The following is the intended layout. Directories are introduced incrementally as their components are implemented.

```text
IdentityHub/
├── README.md
├── .gitignore
├── docs/
│   ├── architecture.md
│   └── decisions/
├── services/
│   ├── enterprise-api/     # Java / Spring Boot
│   └── ai-service/         # Python / FastAPI
├── keycloak/
│   ├── realm-config/
│   └── providers/          # Java identity extensions
├── frontend/               # React / TypeScript
├── data/
│   └── synthetic/
├── tests/
│   ├── e2e/
│   └── evaluation/
├── infra/
│   ├── compose/
│   └── kubernetes/         # Conditional deployment extension
└── .github/
    └── workflows/
```

## Implementation roadmap

| Milestone | Target deliverable |
| --- | --- |
| AI integration and tools | Structured model responses and a local assistant interacting with typed tools through MCP. |
| Enterprise API and IAM | Java business APIs, Keycloak authentication, secure service integration and tenant-aware authorization. |
| Enterprise knowledge | Document ingestion, hybrid RAG, access-filtered retrieval and verifiable citations. |
| Workflow automation | Stateful agents, conversational memory, approval enforcement and safe recovery. |
| Advanced retrieval and evaluation | Measured retrieval quality, security regression tests and assessment of graph-enhanced retrieval. |
| Product integration and operations | Enterprise portal, advanced IAM extensions, reproducible deployment, automated tests and monitoring. |

## Getting started

Run the simulated CLI from the repository root in PowerShell with the prepared project environment:

```powershell
Push-Location services/ai-service/src
'A key broke on the synthetic test keyboard.' | ..\.venv\Scripts\python.exe -E -s -B -m identityhub_ai
Pop-Location
```

The command reads one ticket through end-of-input. Standard output contains a single validated JSON classification. Standard error identifies the simulated provider. The default fixture returns `OTHER`, `LOW` and `Simulated classification fixture.` for every accepted ticket. [CLI and local inference decision](docs/decisions/0009-classification-cli-and-local-inference.md)

Use `--provider fake` to select simulation explicitly. With the optional HTTPX dependencies installed and the pinned model available on a local-only Ollama server at `127.0.0.1:11434`, `--provider ollama` selects actual inference with a 35-second deadline. Standard error identifies successful local inference and the selected model. A successful classification exits with code `0`. Invalid arguments, invalid or unreadable input, and a missing optional client exit with code `2`. Other expected classification failures exit with code `1` and leave standard output empty.

Construct `TicketClassifier` with a provider, company policy and optional `ClassificationLimits`. Call `await classifier.classify(ticket_text)` to build the request, await one provider call and validate the returned JSON against `TicketClassification`. The classifier enforces the UTF-8 response byte limit before parsing.

With the package on the Python import path, this example exercises the classifier offline. The fake supplies the response selected for the synthetic ticket.

```python
import asyncio

from identityhub_ai.classification.ticket_classifier import TicketClassifier
from identityhub_ai.providers.fake_provider import FakeProvider

provider = FakeProvider('{"category":"HARDWARE","priority":"LOW","summary":"Broken key."}')
classifier = TicketClassifier(provider, company_policy="Use LOW for a single broken key.")
result = asyncio.run(classifier.classify("A key broke on the synthetic test keyboard."))
print(result.category, result.priority, result.summary)  # HARDWARE LOW Broken key.
```

The dependency lock targets CPython 3.11 on Windows x64; the verified local interpreter is Python 3.11.9. With the module's isolated `.venv` and locked dependencies installed, run the current tests from the repository root:

```powershell
.\services\ai-service\.venv\Scripts\python.exe -I -B -m pytest -c services/ai-service/pyproject.toml services/ai-service/tests -q -p no:cacheprovider
```

The library example above was verified from the classifier wheel. With the optional Ollama and MCP dependencies available, the source suite passes 423 offline tests. Simulated Ollama exchanges cover classification, the lookup proposal schema, failures, response size limits, timeouts and cancellation. Eight scripted ticket lookup cases check tool selection, exact arguments and execution outcomes with synthetic access scopes. The workflow suite rejects proposals that do not match the question before reading and covers caller cancellation during lookup. The local MCP adapter exposes the same read-only lookup over stdio and has subprocess tests for discovery, scoped results, protocol errors and cleanup. [Classifier contract](docs/decisions/0002-offline-ticket-classification.md) · [Ticket lookup evaluation](tests/evaluation/ticket-lookup-v1.md) · [MCP adapter](docs/decisions/0003-read-only-ticket-lookup.md#local-mcp-adapter)

The Java enterprise API exposes a read-only ticket lookup in its explicit loopback fixture profile. The Python client verified the permitted, forbidden, cross-tenant, and missing cases against the executable JAR. The Java suite passes 17 tests, and two clean JAR builds matched on the pinned toolchain. Trusted startup configuration can select the Java API as the MCP handler's backend; Java remains authoritative and there is no synthetic fallback. A reusable cross-process check runs the deterministic model-selected workflow through the real MCP child to that JAR, verifies the four access outcomes, cancellation cleanup, a rejected proposal that starts no MCP child, and a fixed failure after Java stops, and confirms MCP child exit and Java port closure. Selecting that backend requires the optional HTTPX dependency in addition to the MCP extra. [Java ticket API and local run instructions](docs/decisions/0011-enterprise-ticket-api.md) · [Cross-process check](tests/e2e/model_selected_ticket_read.py)

In a six-call CPU benchmark, all replies passed schema validation. On five distinct synthetic tickets the model matched all five categories and four priorities. The same ticket took 8.046 seconds cold and 2.041 seconds warm. [Benchmark results and settings](tests/evaluation/ollama-cpu-baseline.md) · [Benchmark cases and policy](data/synthetic/ticket-classification-v1.json)

## Project documentation

- [System architecture](docs/architecture.md) — technical design, trust boundaries and proposed mechanisms.
- [Architecture decision records](docs/decisions/) — architectural alternatives, decisions and trade-offs.

## Project scope

IdentityHub AI is an enterprise knowledge and workflow assistant under development, designed around realistic AI and identity management requirements. It uses fictional organizations and synthetic business data. It does not claim live customers, production-scale operation or compliance certification.
