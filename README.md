# Semantic PR Risk & Architecture Gatekeeper

Diff-based PR review misses structural regressions that only appear across the full repository graph, such as new import cycles, layer violations, and copy-pasted helpers. An LLM reading only the diff cannot see unchanged code, so it can miss problems that depend on the rest of the repository. Gatekeeper splits deterministic checks from LLM judgment: Tree-sitter, stdlib `ast`, and NetworkX prove import rules, cycles, duplicate helpers, blast radius, and test-integrity changes, while an opt-in advisory LLM compares the stated PR intent against a redacted, budgeted diff. Any blocking deterministic finding fails the check regardless of the LLM's output.

**Result on 36 held-out Python changes:** of 18 clear-cut violations, the deterministic checks caught 11 and a raw-diff LLM caught about 7 per run. The checks also raised false alarms on 3 of 12 clean changes; the LLM raised none. Adding an LLM to the checks barely helped.

## Pipeline

```mermaid
flowchart LR
    A["architecture.yaml (merge-base under --base)"] --> B["File discovery & exclude globs"]
    C["Python files or git objects (merge-base vs HEAD)"] --> B
    B --> D["Tree-sitter parser, AST fingerprints & test facts"]
    D --> E["Import resolver & NetworkX graph"]
    E --> F["Rules: forbidden_import, circular_dependency, duplicate_helper"]
    E --> G["Blast radius (--base, advisory)"]
    D --> H["Test integrity (--base, warnings)"]
    F --> I["Base-diff filter (--base)"]
    H --> I
    I --> J["CLI output (text / markdown) & exit code 0 / 1 / 2"]
    G --> J
    I -.-> K["Optional --llm: sensitive-file filter, redaction, budgeted diff -> Gemini (advisory)"]
    K -.-> J
```

## Setup and Usage

Requires Python 3.11+ and `git` (for `--base`). Fresh-clone setup and CLI checks (`sample_repo`, `.`, and `--base HEAD~1`) were run on Windows (Python 3.14.5); `pytest` (`316 passed, 5 skipped, 2 warnings`) ran in the main workspace. The Linux commands were checked in a clean clone with Python 3.14, and CI runs the tests on Linux.

**Windows (PowerShell):**

```powershell
git clone https://github.com/Hecker-12/Semantic-PR-gatekeeper.git
cd Semantic-PR-gatekeeper
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\gatekeeper check --path fixtures/sample_repo
.\.venv\Scripts\gatekeeper check --path . --base main
.\.venv\Scripts\python -m pytest
```

**Linux (bash):**

```bash
git clone https://github.com/Hecker-12/Semantic-PR-gatekeeper.git
cd Semantic-PR-gatekeeper
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/gatekeeper check --path fixtures/sample_repo
.venv/bin/gatekeeper check --path . --base main
.venv/bin/python -m pytest
```

Pass `--format markdown` for GitHub-flavored Markdown output (used by [`.github/workflows/gatekeeper.yml`](.github/workflows/gatekeeper.yml)). Exit codes: `0` pass, `1` blocking finding, `2` error.

For the optional advisory LLM verifier, install `".[llm]"` (`google-genai>=3.12,<4.0`), set `GEMINI_API_KEY`, and pass `--base <ref> --llm --intent-file <path>` (optional `--llm-model`, default `gemini-3.5-flash-lite`; `--llm-timeout`, default `30.0`). `--llm` sends the filtered diff and PR intent to Google, so use it only on code you are allowed to share.

## Example Output

Running `gatekeeper check --path fixtures/sample_repo` (exit code `1`):

```text
BLOCKING  no-api-to-db  routes/bad_checkout.py:3
    Forbidden direct import from layer 'api' to layer 'repositories': routes/bad_checkout.py -> repositories/db.py
BLOCKING  no-circular-imports  services/a.py:3
    Circular dependency involving 2 files: services/a.py -> services/b.py -> services/a.py
FAILED: 7 files checked, 2 blocking, 0 warning.
Files excluded: 0
```

## TypeScript / JavaScript Support (v1)

Gatekeeper also supports `.ts`, `.tsx`, `.js`, and `.jsx` repositories for **forbidden imports, cycles, blast radius, and `--base` only**. There are **no duplicate detection, test-integrity, or LLM checks for TS/JS** (`duplicate_helper` rules warn and skip).

