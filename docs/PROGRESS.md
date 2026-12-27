# Project Progress

## 1. Environment & Verification Snapshot
- **Last updated**: 2026-12-27
- **Latest `.\.venv\Scripts\python.exe -m pytest` run**: **298 passed, 5 skipped** (`303 items` collected, `46.63s`)
- **Latest `.\.venv\Scripts\gatekeeper.exe check --path .` run**: `PASSED: 34 files checked, 0 blocking, 2 warning.` (`Files excluded: 7`, with `no-duplicate-helpers` enabled in root `architecture.yaml`; the 2 warnings are `_commit_files` and `_init_repo` in `tests/core/rules/test_integrity.py` matching `tests/core/rules/test_duplicate_helper.py`)
  - Skipped on Windows (symlink creation not permitted without elevated/Developer Mode privileges):
    - `tests/core/test_check.py:164` (`test_discovery_skips_directory_symlink_with_warning`)
    - `tests/core/test_check.py:187` (`test_discovery_collects_py_file_symlink_and_rejects_outside_root`)
    - `tests/core/test_check.py:492` (`test_excluded_symlink_py_file_is_not_parsed`)
    - `tests/parsers/test_python_parser.py:656` (`test_parse_file_rejects_symlink_escape`)
    - `tests/parsers/test_python_parser.py:874` (`test_parse_file_preserves_in_repo_symlink_path`)
- **OS**: Windows (`win32`)
- **Python**: `3.14.5` (`pytest 9.2.0`)

## 2. Implementation Status

| Phase / Item | Status | Commit | Notes |
| --- | --- | --- | --- |
| Scaffold, `AGENTS.md`, sample fixtures | Done | `6cb1dcb` | Initial package layout, `pyproject.toml`, `fixtures/sample_repo/` |
| 1A: Tree-sitter Python parser | Done | `c380fdc` | `src/gatekeeper/parsers/` + `ast.parse` check + parser unit/fixture tests |
| 1A: Import-hiding bypass fixes | Done | `6038110` | Lone `\r` normalization, `tokenize.detect_encoding` guard, NFKC identifier normalization, lexical symlink `rel_path` |
| 1B: Import resolver | Done | `d8fb10f` | `src/gatekeeper/core/graph/` + cross-root rules + resolver unit/fixture tests |
| 1C: Config loading (`architecture.yaml`) | Done | `ac20ccd` | `src/gatekeeper/core/config.py`, `tests/core/test_config.py`, `fixtures/sample_repo/architecture.yaml` |
| 1D: Layer and cycle rules | Done | `075eaef` | `src/gatekeeper/core/rules/`, `tests/core/rules/test_engine.py`; `duplicate_helper` rules skipped in Phase 1D |
| 1E: `gatekeeper check` CLI | Done | `3ccd1c9` | `src/gatekeeper/core/check.py`, `src/gatekeeper/cli/main.py`, `tests/core/test_check.py`, `tests/cli/test_main.py` |
| CI (`.github/workflows/ci.yml`) | Verified | `f37f167` | Run #2 (`f37f167`) passed all 4 matrix jobs (`ubuntu-latest` + `windows-latest`, Python `3.11` & `3.14`); symlink tests ran in the Ubuntu jobs (still skipped on Windows) |
| Wrong `source_roots` check & Python version diagnostic | Done | `f2e0d62` | Blocking `possible-missing-source-root` finding + `(checked with Python X.Y)` on `syntax-error` |
| `gatekeeper check --base <ref>` | Verified | `2c62f5f` | CI run #5 (`2c62f5f`) passed; `core/git_repo.py`, `diff_evaluations`, `run_check(..., base=...)`, `--base` CLI option, `tests/core/test_base_diff.py` |
| File-level blast radius (`--base`) | Verified | `7d7f692` | CI run #6 (`7d7f692`) passed; advisory direct & transitive counts via `networkx` (`core/graph/blast_radius.py`), sorted `(-transitive_dependents, path)` |
| Self-hosting PR check (`gatekeeper.yml`, `--format markdown`) | Merged | `1cb8017` | PR #1 (`9d1d63e`, merged in `1cb8017`); root `architecture.yaml` (`src` roots), `--format text\|markdown` (top 10 blast radius), `.github/workflows/gatekeeper.yml` installing from base SHA |
| Folder exclusion (`exclude` globs) | Merged | `ae52fa3` | PR #3 (`f4037cc` + `4e7be11`, merged in `ae52fa3`); optional `exclude` globs, blocking `excluded-import`, overlap exit 2, merge-base-only `exclude` under `--base`, `Files excluded: N`, `exclude: ["fixtures/**"]` in root `architecture.yaml`, repo-root-relative module indexing |
| 2A: Deterministic `duplicate_helper` (AST fingerprinting) | Merged | `027c682` (`766ded0`) | Reimplemented `parsers/fingerprint.py` on stdlib `ast` + `ast.dump`, per-function `RecursionError` skip, enabled `no-duplicate-helpers` in root `architecture.yaml`, 41 tests in `tests/core/rules/test_duplicate_helper.py` |
| 2B: Deterministic test integrity (`check --base`) | Merged | `ad2580c` (`b3372ec`) | `parsers/integrity_facts.py`, `core/rules/integrity.py`, wired into `core/check.py` `_run_base_diff_check`; warning-only rules (`test-deleted`, `test-fewer-assertions`, `test-skip-or-xfail-added`, `test-swallowed-exception`, `test-broad-pytest-raises`, `test-config-changed`, `test-integrity-skipped`); 41 tests in `tests/core/rules/test_integrity.py` |
| 2D: LLM "Intent vs. Diff" verifier (advisory) | Verified (offline fake client; `google-genai 3.12.0` installed locally) | `39c5af0` (+ merge & follow-ups) | `core/intent_verifier.py`, `--literal-pathspecs` diff helpers in `core/git_repo.py`, opt-in `--llm --intent-file` (`--llm-model` default `gemini-3.5-flash-lite`, `--llm-timeout` default `30s`) in `core/check.py` and `cli/main.py`, optional extra `google-genai>=3.12,<4.0`, whole-payload line-level secret redaction (full closed/unclosed private-key block redaction), sensitive-file exclusion, oversized hunk splitting, ~1/3 test / ~2/3 source diff budget with cross-pool spillover, prominent `PARTIAL REVIEW` reporting (including redactions) to model & CLI, strict `IntentVerificationResult` (`extra="forbid"`, `strict=True`) with out-of-diff `scope_creep_files` filtering, 45 tests in `tests/core/test_intent_verifier.py` + 3 CLI tests in `tests/cli/test_main.py` |
| Later Phase 1 (SQLite cache) | Not started | — | Pending |
| Phase 2 (GitHub PR integration) | Not started | — | Pending |
| Phase 3 (React + Cytoscape.js visualizer & benchmark) | Not started | — | Pending |

