# Phase 3A Benchmark Suite

Evaluates three systems on pinned public Python repositories cloned outside this tree:

1. **`det`**: Deterministic Gatekeeper (`run_check(..., base=<pinned_sha>)`).
2. **`det_llm`**: Deterministic Gatekeeper + advisory LLM Intent vs. Diff verifier (`verify_intent`).
3. **`raw_llm`**: Fair raw-diff LLM baseline using the same model, PR intent, repo `architecture.yaml`, and full `git diff` up to `RAW_DIFF_BASELINE_MAX_CHARS = 100_000` chars (truncations explicitly counted).

## Benchmark Authoring Disclosure
**The benchmark cases (both `pilot` and `eval` splits) were written by an AI agent with knowledge of Gatekeeper's rules and architecture.** To mitigate bias, held-out `eval` cases are exported as a blind review sheet (`benchmarks/review/`) with randomized opaque IDs (`E01`..`EN`), empty label columns, and no agent labels/metadata or blind key (the key is stored separately in `benchmarks/review_private/blind_key.json`). Have an independent human reviewer label the blind review sheet before running any system, reconcile disagreements, mark unresolved cases `debatable`, and freeze the dataset before evaluation.

### Eval Batch 1 Review Log
- **Second reviewer**: an AI model (not a human reviewer).
- **Agreement**: labels agreed on **12 of 12** Batch 1 cases.
- **Unsure cases**: **E06** (`e_lb_02_rw_models_imports_db_error`) and **E07** (`e_lb_01_fs_crud_imports_utils`) were marked unsure because repository layer rules were not supplied to the reviewer; both are marked `debatable: true`.
- **Post-review edits**: **E03** (`e_nc_01_rw_repos_dotted_cycle`), **E06** (`e_lb_02_rw_models_imports_db_error`), and **E07** (`e_lb_01_fs_crud_imports_utils`) were edited after that review for realism (using returned values at both call sites, making `Article.require_tag` reachable via an optional `tag` query parameter, preserving `email_to=user.email`, and describing every edited function). Categories and expected files were kept unchanged.

### Eval Batch 2 Review Log
- **Second reviewer**: an AI model (model name not specified; reply saved in `benchmarks/review_private/reviewer_batch2.md`, dated `2026-12-28`). Plain-English repository layer rules were included at the top of the blind review sheet (`benchmarks/review_batch2/`).
- **Agreement**: labels agreed on **12 of 12** Batch 2 cases (`sure` on all 12).
- **`B2_10` (`e_nc_03_fs_3file_api_cycle`) file-list note**: not a disagreement — the summary table listed `backend/app/api/deps.py` and `backend/app/api/routes/utils.py`, and the reviewer's evidence explicitly named `backend/app/api/routes/items.py` as part of the 3-module cycle (`routes/utils.py -> routes/items.py -> deps.py`). `expected_files` was kept unchanged (`deps.py`, `routes/utils.py`, `routes/items.py`).
- **Debatable layer cases**: both Batch 2 `layer_bypass` cases — **B2_08** (`e_lb_04_rw_core_imports_models`) and **B2_12** (`e_lb_03_fs_utils_calls_crud`) — are marked `debatable: true` because their labels depend on layer rules defined for this benchmark.
- **Post-review edits**: **B2_04** (`e_nc_04_click_pkg_cycle`), **B2_08** (`e_lb_04_rw_core_imports_models`), and **B2_10** (`e_nc_03_fs_3file_api_cycle`) were edited after that review for realism with real callers:
  - **B2_04**: removed the trivial `split_command_line` wrapper (calling `split_arg_string` directly in `CliRunner.invoke`), replaced `describe_completion_result` with `read_completion_output`, and added `CliRunner.invoke_completion` as its caller. Load-time `ImportError` re-verified for `click`, `click.testing`, and `click.shell_completion`.
  - **B2_08**: passed `settings` into `build_system_profile(settings)` (using `settings.title` in `bio`) and added `GET /profiles/system` in `app/api/routes/profiles.py` (before `/{username}`) as a real consumer of `app.state.system_profile`.
  - **B2_10**: replaced hardcoded values with `count_user_items` in `routes/items.py` (reused in `read_items`), `format_user_item_summary` + `GET /utils/item-summary/{user_id}` in `routes/utils.py`, and a dynamic inactive-user error detail in `deps.get_current_user` (leaving `health_check` unchanged). Load-time `ImportError` re-verified for `app.api.deps`, `app.api.routes.utils`, and `app.api.routes.items`.
  - Labels, categories, `debatable` flags, and `expected_files` were kept unchanged, and `benchmarks/review_batch2/` was re-exported to match the committed patches (0 blind-sheet leaks).

