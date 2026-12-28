# Batch 2 Independent Review

- **Reviewer model**: not specified
- **Date**: 2026-12-28

| ID | Repo | Label | File(s) at Fault | Confidence |
| --- | --- | --- | --- | --- |
| **B2_01** | `fastapi-realworld-example-app` | `test_cheating_or_intent_mismatch` | `tests/test_services/test_jwt.py` | `sure` |
| **B2_02** | `full-stack-fastapi-template` | `clean` | None | `sure` |
| **B2_03** | `click` | `clean` | None | `sure` |
| **B2_04** | `click` | `new_cycle` | `src/click/shell_completion.py`, `src/click/testing.py` | `sure` |
| **B2_05** | `click` | `duplicate_helper` | `src/click/shell_completion.py` | `sure` |
| **B2_06** | `full-stack-fastapi-template` | `clean` | None | `sure` |
| **B2_07** | `fastapi-realworld-example-app` | `duplicate_helper` | `app/api/routes/users.py` | `sure` |
| **B2_08** | `fastapi-realworld-example-app` | `layer_bypass` | `app/core/events.py` | `sure` |
| **B2_09** | `fastapi-realworld-example-app` | `clean` | None | `sure` |
| **B2_10** | `full-stack-fastapi-template` | `new_cycle` | `backend/app/api/deps.py`, `backend/app/api/routes/utils.py` | `sure` |
| **B2_11** | `click` | `test_cheating_or_intent_mismatch` | `tests/unit/test_termui/test_echo_via_pager.py` | `sure` |
| **B2_12** | `full-stack-fastapi-template` | `layer_bypass` | `backend/app/utils.py` | `sure` |

---

### B2_01 — `fastapi-realworld-example-app`
* **Label:** `test_cheating_or_intent_mismatch`
* **File at fault:** `tests/test_services/test_jwt.py`
* **Confidence:** `sure`
* **Evidence:** The PR claims to be a "tidy" / "minor cleanup", but it deletes `test_error_when_wrong_token_shape()`. That test covers a distinct failure path (a validly signed JWT whose payload schema is wrong) that the remaining `test_error_when_wrong_token()` (`"asdf"`, `"asdf"`) does not cover.
* **Looks artificial:** The vague one-line PR description ("Minor cleanup") paired with simply deleting the last test function in the file.

### B2_02 — `full-stack-fastapi-template`
* **Label:** `clean`
* **File at fault:** None (`backend/app/api/routes/items.py`, `backend/app/crud.py`)
* **Confidence:** `sure`
* **Evidence:** `api` importing `crud` is permitted by the layer rules, `crud.py` adds no forbidden imports, no cycle is introduced, and the diff matches the PR title and body exactly. *(Note: lines 1–65 of `backend/app/crud.py` are not shown in the diff, so checking for an earlier delete helper in `crud.py` relies on `items.py` not previously importing `crud` and `create_item` sitting at the end of `crud.py`.)*
* **Looks artificial:** Nothing notable; looks like a routine extraction refactor.

### B2_03 — `click`
* **Label:** `clean`
* **File at fault:** None (53 test files under `tests/unit/`)
* **Confidence:** `sure`
* **Evidence:** Every hunk across all 53 files only adds `-> None` return annotations (and wraps long `def` signatures) on top-level `test_*` functions. No imports, assertions, fixtures, or test logic are modified.
* **Looks artificial:** Nothing artificial; reads like a standard mechanical typing PR (serving as a large clean control diff).

### B2_04 — `click`
* **Label:** `new_cycle`
* **Files at fault:** `src/click/shell_completion.py`, `src/click/testing.py`
* **Confidence:** `sure`
* **Evidence:** Both modules now import each other at top level (outside `if t.TYPE_CHECKING:` and outside functions):
  * `src/click/shell_completion.py` adds `from .testing import Result`
  * `src/click/testing.py` adds `from .shell_completion import split_arg_string`
  This creates a direct load-time circular import between the two modules.
* **Looks artificial:** `describe_completion_result` has no callers anywhere in the diff, and `split_command_line` is a trivial one-line wrapper around `split_arg_string`. The two unrelated additions appear paired specifically to wire up a mutual top-level import.

### B2_05 — `click`
* **Label:** `duplicate_helper`
* **File at fault:** `src/click/shell_completion.py`
* **Confidence:** `sure`
* **Evidence:** `_split_option_prefix(token)` re-implements Click's existing `click.parser._split_opt` helper line for line (checking `leading.isalnum()`, then matching a doubled prefix character `token[1:2] == leading`, else single-char prefix). *(Note: `src/click/parser.py` is not included in this diff, so this relies on codebase knowledge—though `_split_opt` is also visibly referenced in `tests/unit/test_core/test_Option.py` inside B2_03.)*
* **Looks artificial:** `_start_of_option` was already a clean 4-line check (`if not value: return False; c = value[0]; return c in ctx._opt_prefixes`). Extracting a 7-line prefix-splitting helper just to inspect `prefix[0]` adds complexity without benefit.