## 3. Architectural Decisions
- Parser records facts only; resolution lives in `core/graph/`.
- Dynamic imports never create edges.
- `"import a.b.c"` creates an edge to `a.b.c` only (no implicit edges to ancestor `__init__.py` files; documented limitation).
- **Limitation**: Imports made through a symlinked directory's name are not resolved (directory symlinks are skipped during discovery with a warning).
- **Limitation**: Under `--base <ref>`, findings are matched by path without rename tracking, so a renamed file's old violations appear as new.
- **Limitation**: File-level blast radius is approximate (dynamic imports and re-exports are not traced) and undercounts `__init__.py` packages because `"import a.b.c"` creates no edge to intermediate parent packages.
- Unlayered folders containing `pyvenv.cfg` are skipped during discovery with a warning (scanned only when at least one `.py` file beneath them matches a configured layer).
- Relative imports resolve only inside the importer's own source root (never `ambiguous_module`).
- Absolute imports prefer the importer's own root, then configured root order, and report `"ambiguous_module"` when multiple roots contain the module.
- Excluded `.py` files are never read or parsed (in both filesystem and `--base` modes). Under configured `source_roots` and repo-root-relative module names, they are indexed by path only so absolute imports matching them (when no source-root module resolves) emit blocking `excluded-import` findings (no `ImportEdge`, excluded from layer/cycle checks and blast radius). Within the same source root, Python precedence still holds (a package `__init__.py` beats a same-named `.py` module even when excluded).
- **Limitation**: Dynamic imports and `sys.path` manipulations can still reach excluded files at runtime.
- **Limitation**: Excluded files outside configured `source_roots` are omitted from `possible-missing-source-root` trailing-path suggestions (so excluded folders like `fixtures/**` are not suggested as source roots).
- `duplicate_helper` (Phase 2A) compares SHA-256 hashes of normalized stdlib `ast` subtrees (`parsers/fingerprint.py`, via `ast.dump(..., annotate_fields=True, include_attributes=False)`), ignoring formatting, comments, docstrings, function name, and consistently renamed parameters/locals, while normalizing unshadowed direct self-recursive calls to `<FUNC>`. Literals, operators, slices (`lower`/`upper`/`step`), f-string format specs, relative import levels, match patterns (including negative literals), globals, nonlocals, imports, attributes, keyword argument names, called names, decorators, annotations, and `async` vs sync remain significant. Functions raising `RecursionError` during fingerprinting, syntax-error files, dunder names (`__x__`), and functions with `statement_count < 3` or `body_node_count < 12` are skipped; findings are always `warning`. `similarity_threshold` remains valid for the later embedding stage and is unused here. When a whole outer function is reported as a copy, functions nested inside it are not reported again.
- **Limitation (`duplicate_helper`)**: Identically named globals or imports from different modules compare as equal, so such matches can be false positives.
- **Limitation (`duplicate_helper` under `--base`)**: After matching `(path, qualname)`, then `path`, then `qualname`, remaining unmatched base and head copies with the same fingerprint are paired 1-to-1 in sorted order; if one PR moves a copy and adds another, the warning may name the wrong one as new.
- **LLM Intent vs. Diff verifier (Phase 2D)**: Strictly advisory and off by default (`--base <ref> --llm --intent-file <path>`). Uses `google-genai>=3.12,<4.0` (verified locally with `google-genai 3.12.0`: `HttpOptions.timeout` in ms, `GenerateContentConfig.response_json_schema`, no custom `temperature`/`top_p`/`top_k` for Gemini 3). Key read from `GEMINI_API_KEY` and scrubbed from payload and warnings. `git diff` runs with `--literal-pathspecs` so filenames cannot act as globs and pull in sensitive files; sensitive files (`.env*`, keys, certs, credentials) are excluded before diffing and omitted from the sent changed-file list. Within non-sensitive diff hunks, only matching secret lines are redacted (preserving surrounding context) while private-key blocks (closed or unclosed at hunk boundaries) are redacted in full; secret redaction also runs across the entire payload (intent text, changed-file list, blast radius, deterministic findings, diff hunks, and final assembled prompt). Diff budget reserves ~1/3 for test-file hunks and ~2/3 for non-test source hunks, with unused budget spilling over to the other pool; within each pool hunks are ordered by deterministic findings, then transitive blast radius, then path, and oversized boundary hunks are split on line boundaries (`... [hunk truncated]`) so their first parts are sent. Any omission, truncation, redaction, or skipped sensitive/binary content sets `is_partial=True`, notifies the model via `review_coverage`, and displays `PARTIAL REVIEW` prominently in both text and Markdown CLI outputs. Live Gemini API network calls were not executed (tests use an offline fake client).
- **Limitation (`intent_verifier` secret redaction)**: Secret redaction is pattern-based and can miss secrets (for example, novel token formats, encoded/obfuscated values, or unquoted secrets without a matching keyword or known prefix). Never rely on it as a substitute for removing secrets from code/PRs or keeping sensitive files out of git.
- **Real-repo verification (`duplicate_helper`, thresholds 3 stmts / 12 body nodes)**:
  - `Semantic-PR-gatekeeper` (prior run, external config): 36 files, `0.384s`, **0** `duplicate_helper` hits (8 other findings); post-merge `gatekeeper check --path .` (root `architecture.yaml` with `exclude: ["fixtures/**"]` and `no-duplicate-helpers`): 29 files, **0** hits (`Files excluded: 7`).
  - `fastapi/full-stack-fastapi-template` (prior run, external config): 43 files, `0.210s`, **0** `duplicate_helper` hits (0 other findings).
  - Installed `networkx` (external config): 583 files — prior Tree-sitter run (before nested-copy suppression): `8.633s`, **79** hits (65 in tests, 14 non-test); post-rewrite stdlib `ast` run (with nested-copy suppression): `14.623s`, **75** hits (65 in tests, 10 non-test; 12 other findings). The 4 dropped non-test hits are the suppressed inner closures inside `algorithms/simple_paths.py`.
