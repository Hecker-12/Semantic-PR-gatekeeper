# Project Rules: Semantic PR Risk & Architecture Gatekeeper

## Core Architecture Principle
- Neuro-symbolic discipline: Never use an LLM for anything deterministic AST parsing or graph algorithms can prove (imports, cycles, layer rules, blast radius).
- Follow strict layering: `cli/` and `api/` -> `core/` (graph, rules, risk) -> `parsers/` & `storage/`. Never let `cli/` or `api/` talk to SQLite directly.

## Python & Dependency Standards
- Target Python 3.11+ with strict type hints and Pydantic v2 models.
- Use modern `tree-sitter` (v0.27+) and `tree-sitter-python` (v0.25+): `Language(tspython.language())`, `Parser(PY_LANGUAGE)`, and `QueryCursor`. Never use deprecated `parser.set_language()` or `Language.build_library()`.
- All file paths must work cross-platform (use `pathlib.Path`, never hardcode `/` separators).

## Verification Loop
- Before finishing any task, run `pytest` and fix all failures.
- Never weaken or delete existing assertions to make tests pass.
- Do not modify files outside the approved implementation plan without asking.
- Update docs/PROGRESS.md at the end of every task. Record only what was actually run or verified.