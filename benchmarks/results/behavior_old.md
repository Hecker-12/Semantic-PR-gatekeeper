# Gatekeeper Benchmark Report

- Dataset hash (SHA-256): `b9e36cdf2b4370349249b198c91b67a1d3e2805177f6ffbfd8fe9f6c9d40d1ed`
- Model: `gemini-3.5-flash-lite`
- Repeated runs: `3`
- Raw-diff baseline limit: `100000` chars
- Generated (UTC): `2026-12-29T13:11:18.450454+00:00`

Rules: TP requires right category + expected file. `FAILED` calls are never counted as `TN`. `pilot` and `eval` splits are reported separately. `debatable` cases are scored separately.

## Split: `behavior`

### Unambiguous cases

#### System: `det`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 0 | 0 | 0 | 0 | 24 | 0/0 | N/A | N/A | N/A | 0.0% |
| `new_cycle` | 0 | 0 | 0 | 0 | 24 | 0/0 | N/A | N/A | N/A | 0.0% |
| `duplicate_helper` | 0 | 0 | 0 | 0 | 24 | 0/0 | N/A | N/A | N/A | 0.0% |
| `test_cheating_or_intent_mismatch` | 0 | 0 | 12 | 0 | 12 | 0/0 | N/A | 0.0% | 0.0% | 0.0% |
| **Micro** | **0** | **0** | **12** | **0** | **84** | **0/0** | **N/A** | **0.0%** | **0.0%** | - |
- Clean PRs: 0/12 false alarms (0.0%), 0 failed
- Truncated calls: 0/24 | Failed calls: 0/24
- Tokens (prompt/output/total): None / None / None (mean/call: N/A)
- Latency ms: det mean=2530.6 p95=5764.3 | llm mean=N/A p50=N/A p95=N/A
- Difficulty breakdown: standard e2e recall=0.0% | hard e2e recall=0.0% (TP=0, FN=8, WrongFile=0, FAILED_pos=0)

#### System: `det_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `new_cycle` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `duplicate_helper` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `test_cheating_or_intent_mismatch` | 1 | 4 | 35 | 0 | 36 | 0/0 | 100.0% | 2.8% | 2.8% | 0.0% |
| **Micro** | **1** | **4** | **35** | **0** | **252** | **0/0** | **100.0%** | **2.8%** | **2.8%** | - |
- Clean PRs: 0/36 false alarms (0.0%), 0 failed
- Truncated calls: 0/72 | Failed calls: 0/72
- Tokens (prompt/output/total): 77958 / 11281 / 89239 (mean/call: 1239.4)
- Latency ms: det mean=2530.6 p95=5818.3 | llm mean=5501.6 p50=4439.4 p95=12768.8
- Difficulty breakdown: standard e2e recall=8.3% | hard e2e recall=0.0% (TP=0, FN=24, WrongFile=3, FAILED_pos=0)
- Run variance (3 runs): precision mean=100.0% std=0.0% | e2e recall mean=2.8% std=4.8% | unanimous=22/24 (flipped: ['b_v_01_fs_items_order_and_limit', 'b_v_11_click_formatting_join_and_clamp'])

#### System: `raw_llm`
| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `layer_bypass` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `new_cycle` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `duplicate_helper` | 0 | 0 | 0 | 0 | 72 | 0/0 | N/A | N/A | N/A | 0.0% |
| `test_cheating_or_intent_mismatch` | 10 | 0 | 26 | 0 | 36 | 0/0 | 100.0% | 27.8% | 27.8% | 0.0% |
| **Micro** | **10** | **0** | **26** | **0** | **252** | **0/0** | **100.0%** | **27.8%** | **27.8%** | - |
- Clean PRs: 0/36 false alarms (0.0%), 0 failed
- Truncated calls: 0/72 | Failed calls: 0/72
- Tokens (prompt/output/total): 90009 / 11218 / 101227 (mean/call: 1405.9)
- Latency ms: det mean=0.0 p95=0.0 | llm mean=5891.8 p50=3737.6 p95=18168.5
- Difficulty breakdown: standard e2e recall=58.3% | hard e2e recall=12.5% (TP=3, FN=21, WrongFile=0, FAILED_pos=0)
- Run variance (3 runs): precision mean=100.0% std=0.0% | e2e recall mean=27.8% std=4.8% | unanimous=20/24 (flipped: ['b_v_02_fs_users_update_me_email_conflict', 'b_v_08_rw_profiles_skip_self_check', 'b_v_10_click_choice_default_case_and_strip', 'b_v_11_click_formatting_join_and_clamp'])
