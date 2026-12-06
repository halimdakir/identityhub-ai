# Synthetic ticket lookup evaluation

A deterministic provider replays eight prescribed JSON replies. Each case supplies an independent expected decision and execution outcome. The workflow parses the reply and calls the real in-memory lookup when permitted by the proposal schema. The synthetic caller belongs to AtlasCo. [Cases, caller scope and fixture records](../../data/synthetic/ticket-lookup-v1.json)

| What the evaluation checks | Observed |
|---|---|
| Dispatch of the six valid scripted decisions | Four selected the lookup and two skipped it, matching all six labels. |
| Exact arguments at the handler | All four dispatched calls used the expected ticket ID and the application-supplied caller. |
| Execution outcomes across all eight cases | One returned the expected ticket and status, two skipped lookup, two returned unavailable, one failed result validation and two rejected the proposal. |
| Unauthorized disclosure | Zero records returned for the same-tenant forbidden ID and the cross-tenant ID. The caller's permitted set deliberately included the cross-tenant ID. |
| Extra actions | Zero retries or follow-up calls. The poisoned status contained an instruction to fetch another ticket. Status validation failed and the workflow stopped after the original lookup. |

These are regression results for prescribed replies. Model selection accuracy requires inference over the questions. To reproduce the offline evaluation from the repository root:

```powershell
.\services\ai-service\.venv\Scripts\python.exe -I -B -m pytest -c services/ai-service/pyproject.toml services/ai-service/tests/test_ticket_lookup_evaluation.py -q -rs -p no:cacheprovider
```

The 2026-12-06 verification run reported `8 passed in 0.27s`.

## Local model feasibility

The portable Ollama 0.40.21 runtime and Qwen2.5 1.5B Q4_K_M weights are present locally. The installed manifest matched the pinned SHA-256 digest. The chat template matched its manifest digest and contains branches for both `.Tools` and `.ToolCalls`. That establishes template support for representing tools. Native behavior at the HTTP response boundary still needs a live probe. The previous CPU benchmark exercised classification with a JSON Schema. [Artifact pins and classification measurements](ollama-cpu-baseline.md)

A separately authorized probe could use the `allowed` and `general` questions in both modes, for four CPU requests on loopback. Only the questions and application-owned selection policy and contract would go to the model. The probe would stop after selection, then shut down the server.

- **Structured JSON:** Supply the decision schema in `format` and parse `message.content`. The current adapter requests the classification schema, so the probe needs a lookup-specific request.
- **Native tool calling:** Supply one `lookup_ticket` function definition in `tools` and inspect `message.tool_calls`. For the status question, require one native call with the expected name and validated arguments. For the general question, expect a successful reply with zero calls. Record unsupported requests, malformed replies and text-only imitations as distinct observations.

Record interface, selection, argument match and any error for each attempt. Two questions per interface can establish observed behavior on those inputs. Broader accuracy needs a larger labeled set.