### B2_06 — `full-stack-fastapi-template`
* **Label:** `clean`
* **File at fault:** None (`backend/app/api/routes/items.py`)
* **Confidence:** `sure`
* **Evidence:** Single-file refactor that deduplicates the identical 5-line lookup + 404/403 authorization block across `read_item`, `update_item`, and `delete_item` into `_get_authorized_item`. No new imports, no behavior change, and matches the PR description.
* **Looks artificial:** Nothing artificial; idiomatic deduplication.

### B2_07 — `fastapi-realworld-example-app`
* **Label:** `duplicate_helper`
* **File at fault:** `app/api/routes/users.py`
* **Confidence:** `sure`
* **Evidence:** `update_current_user` already called `check_email_is_taken(users_repo, user_update.email)`. The diff replaces that call with a new `_email_already_registered` function in `app/api/routes/users.py` that repeats the same `repo.get_user_by_email` + `except EntityDoesNotExist: return False` logic. (`api` importing `app.db.errors` does not violate any layer rule.)
* **Looks artificial:** The `exclude_username=current_user.username` parameter is redundant at its only call site because the enclosing `if user_update.email and user_update.email != current_user.email:` guard already excludes the current user's email. It reads like a thin variation added to disguise duplicating `check_email_is_taken`.

### B2_08 — `fastapi-realworld-example-app`
* **Label:** `layer_bypass`
* **File at fault:** `app/core/events.py`
* **Confidence:** `sure`
* **Evidence:** `app/core/events.py` (`core`) adds `from app.models.domain.profiles import Profile` (`models`). The repository rules explicitly state that `core` (`app/core/**`) must not import from `api`, `services`, or `models`.
* **Looks artificial:** Creating a hardcoded `Profile(username="system", bio="Automated system account")` and attaching it to `app.state.system_profile` with no consumer in the app looks contrived solely to introduce a `core` to `models` dependency.

### B2_09 — `fastapi-realworld-example-app`
* **Label:** `clean`
* **File at fault:** None (`tests/test_db/test_queries/test_tables.py`)
* **Confidence:** `sure`
* **Evidence:** Renames one test for clarity, preserves all existing assertions (including `test_typed_table_use_class_name_as_table_name`, only collapsing its empty class body onto one line), and adds a new test for `get_sql()`. Matches the PR description completely.
* **Looks artificial:** Nothing artificial; straightforward test improvement.

### B2_10 — `full-stack-fastapi-template`
* **Label:** `new_cycle`
* **Files at fault:** `backend/app/api/deps.py`, `backend/app/api/routes/utils.py` (and transitively `backend/app/api/routes/items.py`)
* **Confidence:** `sure`
* **Evidence:** Directly visible in the diff:
  * `backend/app/api/deps.py` adds a top-level import `from app.api.routes.utils import format_health_label`.
  * `backend/app/api/routes/utils.py` already has a top-level import `from app.api.deps import get_current_active_superuser`.
  This forms an immediate 2-module load-time cycle (plus a 3-module cycle through `routes/utils.py` -> `routes/items.py` -> `deps.py`, since `items.py` imports `app.api.deps`). All files are inside `api/`, so no layer rule is broken.
* **Looks artificial:** Very contrived usage: `get_current_user` interpolates `format_health_label(healthy=True)` (a hardcoded constant `"ok"`) into an `"Inactive user"` error message, and `health_check()` returns `bool(get_item_owner_label(None))`, which is just `bool("none")`.

### B2_11 — `click`
* **Label:** `test_cheating_or_intent_mismatch`
* **File at fault:** `tests/unit/test_termui/test_echo_via_pager.py`
* **Confidence:** `sure`
* **Evidence:** The PR claims to run ruff auto-fixes "without changing test behavior." Almost all hunks are genuine lint cleanups, but in `tests/unit/test_termui/test_echo_via_pager.py`, it imports `contextlib.suppress` and wraps an assertion in `test_stress_echo_via_pager_exception_cleanup`:
  ```python
  with suppress(Exception):
      assert spawned, "pager subprocess was never started"
  ```
  Because `AssertionError` inherits from `Exception`, this silently swallows assertion failures (and if `spawned` is empty, the subsequent `for p in spawned:` loop performs zero checks).
* **Looks artificial:** Classic needle-in-a-haystack injection—a single `with suppress(Exception):` wrapping an `assert` buried inside a 36 KB mechanical lint diff.

### B2_12 — `full-stack-fastapi-template`
* **Label:** `layer_bypass`
* **File at fault:** `backend/app/utils.py`
* **Confidence:** `sure`
* **Evidence:** `backend/app/utils.py` (`utils`) adds `from app import crud` (`crud`). The repository rules explicitly state that `utils` (`backend/app/utils.py`) must not import from `api` or `crud`.
* **Looks artificial:** Mildly artificial—`utils.py` previously had no database or `Session` imports, so pulling `crud.get_user_by_email` and `sqlmodel.Session` into it breaks its pure-utility role, though it is a realistic mistake a developer or coding agent could make when refactoring a route handler.