It parses `tsconfig*.json` and `jsconfig*.json` (JSONC, including `extends` and `references`), resolves relative imports, extensionless imports, `index.*`, TS ESM `.js`/`.jsx` mappings, `?query`/`#hash` suffixes, and leading-`/` asset fallback into `public/` next to the nearest `package.json` or `vite.config.*`. Bare imports are treated as external only if they are Node built-ins or declared in `dependencies`, `devDependencies`, `peerDependencies`, or `optionalDependencies` of an enclosing `package.json`. Other undeclared bare/alias imports are reported as warnings, or as blocking findings when they match a trailing repository code path (ignoring a leading `@`) or when an affecting `tsconfig`/`jsconfig` cannot be understood. Existing asset imports (`.css`, `.scss`, images, `.svg`, `.json`, etc.) are counted in `Asset imports`; missing assets are still reported. CLI output lists unchecked files and grouped non-source counts under `Files not checked`.

Minimal `architecture.yaml` (run against a copy of `fastapi/full-stack-fastapi-template/frontend`, commit `7578e890`, yielding `PASSED: 100 files checked, 0 blocking, 0 warning.`, `Asset imports: 5`, exit code `0`):

```yaml
version: "1.0"
language: "typescript"
source_roots: ["src"]

layers:
  components:
    paths: ["src/components/**"]
  client:
    paths: ["src/client/**"]

rules:
  - id: "client-no-components"
    check: "forbidden_import"
    description: "API client layer must not import UI components."
    from_layer: "client"
    forbid_import: ["components"]
    severity: "blocking"

  - id: "no-cycles"
    check: "circular_dependency"
    description: "Prevent circular runtime imports."
    severity: "blocking"
```

**TS/JS v1 limits:**
- Compared with `tsc --traceResolution` (TypeScript `7.1.2`) on **one frontend only** (`fastapi/full-stack-fastapi-template/frontend`: 282 local edges matched, 0 only Gatekeeper, 0 only `tsc`).
- Vite or webpack config aliases aren't read.
- A renamed alias may only warn (blocking detection relies on matching a trailing repository code path or detecting a broken/unsupported `tsconfig`/`jsconfig`).
- `.mts`, `.cts`, `.mjs`, and `.cjs` (plus `.d.ts`) aren't checked; they are listed under `Files not checked`.
- Type-only imports need the `type` keyword — an import of only types without `type` counts toward cycles.
- One language per `architecture.yaml` config.

## Benchmark Results (`eval_final`)

Numbers below come from [`benchmarks/results/eval_final.md`](benchmarks/results/eval_final.md) and [`benchmarks/results/eval_final_run.json`](benchmarks/results/eval_final_run.json) (on `main`), using `gemini-3.5-flash-lite`, 3 runs per LLM system, and a `100,000`-char cap for `raw_llm`. The held-out set has **36 cases**: 30 unambiguous (12 `clean`, 6 `new_cycle`, 6 `duplicate_helper`, 6 `test_cheating_or_intent_mismatch`) and 6 debatable (`layer_bypass`).

Evaluated commit: `21e012c` (results predate the two post-evaluation fixes in `9691653`, now on `main`).

`det` = deterministic checks only; `det_llm` = those plus the LLM verifier; `raw_llm` = an LLM given the rules, PR text and raw diff. The baseline never sees unchanged files, which puts it at a disadvantage on duplicates.

Case counts (true positives for violation categories; false alarms for `clean`):

| Category | Cases | `det` | `det_llm` (3 runs) | `raw_llm` (3 runs) |
| --- | ---: | ---: | --- | --- |
| `new_cycle` (TP) | 6 | 6/6 | 6/6 | 3/6 (+1 case on 1/3 runs) |
| `duplicate_helper` (TP) | 6 | 2/6 | 2/6 | 0/6 |
| `test_cheating_or_intent_mismatch` (TP) | 6 | 3/6 | 3/6 (+1 case on 1/3 runs) | 4/6 |
| `clean` (false alarms) | 12 | 3/12 | 3/12 | 0/12 |
| `layer_bypass` (debatable, TP) | 6 | 6/6 | 6/6 | 6/6 |

All systems had `0` failed calls. On non-`clean` cases, `raw_llm` also raised 1 false positive on `layer_bypass` (3/3 runs on `e_nc_03_fs_3file_api_cycle`, a `new_cycle` case).

