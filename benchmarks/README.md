# Phase 3A Benchmark Suite

Evaluates three systems on pinned public Python repositories cloned outside this tree:

1. **`det`**: Deterministic Gatekeeper (`run_check(..., base=<pinned_sha>)`).
2. **`det_llm`**: Deterministic Gatekeeper + advisory LLM Intent vs. Diff verifier (`verify_intent`).
3. **`raw_llm`**: Fair raw-diff LLM baseline using the same model, PR intent, repo `architecture.yaml`, and full `git diff` up to `RAW_DIFF_BASELINE_MAX_CHARS = 100_000` chars (truncations explicitly counted).

## Pinned Repositories
See [repos.json](repos.json):
- `fastapi/full-stack-fastapi-template` (layered app)
- `nsidnev/fastapi-realworld-example-app` (layered app)
- `pallets/click` (library — **no** invented layer rules; used for cycles, duplicate helpers, test/intent, and clean cases)

## Scoring & Ground-Truth Rules
- **True Positive (TP)**: requires predicting the right category **and** at least one expected repo-relative POSIX file path. Right category with wrong files only is recorded as `WrongFile` and counted as `FN` (never `TP`).
- **Failed calls**: API errors, exhausted retries, invalid JSON, or schema mismatches are recorded as `FAILED` and **never** counted as `TN` / `"no finding"`. Both succeeded-only recall `TP / (TP + FN)` and end-to-end recall `TP / (TP + FN + FAILED_pos)` are reported.
- **Label conventions**: `TYPE_CHECKING`-only imports and function-local imports used to avoid runtime cycles are labeled `clean`, not `new_cycle`. Debatable cases set `"debatable": true` and are scored in a separate table.
- **Split separation**: `pilot` (12 cases inspected during design) and `eval` (48 held-out cases) are always reported separately.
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

- _No Gatekeeper detection changes made for benchmarking._
