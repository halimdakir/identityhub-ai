# ADR-0009 — Classification CLI and local inference

**Accepted on 2026-12-05** by the project owner. This extends [ADR-0002](0002-offline-ticket-classification.md). The simulated CLI is implemented. Local inference is planned.

The CLI reads a synthetic ticket from standard input and writes one validated `TicketClassification` object to standard output. Application code supplies policy, limits and the provider. The default `FakeProvider` returns a fixed fixture and the CLI identifies simulation on standard error. The CLI calls the same async classifier as library callers.

For actual inference, add an explicitly selected Ollama adapter for a locally hosted open-weight model. Keep the endpoint on loopback and model selection in trusted configuration. Local hosting avoids per-request API fees and requires local memory, compute and model lifecycle management. A paid hosted API would move those operational demands to a vendor and introduce credentials, external data transfer and spending controls.

The CLI accepts `--provider fake` to select simulation explicitly. The reserved `--provider ollama` selection fails before reading the ticket until the adapter is wired. Expected failures keep standard output empty and use fixed diagnostics on standard error. Exit code `2` signals invalid arguments, unreadable or invalid input, or an unavailable provider selection. Exit code `1` signals other expected classification errors.

Verify model licensing, hardware fit, artifact identity and client compatibility before selecting a model and dependency pins. Use JSON Schema-constrained generation where the selected runtime and model support it. The classifier still validates returned JSON in application code. Bound the transport response, preserve cancellation and make one provider attempt. A failed real-provider request must surface as a failure.

Benchmark local inference on the intended hardware before choosing an operational provider timeout. Record model identity, settings, cold and warm timings, and available usage for labeled synthetic tickets. Evaluate schema validity and category correctness separately. Model downloads, installation and live runs require their own authorization.