- Test integrity (Phase 2B, `--base`) uses stdlib `ast`, `configparser`, and `tomllib` only (`parsers/integrity_facts.py` + `core/rules/integrity.py`), never executes code, and emits `warning` findings for:
  - `test-deleted` (last definition wins when a `test_*` function or test class name is redefined in the same scope).
  - `test-fewer-assertions` (counts reachable non-trivial `assert`, `pytest.raises`/`pytest.warns`/`pytest.deprecated_call` incl. aliases, camelCase `self.assert*`/`cls.assert*` excluding `assert_*`, and mock assertion methods `assert_called*`, `assert_any_call`, `assert_has_calls`, `assert_not_called`, `assert_awaited*`, `assert_any_await`, `assert_has_awaits`, `assert_not_awaited` on any object; skips assertions after `return`/`raise`/`break`/`continue`/unconditional skip calls or under constant-false `if`/`while` and constant-true `else`, constant `assert`s, pure identical-expression `assert` comparisons without calls, constant `assertTrue`/`assertFalse`, and pure identical-arg `assertEqual`).
  - `test-skip-or-xfail-added` (function/class decorators, body calls, module `pytestmark`, module/class/attribute `__test__ = False`, empty `parametrize` lists/tuples/sets, and local aliases for skip/xfail markers, `pytest.mark`, and skip callables).
  - `test-swallowed-exception` (bare/broad/`AssertionError` handlers, no-op specific handlers, `contextlib.suppress` of `AssertionError`/`Exception`/`BaseException`, and `return` or escaping `break`/`continue` inside `finally`; loops wholly nested in `finally` are allowed).
  - `test-broad-pytest-raises` (existing tests at merge-base where `pytest.raises` is broadened to `Exception`/`BaseException`; newly added tests are not flagged).
  - `test-config-changed` (changed collection-affecting hooks/vars in `conftest.py` or collection-affecting keys in `pytest.ini`, `tox.ini`, `setup.cfg`, and `[tool.pytest]`/`[tool.pytest.ini_options]` of `pyproject.toml`, or unparseable changed config in HEAD).
  - `test-integrity-skipped` (unparseable HEAD test files are skipped without reporting their tests as deleted).
  Tests are matched by `(path, qualname)` → `(path, body_fingerprint)` → `(qualname, body_fingerprint)` → `body_fingerprint`. The `assert False` manual-raises exemption applies only to specific handlers that cannot catch `AssertionError`; `AssertionError`, `Exception`, `BaseException`, and bare `except:` handlers are always flagged when they swallow.