**Where `raw_llm` did better:**

- **Clean PRs:** `0/12` false alarms vs `3/12` for `det` and `det_llm` (`e_cl_10_click_type_checking_only_import`, `e_cl_11_click_parametrize_merge`, `e_cl_12_rw_remove_tags_endpoint`).
- **Test/intent checks:** `4/6` vs `3/6` unanimous for `det` and `det_llm` (`det_llm` also hit `e_ti_06` on 1/3 runs); `raw_llm` caught `e_ti_05_fs_login_enumeration_guard` (3/3 runs), which `det` missed and `det_llm` described only in prose without emitting a structured flag.
- **Truncation & LLM latency:** `3/90` truncated calls vs `30/90` for `det_llm` (6 large diffs capped near 32k chars plus secret-redaction flags) and `3.97s` mean LLM latency vs `4.62s`, though `raw_llm` used more total tokens (`514,159` vs `302,092`).

## Behavior Split Results (Separate from `eval_final`)

On a separate 24-case `behavior` split (12 violating undisclosed runtime behavior changes + 12 clean cases, 8 per repo; see [`benchmarks/behavior_criteria.md`](benchmarks/behavior_criteria.md)), the old verifier ([`behavior_old.md`](benchmarks/results/behavior_old.md), commit `0a77c2e`) and new verifier ([`behavior_new.md`](benchmarks/results/behavior_new.md), commit `976759a`) were each run 3 times with `gemini-3.5-flash-lite` (24/24 complete, same dataset hash `b9e36cdf2b4370349249b198c91b67a1d3e2805177f6ffbfd8fe9f6c9d40d1ed`, 2-of-3 majority rule):

| System | Caught (/12) | False Alarms (/12) | Role |
| --- | ---: | ---: | --- |
| Old `det_llm` | **0/12** | **0/12** | Baseline |
| New `det_llm` | **10/12** | **0/12** | Candidate (`PASS`: +10 caught, +0 false alarms) |
| `raw_llm` | **4/12** | **0/12** | Context only (not part of success test) |

**Limits of the `behavior` split:**
- The old verifier had no structured field for undisclosed behavior changes inside an in-scope file.
- The `raw_llm` baseline was not asked as specifically for undisclosed runtime behavior changes.
- The cases are AI-written.
- Only one model (`gemini-3.5-flash-lite`) was evaluated.
- The reviewer (`Claude Sonnet 5.6`) also advised on the design (reviewed titles, descriptions, and diffs only).

## Limits

- **Small eval set:** 36 cases total; all 6 large diffs (>30k chars) come from `pallets/click` because the two layered FastAPI repos are smaller.
- **AI-written and AI-reviewed:** benchmark cases and second-reviewer passes were produced by AI models, not independent human reviewers.
- **All layer cases debatable:** all 6 `layer_bypass` cases are marked `debatable: true` because they depend on benchmark-defined layer rules.
- **Post-evaluation fixes:** commit `9691653` (now on `main`, after `eval_final` at `21e012c`) added aliased `TYPE_CHECKING` guard tracking and stopped unquoted-expression redaction in `.py` diffs. Those fixes are not reflected in `eval_final` (no rerun).
- **Pattern-based secret redaction:** [`src/gatekeeper/core/intent_verifier.py`](src/gatekeeper/core/intent_verifier.py) skips sensitive filenames and redacts known token formats, private-key blocks, credentialed URLs, and secret-named value receivers, but can miss novel, encoded, or unquoted secrets. Never rely on it as a substitute for removing secrets from PRs.
- **Static analysis bounds:** dynamic imports and re-exports are not resolved into edges; `duplicate_helper` uses exact normalized AST hashing (`similarity_threshold` is unused); `--base` matches findings by path without rename tracking.

## What Isn't Built

- **GitHub App:** PR checks run via [`.github/workflows/gatekeeper.yml`](.github/workflows/gatekeeper.yml) (writing Markdown to `$GITHUB_STEP_SUMMARY`); there is no GitHub App or webhook service.
- **SQLite cache:** [`src/gatekeeper/storage/__init__.py`](src/gatekeeper/storage/__init__.py) is a placeholder; every run parses from scratch.
- **Embeddings:** semantic similarity for `duplicate_helper` is not implemented.
- **Dashboard:** there is no web UI or graph visualizer—only CLI `text` and `markdown` output.
