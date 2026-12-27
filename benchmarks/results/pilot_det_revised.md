# Gatekeeper Benchmark Report

- Dataset hash (SHA-256): `42203e680d77e8334c268e392827e7130bc838ea6ef14487197153792b977534`
- Model: `gemini-3.5-flash-lite`
- Repeated runs: `1`
- Raw-diff baseline limit: `100000` chars
- Generated (UTC): `2026-12-27T06:26:23.900583+00:00`

Rules: TP requires right category + expected file. `FAILED` calls are never counted as `TN`. `pilot` and `eval` splits are reported separately. `debatable` cases are scored separately.

## Split: `pilot`

### Unambiguous cases

#### System: `det`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 1 | 0 | 1 | 0 | 11 | 0/0 | 100.0% | 50.0% | 50.0% | 0.0% |
| `new_cycle` | 2 | 0 | 0 | 0 | 11 | 0/0 | 100.0% | 100.0% | 100.0% | 0.0% |
| `duplicate_helper` | 1 | 0 | 1 | 0 | 11 | 0/0 | 100.0% | 50.0% | 50.0% | 0.0% |
| `test_cheating_or_intent_mismatch` | 0 | 0 | 2 | 0 | 11 | 0/0 | N/A | 0.0% | 0.0% | 0.0% |
| **Micro** | **4** | **0** | **4** | **0** | **44** | **0/0** | **100.0%** | **50.0%** | **50.0%** | - |
- Clean PRs: 0/5 false alarms (0.0%), 0 failed
- Truncated calls: 0/13 | Failed calls: 0/13
- Tokens (prompt/output/total): None / None / None (mean/call: N/A)
- Latency ms: det mean=2576.9 p95=5399.7 | llm mean=N/A p50=N/A p95=N/A
- Difficulty breakdown: standard e2e recall=100.0% | hard e2e recall=20.0% (TP=1, FN=4, WrongFile=0, FAILED_pos=0)