- **Limitation (test integrity cannot detect)**: weaker expected values (e.g., `assert x == 42` → `assert x is not None`), heavy mocking, assertions/swallows hidden inside helper functions, call-containing identical comparisons (e.g., `assert f() == f()`), and tests that are both renamed/moved *and* edited in the same PR.
- **Real-repo verification (`pallets/click`, 20 most recent non-merge commits changing test files)**: **9** total hits across 2 commits (**0** hits across 18 commits, including 7 test-reorganization/move commits); rerun after closing the 6 test-integrity bypasses (including `check_pytest_configs`) produced the exact same **9** hits (0 new false positives):
  - `b55b5e2` (5 hits): 5 legitimate deprecation removals (`test_parameter_human_readable_name_deprecated`, `test_parameter_human_readable_name_override_deprecated`, `test_isolated_filesystem_deprecated`, `test_isolated_runner`, `test_isolated_runner_custom_tempdir`).
  - `7a81527` (4 hits): 1 legitimate removal (`test_context_protected_args_deprecated`), 3 benign rename-and-edit changes (`test_unusable_name_names_the_release_that_refuses_it`, `test_duplicate_names_warning`, `test_duplicate_option_name_with_normalization_only_warns`).

## 4. Requirements for Later Steps
- Fail on files with syntax errors (`has_syntax_errors=True` or disallowed source encoding; message reports `(checked with Python X.Y)`).
- Flag unresolved multi-part non-stdlib absolute imports that match trailing files/packages under unconfigured directories as blocking `possible-missing-source-root` findings (`core/graph/resolver.py` + `core/rules/engine.py`, `f2e0d62`).
- Any unsuppressed blocking violation fails, whatever the risk score.
- CI reads rules (`architecture.yaml`) from the base branch.
- Security requirement: a PR can edit `.github/workflows/gatekeeper.yml` directly, so enforce branch protection and require human review on workflow changes.
- Report newly added `gatekeeper-ignore` comments for human approval.
- `CALLS` edges are advisory only.
- Redesign the SQLite schema: `nodes.id` collides across commits.

## 5. Open Items
- ~~Symlink tests are skipped on Windows; run them in Linux CI.~~ Closed: symlink tests ran in the Ubuntu CI jobs (run #2, commit `f37f167`); they remain skipped on Windows where unprivileged symlink creation is disabled.
- Pin the Python version used for analysis in CI.
- ~~`fixtures/` produces `possible-missing-source-root` findings when checking this repo without `--base`.~~ Closed by `exclude: ["fixtures/**"]` in root `architecture.yaml` (verified: `gatekeeper.cli.main check --path .` reported `PASSED: 27 files checked, 0 blocking, 0 warning.` and `Files excluded: 7`).