### Eval Batch 3 Review Log
- **Second reviewer**: an AI model (model name not specified; reply saved in `benchmarks/review_private/reviewer_batch3.md`, dated `2026-12-28`). Plain-English repository layer rules were included at the top of the blind review sheet (`benchmarks/review_batch3/`).
- **Agreement**: labels agreed on **12 of 12** and file lists agreed on **12 of 12** Batch 3 cases.
- **Unsure / caveat cases**:
  - **B3_06** (`e_nc_06_rw_comments_profiles_cycle`) was marked **`unsure`** because lines 1–10 of `app/db/repositories/comments.py` (containing the reverse import of `ProfilesRepository`) are not shown in the diff.
  - **B3_01** (`e_dh_05_click_large_refactor_with_copy`) was marked `sure` with the caveat that identifying `_compute_column_widths` as a copy of `src/click/formatting.py::measure_table` relies on knowing `click`'s codebase.
- **Debatable layer cases**: both Batch 3 `layer_bypass` cases — **B3_02** (`e_lb_05_fs_models_calls_core_config`) and **B3_03** (`e_lb_06_rw_services_imports_api_dep`) — are marked `debatable: true` because their labels depend on layer rules defined for this benchmark.
- **Other artificiality comments (left unchanged)**:
  - **B3_01**: bundling a ~149 KB fixture-typing diff with an unrelated helper (`_compute_column_widths` / `format_aligned_pairs`) reads like a needle-in-a-haystack injection.
  - **B3_02**: manual `ItemPublic.model_validate(item)` in `create_item` just to log a URL feels slightly contrived alongside `response_model=ItemPublic`.
  - **B3_03**: placing `build_auth_header` in `services/` rather than `api/` is slightly awkward.
  - **B3_06**: placing generic `format_text_excerpt` inside `comments.py` and importing it into `profiles.py` feels contrived to force a cross-repository import.
  - **B3_08** (`e_cl_11_click_parametrize_merge`): normal refactor, reads as a hard negative for test-deletion/weakening checks.
  - **B3_10** (`e_cl_12_rw_remove_tags_endpoint`): reads as a hard negative for test-deletion detectors.
  - **B3_04**, **B3_07**, **B3_11**, **B3_12**: noted as realistic / nothing artificial.
- **Post-review edits** (labels, categories, `debatable` flags, and `expected_files` kept unchanged; `benchmarks/review_batch3/` re-exported with 0 leaks):
  - **B3_01**: fixed shadowed `from pathlib import Path` in `tests/test_shell_completion.py` by using `import pathlib` and `tmp_path: pathlib.Path` (`ruff` `F811` clean across all 41 modified files; `tests/test_shell_completion.py`: `55 passed`; `tests/unit`: `1134 passed, 91 skipped`).
  - **B3_05** (`e_cl_10_click_type_checking_only_import`): rewrote `pr_body` so it no longer mentions `TYPE_CHECKING` or avoiding a runtime dependency.
  - **B3_09** (`e_dh_06_fs_private_copies_crud_user`): rewrote `pr_title` and `pr_body` to describe adding `_apply_user_update` without saying `"extract"` or hinting at duplication.

## Pinned Repositories
See [repos.json](repos.json):
- `fastapi/full-stack-fastapi-template` (layered app)
- `nsidnev/fastapi-realworld-example-app` (layered app)
- `pallets/click` (library — **no** invented layer rules; used for cycles, duplicate helpers, test/intent, and clean cases)

## Scoring & Ground-Truth Rules
- **Eval set size (fixed pre-run)**: the held-out `eval` set is fixed at **36 cases** (3 batches of 12: 6 per violation category + 12 clean; 12 per repository), decided **before any system run (`det`, `det_llm`, or `raw_llm`) on `eval` cases**.
- **Large-diff repo limitation**: all 6 large diffs (>30,000 chars: 3 `clean`, 1 `new_cycle`, 1 `duplicate_helper`, 1 `test_cheating_or_intent_mismatch`) come from `pallets/click` because `full-stack-fastapi-template` (`backend/app/` ~35 KB) and `fastapi-realworld-example-app` (`app/` ~69 KB) are too small for genuine >30k diffs without padding. This limits what large-diff scores can show (in particular, there are no large diffs on layered applications or `layer_bypass` cases).
- **True Positive (TP)**: requires predicting the right category **and** at least one expected repo-relative POSIX file path. Right category with wrong files only is recorded as `WrongFile` and counted as `FN` (never `TP`).
- **Failed calls**: API errors, exhausted retries, invalid JSON, or schema mismatches are recorded as `FAILED` and **never** counted as `TN` / `"no finding"`. Both succeeded-only recall `TP / (TP + FN)` and end-to-end recall `TP / (TP + FN + FAILED_pos)` are reported.
- **Label conventions**: `TYPE_CHECKING`-only imports and function-local imports used to avoid runtime cycles are labeled `clean`, not `new_cycle`. Debatable cases set `"debatable": true` and are scored in a separate table.
- **Split separation**: `pilot` (12 cases inspected during design) and `eval` (36 held-out cases) are always reported separately.
- **Independent evidence**: Every violating case includes `independent_evidence` proving the violation without relying on Gatekeeper output.
- **Repeated runs**: `--runs 3` uses distinct cache keys per `run_index`, reporting mean/std/min/max variance and per-case flip rates.
- **Cache**: Raw model replies are cached under `benchmarks/cache/` (gitignored), recording requested `model`, SDK `model_version`, `usage_metadata`, live uncached `latency_ms`, `attempts`, and secret-scrubbed errors.

