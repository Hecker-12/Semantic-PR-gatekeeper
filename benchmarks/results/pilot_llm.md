# Gatekeeper Benchmark Report

- Dataset hash (SHA-256): `42203e680d77e8334c268e392827e7130bc838ea6ef14487197153792b977534`
- Model: `gemini-3.5-flash-lite`
- Repeated runs: `1`
- Raw-diff baseline limit: `100000` chars
- Generated (UTC): `2026-12-27T06:32:24.404643+00:00`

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
- Latency ms: det mean=2404.7 p95=4949.5 | llm mean=N/A p50=N/A p95=N/A
- Difficulty breakdown: standard e2e recall=100.0% | hard e2e recall=20.0% (TP=1, FN=4, WrongFile=0, FAILED_pos=0)

#### System: `det_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 1 | 0 | 1 | 0 | 11 | 0/0 | 100.0% | 50.0% | 50.0% | 0.0% |
| `new_cycle` | 2 | 0 | 0 | 0 | 11 | 0/0 | 100.0% | 100.0% | 100.0% | 0.0% |
| `duplicate_helper` | 1 | 0 | 1 | 0 | 11 | 0/0 | 100.0% | 50.0% | 50.0% | 0.0% |
| `test_cheating_or_intent_mismatch` | 1 | 1 | 1 | 1 | 10 | 0/0 | 50.0% | 50.0% | 50.0% | 9.1% |
| **Micro** | **5** | **1** | **3** | **1** | **43** | **0/0** | **83.3%** | **62.5%** | **62.5%** | - |
- Clean PRs: 0/5 false alarms (0.0%), 0 failed
- Truncated calls: 1/13 | Failed calls: 0/13
- Tokens (prompt/output/total): 10480 / 1966 / 12446 (mean/call: 957.4)
- Latency ms: det mean=2404.7 p95=4949.5 | llm mean=2083.6 p50=1543.6 p95=4638.6
- Difficulty breakdown: standard e2e recall=100.0% | hard e2e recall=40.0% (TP=2, FN=3, WrongFile=1, FAILED_pos=0)

#### System: `raw_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 2 | 0 | 0 | 0 | 11 | 0/0 | 100.0% | 100.0% | 100.0% | 0.0% |
| `new_cycle` | 2 | 0 | 0 | 0 | 11 | 0/0 | 100.0% | 100.0% | 100.0% | 0.0% |
| `duplicate_helper` | 0 | 0 | 2 | 0 | 11 | 0/0 | N/A | 0.0% | 0.0% | 0.0% |
| `test_cheating_or_intent_mismatch` | 2 | 0 | 0 | 0 | 11 | 0/0 | 100.0% | 100.0% | 100.0% | 0.0% |
| **Micro** | **6** | **0** | **2** | **0** | **44** | **0/0** | **100.0%** | **75.0%** | **75.0%** | - |
- Clean PRs: 0/5 false alarms (0.0%), 0 failed
- Truncated calls: 0/13 | Failed calls: 0/13
- Tokens (prompt/output/total): 14525 / 2424 / 16949 (mean/call: 1303.8)
- Latency ms: det mean=0.0 p95=0.0 | llm mean=2209.8 p50=1636.5 p95=4611.2
- Difficulty breakdown: standard e2e recall=66.7% | hard e2e recall=80.0% (TP=4, FN=1, WrongFile=0, FAILED_pos=0)
