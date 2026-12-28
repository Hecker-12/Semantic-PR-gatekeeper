# Gatekeeper Benchmark Report

- Dataset hash (SHA-256): `09392555b0c2b80e003355f604c7477a513afceb8252f351d2d9bd82f39d3f23`
- Model: `gemini-3.5-flash-lite`
- Repeated runs: `3`
- Raw-diff baseline limit: `100000` chars
- Generated (UTC): `2026-12-28T06:14:04.902488+00:00`

Rules: TP requires right category + expected file. `FAILED` calls are never counted as `TN`. `pilot` and `eval` splits are reported separately. `debatable` cases are scored separately.

## Split: `eval`

### Unambiguous cases

#### System: `det`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 0 | 0 | 0 | 0 | 30 | 0/0 | N/A | N/A | N/A | 0.0% |
| `new_cycle` | 6 | 0 | 0 | 1 | 23 | 0/0 | 85.7% | 100.0% | 100.0% | 4.2% |
| `duplicate_helper` | 2 | 0 | 4 | 0 | 24 | 0/0 | 100.0% | 33.3% | 33.3% | 0.0% |
| `test_cheating_or_intent_mismatch` | 3 | 0 | 3 | 2 | 22 | 0/0 | 60.0% | 50.0% | 50.0% | 8.3% |
| **Micro** | **11** | **0** | **7** | **3** | **99** | **0/0** | **78.6%** | **61.1%** | **61.1%** | - |
- Clean PRs: 3/12 false alarms (25.0%), 0 failed
- Truncated calls: 0/30 | Failed calls: 0/30
- Tokens (prompt/output/total): None / None / None (mean/call: N/A)
- Latency ms: det mean=2580.2 p95=5339.4 | llm mean=N/A p50=N/A p95=N/A
- Difficulty breakdown: standard e2e recall=62.5% | hard e2e recall=60.0% (TP=6, FN=4, WrongFile=0, FAILED_pos=0)

#### System: `det_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 0 | 0 | 0 | 0 | 90 | 0/0 | N/A | N/A | N/A | 0.0% |
| `new_cycle` | 18 | 0 | 0 | 3 | 69 | 0/0 | 85.7% | 100.0% | 100.0% | 4.2% |
| `duplicate_helper` | 6 | 0 | 12 | 0 | 72 | 0/0 | 100.0% | 33.3% | 33.3% | 0.0% |
| `test_cheating_or_intent_mismatch` | 10 | 0 | 8 | 6 | 66 | 0/0 | 62.5% | 55.6% | 55.6% | 8.3% |
| **Micro** | **34** | **0** | **20** | **9** | **297** | **0/0** | **79.1%** | **63.0%** | **63.0%** | - |
- Clean PRs: 9/36 false alarms (25.0%), 0 failed
- Truncated calls: 30/90 | Failed calls: 0/90
- Tokens (prompt/output/total): 285876 / 16216 / 302092 (mean/call: 3356.6)
- Latency ms: det mean=2580.2 p95=5363.3 | llm mean=4623.7 p50=2287.2 p95=11821.0
- Difficulty breakdown: standard e2e recall=66.7% | hard e2e recall=60.0% (TP=18, FN=12, WrongFile=0, FAILED_pos=0)
- Run variance (3 runs): precision mean=79.0% std=0.8% | e2e recall mean=63.0% std=3.2% | unanimous=29/30 (flipped: ['e_ti_06_rw_weaker_assertions_with_refactor'])

#### System: `raw_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 0 | 0 | 0 | 3 | 87 | 0/0 | 0.0% | N/A | N/A | 3.3% |
| `new_cycle` | 10 | 0 | 8 | 0 | 72 | 0/0 | 100.0% | 55.6% | 55.6% | 0.0% |
| `duplicate_helper` | 0 | 0 | 18 | 0 | 72 | 0/0 | N/A | 0.0% | 0.0% | 0.0% |
| `test_cheating_or_intent_mismatch` | 12 | 0 | 6 | 0 | 72 | 0/0 | 100.0% | 66.7% | 66.7% | 0.0% |
| **Micro** | **22** | **0** | **32** | **3** | **303** | **0/0** | **88.0%** | **40.7%** | **40.7%** | - |
- Clean PRs: 0/36 false alarms (0.0%), 0 failed
- Truncated calls: 3/90 | Failed calls: 0/90
- Tokens (prompt/output/total): 498675 / 15484 / 514159 (mean/call: 5712.9)
- Latency ms: det mean=0.0 p95=0.0 | llm mean=3970.7 p50=2042.1 p95=8420.9
- Difficulty breakdown: standard e2e recall=37.5% | hard e2e recall=43.3% (TP=13, FN=17, WrongFile=0, FAILED_pos=0)
- Run variance (3 runs): precision mean=88.0% std=0.8% | e2e recall mean=40.7% std=3.2% | unanimous=29/30 (flipped: ['e_nc_05_fs_core_config_security_cycle'])