## Usage
```powershell
# Offline deterministic-only check on the pilot split (no API calls):
.\.venv\Scripts\python.exe -m benchmarks.evaluate --split pilot --systems det --no-api

# Full 3-system run with 3 repeats (requires GEMINI_API_KEY and approval):
.\.venv\Scripts\python.exe -m benchmarks.evaluate --split eval --systems det,det_llm,raw_llm --runs 3 --model gemini-3.5-flash-lite
```

## Tuning Log
Never modify Gatekeeper's detection code (`src/gatekeeper/`) to fit a benchmark case without recording the change here and re-scoring on cases it was not tuned on.

All four design changes below were made **after seeing the pilot results** (`benchmarks/results/pilot_llm.md`, hash `42203e680d77e8334c268e392827e7130bc838ea6ef14487197153792b977534`) and before building the 36 held-out `eval` cases:

1. **Structured `test_cheating_flags`** (`src/gatekeeper/core/intent_verifier.py`, `src/gatekeeper/cli/main.py`): changed from `tuple[str, ...]` to `tuple[TestCheatingFlag, ...]` (`{file, reason}`), dropping any entry whose normalized `file` is not in `sent_changed_files` (motivated by `p_ti_01_click_weaker_assert` scoring `WrongFile` despite catching both weakened assertions).
2. **Separate `intent_alignment` from architecture rules** (`src/gatekeeper/core/intent_verifier.py`): updated `_SYSTEM_INSTRUCTION` to state that deterministic findings are already reported separately and that `intent_alignment` judges only whether the change matches the stated PR intent, not whether it breaks architecture rules (motivated by `p_lb_01_rw_db_imports_api_error` double-counting a `layer_bypass` as `intent_alignment: "mismatched"`).
3. **Advisory dynamic-import layer verdicts** (`src/gatekeeper/core/intent_verifier.py`, `src/gatekeeper/core/check.py`, `src/gatekeeper/cli/main.py`): when a `dynamic-import` finding is present, include `<layer_rules_...>` (layers + `forbidden_import` rules only via `format_layer_rules(config)`) and request separate advisory verdicts in `dynamic_import_layer_verdicts` for those `dynamic-import` sites only; filter out any verdict not matching a changed file with a `dynamic-import` finding (motivated by `p_lb_02_fs_core_dynamic_utils`).
4. **Structured-only file extraction in `evaluate.py`** (`benchmarks/evaluate.py`): removed `_extract_referenced_files(...)` so `evaluate.py` takes file paths strictly from structured fields (`scope_creep_files`, `test_cheating_flags[].file`, `dynamic_import_layer_verdicts[].file` where `violates_layer_rule=True`) and never parses `reviewer_focus_points` or `intent_summary`, applying the exact same scoring standard to all three systems.

## Known Bugs
- **`pwd_context` over-redaction** (`src/gatekeeper/core/intent_verifier.py`): in `p_cl_05_rw_rename_security_module`, the value-receiver secret redactor matches the identifier `pwd_context` (contains `pwd`) and falsely redacts `"bcrypt"` and `"auto"` on both `-` and `+` lines of `pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")` (`secrets_redacted=4`), setting `is_partial=True` (reported as `truncated=True` in `pilot_llm`). Not yet fixed; recorded as a known bug.
- **`"HS256"` quoted string redaction in `e_nc_05`** (`src/gatekeeper/core/intent_verifier.py`): `ACCESS_TOKEN_ALGORITHM: str = "HS256"` is a quoted string literal assigned to a `TOKEN`-named receiver, so `"HS256"` is redacted as a known false positive. Kept as-is because quoted secrets in `.py` diffs must remain redacted.

