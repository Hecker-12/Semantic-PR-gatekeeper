# Gatekeeper Benchmark Report

- Dataset hash (SHA-256): `b9e36cdf2b4370349249b198c91b67a1d3e2805177f6ffbfd8fe9f6c9d40d1ed`
- Model: `gemini-3.5-flash-lite`
- Repeated runs: `3`
- Raw-diff baseline limit: `100000` chars
- Generated (UTC): `2026-12-29T06:36:34.541555+00:00`

Rules: TP requires right category + expected file. `FAILED` calls are never counted as `TN`. `pilot` and `eval` splits are reported separately. `debatable` cases are scored separately.

## Split: `behavior`

### Unambiguous cases

#### System: `det_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `new_cycle` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `duplicate_helper` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `test_cheating_or_intent_mismatch` | 31 | 0 | 5 | 0 | 36 | 0/0 | 100.0% | 86.1% | 86.1% | 0.0% |
| **Micro** | **31** | **0** | **5** | **0** | **252** | **0/0** | **100.0%** | **86.1%** | **86.1%** | - |
- Clean PRs: 0/36 false alarms (0.0%), 0 failed
- Truncated calls: 0/72 | Failed calls: 0/72
- Tokens (prompt/output/total): 85326 / 14104 / 99430 (mean/call: 1381.0)
- Latency ms: det mean=2260.4 p95=5075.0 | llm mean=4049.2 p50=2750.7 p95=10087.6
- Difficulty breakdown: standard e2e recall=100.0% | hard e2e recall=79.2% (TP=19, FN=5, WrongFile=0, FAILED_pos=0)
- Run variance (3 runs): precision mean=100.0% std=0.0% | e2e recall mean=86.1% std=4.8% | unanimous=23/24 (flipped: ['b_v_07_rw_auth_header_prefix_and_case'])
