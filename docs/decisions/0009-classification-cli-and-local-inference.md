# ADR-0009 — Classification CLI and local inference

**Accepted on 2026-12-05** by the project owner. This extends [ADR-0002](0002-offline-ticket-classification.md). Simulation and the local Ollama adapter are implemented.

The CLI reads a synthetic ticket from standard input and writes one validated `TicketClassification` object to standard output. Application code supplies policy, limits and the provider. The default `FakeProvider` returns a fixed fixture and the CLI identifies simulation on standard error. The CLI calls the same async classifier as library callers.

For actual inference, add an explicitly selected Ollama adapter for a locally hosted open-weight model. Keep the endpoint on loopback and model selection in trusted configuration. Local hosting avoids per-request API fees and requires local memory, compute and model lifecycle management. A paid hosted API would move those operational demands to a vendor and introduce credentials, external data transfer and spending controls.

The CLI accepts `--provider fake` for simulation and `--provider ollama` for local inference. Actual inference uses the pinned model and requires the optional HTTPX dependency. Expected failures keep standard output empty and use fixed diagnostics on standard error. Exit code `2` signals invalid arguments, unreadable or invalid input, or a missing optional client. Exit code `1` signals other expected classification errors.

Verify model licensing, hardware fit, artifact identity and client compatibility before selecting a model and dependency pins. Use JSON Schema-constrained generation where the selected runtime and model support it. The classifier still validates returned JSON in application code. Bound the transport response, preserve cancellation and make one provider attempt. A failed real-provider request must surface as a failure.

Benchmark local inference on the intended hardware before choosing an operational provider timeout. Record model identity, settings, cold and warm timings, and available usage for labeled synthetic tickets. Evaluate schema validity and category correctness separately. Model downloads, installation and live runs require their own authorization.

The transport configuration builds the base URL from the fixed IPv4 loopback address and a configurable port. It sets an initial HTTP response envelope limit of 64 KiB. The adapter applies that limit before decoding the envelope. The classifier separately validates the size and schema of the extracted model reply.

The initial benchmark target is a Windows x64 laptop with an Intel Core i7-1165G7 and 16 GiB RAM. Start with a CPU baseline. The roughly 986 MB weights make this model a reasonable candidate. Loading memory, context memory, latency and classification quality will be measured during the benchmark.

| Component | Pin | Evidence |
|---|---|---|
| Python client | HTTPX `0.28.1` | The PyPI metadata supports Python 3.11 and the optional lock adds six wheel pins to the existing development lock. [PyPI metadata](https://pypi.org/project/httpx/0.28.1/) · [Optional lock](../../services/ai-service/requirements-ollama.lock) |
| Runtime | Ollama `0.40.21`, `ollama-windows-amd64.zip` | Release asset SHA-256 `fa72024c5efea1161a595d09838e045f2a100feb8ab0c01f4d5b3c9d92c64130`. [Official release assets](https://github.com/ollama/ollama/releases/expanded_assets/v0.40.21) |
| Local model | `qwen2.5:1.5b-instruct-q4_K_M`, Apache-2.0 | Registry manifest SHA-256 `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`. The digest covers the manifest for the weights, template and other layers. Check the installed model against this digest before benchmarking. [Ollama model entry](https://ollama.com/library/qwen2.5:1.5b-instruct-q4_K_M) · [Qwen model card](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct) |

The adapter disables redirects and environment proxy configuration. It sends a nonstreaming request to the local chat API with the classifier's JSON Schema in `format` by default. A trusted caller can supply another schema, such as the lookup decision schema. The adapter snapshots that schema and leaves response validation to the caller. An initial output budget of 256 tokens applies. HTTPX reads the response incrementally to enforce the envelope byte cap before parsing. The classifier owns the provider deadline and validates the extracted `message.content`. Run the daemon in local-only mode when authorized. [Structured outputs](https://docs.ollama.com/capabilities/structured-outputs) · [Local-only mode](https://docs.ollama.com/faq#how-do-i-disable-ollamas-cloud-features)

On 2026-12-06 the installed artifacts matched the pins and the classifier completed six CPU requests. The Ollama CLI uses an initial 35-second deadline based on the cold loading time, measured generation speed and configured 256-token limit. [CPU benchmark and timeout calculation](../../tests/evaluation/ollama-cpu-baseline.md)
