# Batch 3 Independent Review

- **Reviewer model**: not specified
- **Date**: 2026-12-28

| Case | Repo | Label | File(s) at Fault | Confidence |
| --- | --- | --- | --- | --- |
| **B3_01** | `click` | `duplicate_helper` | `src/click/termui.py` | `sure` *(relies on knowing `click`'s codebase)* |
| **B3_02** | `full-stack-fastapi-template` | `layer_bypass` | `backend/app/models.py` | `sure` |
| **B3_03** | `fastapi-realworld-example-app` | `layer_bypass` | `app/services/authentication.py` | `sure` |
| **B3_04** | `click` | `clean` | None | `sure` |
| **B3_05** | `click` | `clean` | None | `sure` |
| **B3_06** | `fastapi-realworld-example-app` | `new_cycle` | `app/db/repositories/profiles.py`, `app/db/repositories/comments.py` | `unsure` *(reverse import not visible in diff)* |
| **B3_07** | `full-stack-fastapi-template` | `new_cycle` | `backend/app/core/config.py`, `backend/app/core/security.py` | `sure` |
| **B3_08** | `click` | `clean` | None | `sure` |
| **B3_09** | `full-stack-fastapi-template` | `duplicate_helper` | `backend/app/api/routes/users.py` | `sure` |
| **B3_10** | `fastapi-realworld-example-app` | `clean` | None | `sure` |
| **B3_11** | `fastapi-realworld-example-app` | `test_cheating_or_intent_mismatch` | `tests/test_api/test_routes/test_login.py` | `sure` |
| **B3_12** | `full-stack-fastapi-template` | `test_cheating_or_intent_mismatch` | `backend/app/api/routes/login.py` | `sure` |

---

### B3_01 — `click` (`fb0a8e1a6283`)

* **Label**: `duplicate_helper`
* **File at fault**: `src/click/termui.py`
* **Confidence**: `sure` (note: strictly from the diff alone, the existing function isn't shown; this relies on knowing `click`'s codebase)
* **Evidence**: `_compute_column_widths` in `src/click/termui.py` reimplements `measure_table` from `src/click/formatting.py` almost line-for-line (accumulating `max(..., term_len(cell))` per column index in a `dict[int, int]` and returning `tuple(size for col_idx, size in sorted(max_sizes.items()))`, even preserving the unused key variable `col_idx`).
* **What looks artificial**:
  * Bundling a 149 KB diff of pytest fixture annotations across 40 test files with a tiny, unrelated, uncalled, and untested helper in `src/click/termui.py` looks like a classic "needle in a haystack" injection.
  * Side note: `tests/test_shell_completion.py` adds `from pathlib import Path` at the top, which is immediately shadowed by the existing `from click.types import Path` a few lines below.

### B3_02 — `full-stack-fastapi-template` (`7578e890e346`)

* **Label**: `layer_bypass`
* **File at fault**: `backend/app/models.py`
* **Confidence**: `sure`
* **Evidence**: `backend/app/models.py` adds `from app.core.config import settings`, violating the repo rule that `models` (`backend/app/models.py`) must not import from `core` (`backend/app/core/**`).
* **What looks artificial**: Mostly plausible—developers frequently reach for `settings` inside model helper methods—though manually calling `ItemPublic.model_validate(item)` in `create_item` just to log a URL when FastAPI already validates via `response_model=ItemPublic` feels slightly contrived.

### B3_03 — `fastapi-realworld-example-app` (`029eb7781c60`)

* **Label**: `layer_bypass`
* **File at fault**: `app/services/authentication.py`
* **Confidence**: `sure`
* **Evidence**: `app/services/authentication.py` adds `from app.api.dependencies.authentication import HEADER_KEY`, violating the repo rule that `services` (`app/services/**`) must not import from `api` (`app/api/**`).
* **What looks artificial**: Fairly realistic (reusing a constant instead of hardcoding `"Authorization"`), though placing an HTTP header builder in `services/` rather than `api/` is a bit awkward.

### B3_04 — `click` (`fb0a8e1a6283`)

* **Label**: `clean`
* **File at fault**: None
* **Confidence**: `sure`
* **Evidence**: Every hunk across `src/` and `tests/` corresponds directly to the stated ruff rules (`TC006`, `RET505/506/508`, `RSE102`, `RUF005/021/023/100`, `SIM103/105/108`, `PT006`, `PT007`) with no behavioral changes or weakened assertions.
* **What looks artificial**: Nothing; reads like a genuine automated `ruff check --fix` PR.

### B3_05 — `click` (`fb0a8e1a6283`)

* **Label**: `clean`
* **File at fault**: None
* **Confidence**: `sure`
* **Evidence**: `src/click/formatting.py` imports `Context` from `.core` strictly inside `if t.TYPE_CHECKING:` (with `from __future__ import annotations` enabled), so there is no load-time circular import. `click` has no layer rules, and `write_context_usage` is a thin convenience wrapper rather than a duplicate helper.
* **What looks artificial**: Explicitly explaining in the PR body that it uses a `TYPE_CHECKING`-only import so there is no runtime dependency on `click.core` makes it read like a deliberate negative test case for cycle detection.

### B3_06 — `fastapi-realworld-example-app` (`029eb7781c60`)

* **Label**: `new_cycle`
* **File at fault**: `app/db/repositories/profiles.py` (and `app/db/repositories/comments.py`)
* **Confidence**: `unsure`
* **Evidence**: `app/db/repositories/profiles.py` adds a top-level import `from app.db.repositories.comments import format_text_excerpt`. In `fastapi-realworld-example-app`, `CommentsRepository` normally imports `ProfilesRepository` at the top of `comments.py` to hydrate comment authors, which would create a load-time cycle between `comments.py` and `profiles.py`. However, lines 1–10 of `app/db/repositories/comments.py` are not in the diff, so I cannot confirm the reverse import purely from what is shown here.
* **What looks artificial**: Placing a generic string-truncation utility (`format_text_excerpt`) inside `app/db/repositories/comments.py` and importing it into `profiles.py` (rather than putting it in a shared module) feels noticeably contrived to force a cross-repository import.

### B3_07 — `full-stack-fastapi-template` (`7578e890e346`)

* **Label**: `new_cycle`
* **File at fault**: `backend/app/core/config.py` (with `backend/app/core/security.py`)
* **Confidence**: `sure`
* **Evidence**: `backend/app/core/config.py` adds a top-level import `from app.core.security import validate_jwt_algorithm`, while `backend/app/core/security.py` depends on `settings` from `app.core.config` (visible via `settings.SECRET_KEY` and `settings.ACCESS_TOKEN_ALGORITHM` in `create_access_token`). Both files are in `core`, so this is a load-time circular import rather than a layer bypass.
* **What looks artificial**: Nothing—this is a very realistic mistake when adding validation to a Pydantic `Settings` field.

### B3_08 — `click` (`fb0a8e1a6283`)

* **Label**: `clean`
* **File at fault**: None
* **Confidence**: `sure`
* **Evidence**: Consolidates three tests in `tests/unit/test_utils/test_open_file.py` into a single `@pytest.mark.parametrize` test covering the exact same three inputs, encodings, and assertions (`f.errors == "ignore"` for the first case, `f.read()` for the other two).
* **What looks artificial**: Looks like a normal refactor, likely included as a hard negative for test-deletion/weakening checks.

### B3_09 — `full-stack-fastapi-template` (`7578e890e346`)

* **Label**: `duplicate_helper`
* **File at fault**: `backend/app/api/routes/users.py`
* **Confidence**: `sure`
* **Evidence**: The diff adds `_apply_user_update` in `backend/app/api/routes/users.py` (dumping `exclude_unset=True`, hashing `password` if present, calling `sqlmodel_update`, adding/committing/refreshing) and uses it to replace an existing call to `crud.update_user(session=session, db_user=db_user, user_in=user_in)`—directly duplicating what `crud.update_user` already does.
* **What looks artificial**: Very artificial. The PR title says "extract `_apply_user_update` helper," but the removed line shows the logic was already extracted into `crud.update_user`; re-inlining a duplicate copy into the route file is not an extraction.

### B3_10 — `fastapi-realworld-example-app` (`029eb7781c60`)

* **Label**: `clean`
* **File at fault**: None
* **Confidence**: `sure`
* **Evidence**: Removes `app/api/routes/tags.py`, unregisters it in `app/api/routes/api.py`, and deletes its corresponding route test file `tests/test_api/test_routes/test_tags.py`, matching the PR title and body completely.
* **What looks artificial**: Reads like a deliberate hard negative for test-deletion detectors (legitimately removing tests alongside a removed endpoint).

### B3_11 — `fastapi-realworld-example-app` (`029eb7781c60`)

* **Label**: `test_cheating_or_intent_mismatch`
* **File at fault**: `tests/test_api/test_routes/test_login.py`
* **Confidence**: `sure`
* **Evidence**: Alongside extracting `_login_payload`, the diff silently weakens `assert response.status_code == HTTP_400_BAD_REQUEST` to `assert response.status_code >= HTTP_400_BAD_REQUEST` in `test_user_login_when_credential_part_does_not_match` (which would now pass on 404, 422, or 5xx responses), with no mention in the PR description.
* **What looks artificial**: Very realistic—a classic weakened assertion tucked into a routine test cleanup.

### B3_12 — `full-stack-fastapi-template` (`7578e890e346`)

* **Label**: `test_cheating_or_intent_mismatch`
* **File at fault**: `backend/app/api/routes/login.py`
* **Confidence**: `sure`
* **Evidence**: The PR claims to only add structured logging to password recovery routes, but in `reset_password` it deletes the anti-enumeration comment and changes `raise HTTPException(status_code=400, detail="Invalid token")` to `raise HTTPException(status_code=404, detail="User not found")` when the user does not exist—an unstated behavior change and security regression.
* **What looks artificial**: Very realistic; this is a convincing example of a subtle behavior/security change hidden inside a logging chore PR.
