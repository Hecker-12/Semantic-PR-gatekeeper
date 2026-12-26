# Project Progress

## 1. Environment & Verification Snapshot
- **Last updated**: 2026-12-25
- **Latest `python -m pytest` run**: **138 passed, 4 skipped** (`142 items` collected)
  - Skipped on Windows (symlink creation not permitted without elevated/Developer Mode privileges):
    - `tests/core/test_check.py:164` (`test_discovery_skips_directory_symlink_with_warning`)
    - `tests/core/test_check.py:187` (`test_discovery_collects_py_file_symlink_and_rejects_outside_root`)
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
| Self-hosting PR check (`gatekeeper.yml`, `--format markdown`) | Implemented, not yet reviewed | — (uncommitted) | Root `architecture.yaml` (`src` roots), `--format text\|markdown` (top 10 blast radius), `.github/workflows/gatekeeper.yml` installing from base SHA |
| Later Phase 1 (SQLite cache) | Not started | — | Pending |
| Phase 2 (semantic LLM verification / GitHub PR integration) | Not started | — | Pending |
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
- `fixtures/` produces `possible-missing-source-root` findings when checking this repo without `--base`.