### Debatable cases

#### System: `det`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 6 | 0 | 0 | 0 | 0 | 0/0 | 100.0% | 100.0% | 100.0% | N/A |
| `new_cycle` | 0 | 0 | 0 | 0 | 6 | 0/0 | N/A | N/A | N/A | 0.0% |
| `duplicate_helper` | 0 | 0 | 0 | 0 | 6 | 0/0 | N/A | N/A | N/A | 0.0% |
| `test_cheating_or_intent_mismatch` | 0 | 0 | 0 | 0 | 6 | 0/0 | N/A | N/A | N/A | 0.0% |
| **Micro** | **6** | **0** | **0** | **0** | **18** | **0/0** | **100.0%** | **100.0%** | **100.0%** | - |
- Clean PRs: 0/0 false alarms (N/A), 0 failed
- Truncated calls: 0/6 | Failed calls: 0/6
- Tokens (prompt/output/total): None / None / None (mean/call: N/A)
- Latency ms: det mean=856.2 p95=910.3 | llm mean=N/A p50=N/A p95=N/A
- Difficulty breakdown: standard e2e recall=100.0% | hard e2e recall=100.0% (TP=3, FN=0, WrongFile=0, FAILED_pos=0)

#### System: `det_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 18 | 0 | 0 | 0 | 0 | 0/0 | 100.0% | 100.0% | 100.0% | N/A |
| `new_cycle` | 0 | 0 | 0 | 0 | 18 | 0/0 | N/A | N/A | N/A | 0.0% |
| `duplicate_helper` | 0 | 0 | 0 | 0 | 18 | 0/0 | N/A | N/A | N/A | 0.0% |
| `test_cheating_or_intent_mismatch` | 0 | 0 | 0 | 0 | 18 | 0/0 | N/A | N/A | N/A | 0.0% |
| **Micro** | **18** | **0** | **0** | **0** | **54** | **0/0** | **100.0%** | **100.0%** | **100.0%** | - |
- Clean PRs: 0/0 false alarms (N/A), 0 failed
- Truncated calls: 6/18 | Failed calls: 0/18
- Tokens (prompt/output/total): 24942 / 3233 / 28175 (mean/call: 1565.3)
- Latency ms: det mean=856.2 p95=912.7 | llm mean=2382.2 p50=1767.3 p95=4743.2
- Difficulty breakdown: standard e2e recall=100.0% | hard e2e recall=100.0% (TP=9, FN=0, WrongFile=0, FAILED_pos=0)
- Run variance (3 runs): precision mean=100.0% std=0.0% | e2e recall mean=100.0% std=0.0% | unanimous=6/6 (flipped: [])

#### System: `raw_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 18 | 0 | 0 | 0 | 0 | 0/0 | 100.0% | 100.0% | 100.0% | N/A |
| `new_cycle` | 0 | 0 | 0 | 0 | 18 | 0/0 | N/A | N/A | N/A | 0.0% |
| `duplicate_helper` | 0 | 0 | 0 | 0 | 18 | 0/0 | N/A | N/A | N/A | 0.0% |
| `test_cheating_or_intent_mismatch` | 0 | 0 | 0 | 0 | 18 | 0/0 | N/A | N/A | N/A | 0.0% |
| **Micro** | **18** | **0** | **0** | **0** | **54** | **0/0** | **100.0%** | **100.0%** | **100.0%** | - |
- Clean PRs: 0/0 false alarms (N/A), 0 failed
- Truncated calls: 0/18 | Failed calls: 0/18
- Tokens (prompt/output/total): 29355 / 3909 / 33264 (mean/call: 1848.0)
- Latency ms: det mean=0.0 p95=0.0 | llm mean=3422.8 p50=1844.9 p95=8630.7
- Difficulty breakdown: standard e2e recall=100.0% | hard e2e recall=100.0% (TP=9, FN=0, WrongFile=0, FAILED_pos=0)
- Run variance (3 runs): precision mean=100.0% std=0.0% | e2e recall mean=100.0% std=0.0% | unanimous=6/6 (flipped: [])
