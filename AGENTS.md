# Project Rules: Semantic PR Risk & Architecture Gatekeeper

## Core Architecture Principle
- Neuro-symbolic discipline: Never use an LLM for anything deterministic AST parsing or graph algorithms can prove (imports, cycles, layer rules, blast radius).
- Follow strict layering: `cli/` and `api/` -> `core/` (graph, rules, checks, LLM verifier) -> `parsers/` & `storage/`. Never let `cli/` or `api/` talk to SQLite directly.

## Python & Dependency Standards
- Target Python 3.11+ with strict type hints and Pydantic v2 models.
- Use modern `tree-sitter` (v0.27+) and `tree-sitter-python` (v0.25+): `Language(tspython.language())`, `Parser(PY_LANGUAGE)`, and `QueryCursor`. Never use deprecated `parser.set_language()` or `Language.build_library()`.
- All file paths must work cross-platform (use `pathlib.Path`, never hardcode `/` separators).

## Verification Loop
- Before finishing any task, run `pytest` and fix all failures.
- Never weaken or delete existing assertions to make tests pass.
- Do not modify files outside the approved implementation plan without asking.
- Update docs/PROGRESS.md at the end of every task. Record only what was actually run or verified.

## Working Rules
- Before starting, run "git fetch" and confirm the required commits are on origin/main. If a stated prerequisite is missing, stop and say so.
- Work on a feature branch. Never commit to main, and commit or push only when asked.
- If an existing assertion must change, stop and show which one and why.
- Report only what you ran, with the command and result. Say what you could not verify.
- Never edit benchmarks/cases/ or benchmarks/results/ unless the task says so.
- Never print, log or commit API keys or other secrets.
- When fixing a bug, add the failing test first.

## Agent skills

### Issue tracker

Issues and specs are tracked as GitHub Issues in `Hecker-12/Semantic-PR-gatekeeper` (PRs as a triage surface: no). See `docs/agents/issue-tracker.md`.

### Triage labels

Uses the five default canonical triage labels (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` at the repo root, created lazily). See `docs/agents/domain.md`.
