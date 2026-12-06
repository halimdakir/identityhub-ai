# ADR-0010 — Python service package layout

The project owner accepted this layout on 2026-12-06 as a single migration of the Python library's import paths.

| Package | Modules moved from `identityhub_ai` |
|---|---|
| `identityhub_ai.classification` | `ticket_classification`, `ticket_classifier` |
| `identityhub_ai.providers` | `fake_provider`, `ollama_config`, `ollama_provider` |
| `identityhub_ai.tools` | `ticket_lookup`, `ticket_lookup_proposal`, `synthetic_ticket_lookup`, `ticket_lookup_workflow` |

Library callers import moved modules from the package in the table. The package root owns `ModelRequest`, the `ModelProvider` protocol, `ClassificationLimits`, provider deadlines and the exception hierarchy in their existing modules. Both workflows use these contracts and receive their provider from the caller.

Ollama depends on the classification output model to request its JSON Schema. Keeping the provider protocol at the root makes that dependency one-way. A separate shared package would require five more import migrations. The lookup workflow validates the model's proposal and supplies caller scope directly to the lookup handler.

The CLI entry point is `python -m identityhub_ai`. It loads the HTTPX-backed adapter when the caller selects Ollama. The classifier and lookup workflow emit records under the established logger names `identityhub_ai.ticket_classifier` and `identityhub_ai.ticket_lookup_workflow`, respectively.