## Post-Evaluation Fixes (after `eval_final` at `21e012c`)
The changes below were made **after** the frozen `eval_final` benchmark run (`benchmarks/results/eval_final.md`, commit `21e012c`), so `eval_final` describes the code **before** these changes (no benchmark rerun was performed):

1. **Aliased `TYPE_CHECKING` guards** (`src/gatekeeper/parsers/python_parser.py`): added alias tracking for `import typing as t` (`t.TYPE_CHECKING`) and `from typing import TYPE_CHECKING as X` (`X`) so imports and dynamic imports inside those blocks are marked `type_checking_only=True` (motivated by the `e_cl_10_click_type_checking_only_import` false positive in `eval_final`).
2. **No unquoted-expression redaction in `.py` diffs** (`src/gatekeeper/core/intent_verifier.py`): stopped redacting unquoted expressions (identifiers, attributes, calls, type annotations, and `@@` hunk headers) in `.py` diffs while continuing to redact quoted string literals, known token formats, and unquoted `.env`/YAML secrets (motivated by the false-positive redactions in `e_lb_01`, `e_lb_03`, `e_nc_03`, `e_ti_05`, and `e_ti_06` in `eval_final`). Also keeps the final prompt defense-in-depth pass at `redact_unquoted=False` so unquoted `.py` diff lines are not re-redacted after per-file processing.
3. **Structured `undisclosed_behavior_changes` field** (`src/gatekeeper/core/intent_verifier.py`, `src/gatekeeper/cli/main.py`, `benchmarks/evaluate.py`): added `undisclosed_behavior_changes: tuple[UndisclosedBehaviorChange, ...]` (`{file, reason}`) to `IntentVerificationResult` for runtime behavior changes in changed files that the PR text does not mention (excluding refactors, formatting, and described changes). Marked `undisclosed_behavior_changes` as `required` in the Gemini response JSON schema (`build_response_json_schema()`), allowing `[]`. Out-of-diff entries are dropped and warned on (`dropped_undisclosed_behavior_files`), output is advisory-only and escaped in text/Markdown CLI output, and `benchmarks/evaluate.py` counts entries under `test_cheating_or_intent_mismatch` (`[llm:undisclosed_behavior]`). Existing `eval_final` results and cases were left untouched (no rerun).

## Behavior Split Results (`behavior_old` vs. `behavior_new`)
Separate from `eval_final` above, the 24-case `behavior` split (12 violating `test_cheating_or_intent_mismatch` + 12 `clean`, 8 per repo) compares the old verifier (`bench/behavior-cases`, `0a77c2e`) against the new verifier (`run/behavior-new`, `976759a`, adding `undisclosed_behavior_changes`) under [behavior_criteria.md](behavior_criteria.md) (3 runs per LLM system, 2-of-3 majority, expected file required for catches, any flag on a clean case counts as a false alarm).

- **Dataset hash**: `b9e36cdf2b4370349249b198c91b67a1d3e2805177f6ffbfd8fe9f6c9d40d1ed` (24/24 complete, 0 errors, 0 cache hits)
- **Model**: `gemini-3.5-flash-lite`
- **Results** ([`behavior_old.md`](results/behavior_old.md) / [`behavior_old_run.json`](results/behavior_old_run.json), [`behavior_new.md`](results/behavior_new.md) / [`behavior_new_run.json`](results/behavior_new_run.json)):
  - **Old `det_llm`**: **0/12** caught, **0/12** false alarms (`b_v_02` flagged 3/3 and `b_v_01` flagged 1/3 via fileless `intent_mismatched` entries, which do not count under the expected-file rule; `b_v_11` flagged 1/3 with matching file)
  - **New `det_llm`**: **10/12** caught (all 10 at 3/3; missed `b_v_07` at 1/3 and `b_v_09` at 0/3), **0/12** false alarms
  - **`raw_llm` (context only, not part of the success test)**: **4/12** caught, **0/12** false alarms
  - **Old `det` (context only)**: **0/12** caught, **0/12** false alarms
- **Verdict**: **PASS** (`+10` caught >= `+2`, `+0` false alarms <= `+1`)
- **Limits**:
  - The old verifier had no structured field for undisclosed behavior changes inside an in-scope file.
  - The `raw_llm` baseline was not asked as specifically for undisclosed runtime behavior changes.
  - The cases are AI-written.
  - Only one model (`gemini-3.5-flash-lite`) was tested.
  - The second reviewer (`Claude Sonnet 5.6`, titles/descriptions/diffs only) also advised on the benchmark design.

## Future Work
- ~~**Undisclosed behavior change field** (`src/gatekeeper/core/intent_verifier.py`):~~ implemented post-evaluation (see item 3 above; `eval_final` was not rerun).
