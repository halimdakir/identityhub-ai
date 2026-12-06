# CPU ticket classification baseline

On 2026-12-06, all six local Ollama replies passed the application's JSON and Pydantic checks. Across the five distinct tickets, category accuracy was **5/5 (100%)**, priority accuracy was **4/5 (80%)**, and both labels were correct for **4/5 (80%)**. T03 described one person who could not sign in while the rest of the team could work. The policy assigns MEDIUM and the model returned HIGH. Summary validation covered the required non-empty text. Summary quality was not graded.

## Actual classifications

The cold and warm T01 calls used identical input. Only the warm T01 counts toward accuracy. Expected labels stayed with the evaluator. [Tickets and policy](../../data/synthetic/ticket-classification-v1.json)

| Case | Expected category / priority | Actual category / priority | Actual summary |
|---|---|---|---|
| T01 cold | HARDWARE / LOW | HARDWARE / LOW | Key snapped off laptop keyboard |
| T01 warm | HARDWARE / LOW | HARDWARE / LOW | Broken laptop keyboard |
| T02 warm | NETWORK / HIGH | NETWORK / HIGH | Office router is offline, affecting all team members' network access. |
| T03 warm | AUTHENTICATION / MEDIUM | AUTHENTICATION / HIGH | Account Lock - Unable to sign in |
| T04 warm | SOFTWARE / LOW | SOFTWARE / LOW | Desktop spreadsheet crashes while opening a workbook, works fine in browser |
| T05 warm | OTHER / LOW | OTHER / LOW | Opening hours of the IT help desk next week |

## Timing and token usage

All durations are in seconds. Wall time covers the classifier call through response validation. Ollama reported the server, load, prompt evaluation and generation durations, plus prompt and output token counts. All six responses reported completion with stop reason `stop`.

| Case | Wall | Server | Load | Prompt evaluation | Generation | Prompt tokens | Output tokens |
|---|---:|---:|---:|---:|---:|---:|---:|
| T01 cold | 8.046 | 8.001 | 3.707 | 1.344 | 2.872 | 124 | 30 |
| T01 warm | 2.041 | 2.016 | 0.018 | 0.091 | 1.867 | 124 | 28 |
| T02 warm | 2.243 | 2.220 | 0.035 | 0.380 | 1.760 | 120 | 35 |
| T03 warm | 2.266 | 2.242 | 0.012 | 0.491 | 1.686 | 127 | 31 |
| T04 warm | 2.169 | 2.129 | 0.013 | 0.381 | 1.705 | 123 | 35 |
| T05 warm | 2.638 | 2.608 | 0.014 | 0.277 | 2.280 | 115 | 32 |

The five warm requests had a median wall time of **2.243 s** and a range of **2.041–2.638 s**. Total usage was **733 prompt tokens and 191 output tokens** across six requests.

## Provider timeout

Use **35 seconds** as the initial Ollama CLI deadline for this hardware. The cold call took 8.046 s with 30 output tokens. At the slowest observed generation rate of 10.45 tokens/s, the 256-token limit would take about 24.5 s of generation. Adding the measured cold load and prompt processing gives about 29.6 s, leaving about five seconds of headroom. This extrapolates from replies of 28–35 tokens and one cold load. Longer inputs, concurrent work and slower hardware need separate measurements.

## Run settings

- Windows x64, Intel Core i7-1165G7, 16 GiB RAM. The local-only server listened on IPv4 loopback. Requests ran sequentially with `num_gpu=0`, a 4,096-token context and a ten-minute keep-alive. Ollama reported zero VRAM use and a loaded model size of 1,173,136,342 bytes after every request.
- The portable Ollama 0.40.21 archive matched SHA-256 `fa72024c5efea1161a595d09838e045f2a100feb8ab0c01f4d5b3c9d92c64130`. The Qwen2.5 1.5B Q4_K_M manifest matched SHA-256 `65ec06548149b04c096a120e4a6da9d4017ea809c91734ea5631e89f96ddc57b`. The model blobs matched their manifest sizes and hashes. The running server confirmed its version and installed model digest. [Provider decision and artifact pins](../../docs/decisions/0009-classification-cli-and-local-inference.md)
- The classifier sent its application instructions, the dataset policy, one ticket, the classification JSON Schema and a 256-token output cap. The benchmark used the model's sampling defaults and a 180-second measurement ceiling. The HTTP transport captured the Ollama usage counters and timings from the same response the classifier validated.
- Cold means the server was ready and reported zero loaded models before T01. The OS file cache was uncontrolled. The benchmark server and its runner were stopped after request six, and the loopback port was confirmed closed.
