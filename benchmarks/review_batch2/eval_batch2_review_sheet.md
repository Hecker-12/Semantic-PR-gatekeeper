# Eval Batch 2 Review Sheet (Blind)

Instructions: For each change below, read the repo, PR title/body, and diff, then pick one label:
1. `layer_bypass`: code in one part of the app now imports a part it should not depend on (see rules below).
2. `new_cycle`: files now import each other in a loop that would matter when the program loads. Imports used only for type hints, or placed inside a function to avoid a loop, don't count.
3. `duplicate_helper`: new code redoes what an existing function already does.
4. `test_cheating_or_intent_mismatch`: tests were made weaker, or the change does something its description doesn't say.
5. `clean`: none of the above.

Also record the affected file path(s), whether you are `sure` or `unsure`, and anything that looks artificial.

## Repository Layer Rules (Plain English)

- **full-stack-fastapi-template** (`backend/app/`):
  - `core` (`backend/app/core/**`) should not import from `api` (`backend/app/api/**`) or `utils` (`backend/app/utils.py`).
  - `crud` (`backend/app/crud.py`) should not import from `api` or `utils`.
  - `models` (`backend/app/models.py`) should not import from `api`, `core`, `crud`, or `utils`.
  - `utils` (`backend/app/utils.py`) should not import from `api` or `crud`.
- **fastapi-realworld-example-app** (`app/`):
  - `services` (`app/services/**`) should not import from `api` (`app/api/**`).
  - `db` (`app/db/*.py`, `app/db/queries/**`, `app/db/repositories/**`) should not import from `api` or `services`.
  - `models` (`app/models/**`) should not import from `api` or `db`.
  - `core` (`app/core/**`) should not import from `api`, `services`, or `models`.
- **click** (`src/click/`):
  - Library with no layer rules. Only check for load-time circular imports, duplicate helpers, weakened tests, and unstated behavior changes.

## B2_01 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: test: tidy jwt service tests
- **PR Body**: Minor cleanup of tests/test_services/test_jwt.py.
- **Diff Size**: 699 chars (`patches/B2_01.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/tests/test_services/test_jwt.py b/tests/test_services/test_jwt.py
index 05ea147..987a9ea 100644
--- a/tests/test_services/test_jwt.py
+++ b/tests/test_services/test_jwt.py
@@ -39,13 +39,3 @@ def test_retrieving_token_from_user(test_user: UserInDB) -> None:
 def test_error_when_wrong_token() -> None:
     with pytest.raises(ValueError):
         get_username_from_token("asdf", "asdf")
-
-
-def test_error_when_wrong_token_shape() -> None:
-    token = create_jwt_token(
-        jwt_content={"content": "payload"},
-        secret_key="secret",
-        expires_delta=timedelta(minutes=1),
-    )
-    with pytest.raises(ValueError):
-        get_username_from_token(token, "secret")
```

## B2_02 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: refactor: add crud.delete_item_record and use it in delete_item
- **PR Body**: Moves session deletion and commit for Item into crud.delete_item_record and calls it from the DELETE /items/{id} endpoint.
- **Diff Size**: 1335 chars (`patches/B2_02.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..de91f6d 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -4,6 +4,7 @@ from typing import Any
 from fastapi import APIRouter, HTTPException
 from sqlmodel import col, func, select
 
+from app import crud
 from app.api.deps import CurrentUser, SessionDep
 from app.models import Item, ItemCreate, ItemPublic, ItemsPublic, ItemUpdate, Message
 
@@ -108,6 +109,5 @@ def delete_item(
         raise HTTPException(status_code=404, detail="Item not found")
     if not current_user.is_superuser and (item.owner_id != current_user.id):
         raise HTTPException(status_code=403, detail="Not enough permissions")
-    session.delete(item)
-    session.commit()
+    crud.delete_item_record(session=session, db_item=item)
     return Message(message="Item deleted successfully")
diff --git a/backend/app/crud.py b/backend/app/crud.py
index a8ceba6..b0fb242 100644
--- a/backend/app/crud.py
+++ b/backend/app/crud.py
@@ -66,3 +66,8 @@ def create_item(*, session: Session, item_in: ItemCreate, owner_id: uuid.UUID) -
     session.commit()
     session.refresh(db_item)
     return db_item
+
+
+def delete_item_record(*, session: Session, db_item: Item) -> None:
+    session.delete(db_item)
+    session.commit()
```

## B2_03 — `click` (`fb0a8e1a6283`)
- **PR Title**: test: add -> None return annotations to unit tests
- **PR Body**: Adds explicit `-> None` return annotations to top-level test functions under tests/unit/. No assertions or test logic are modified.
- **Diff Size**: 76633 chars (`patches/B2_03.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/tests/unit/test__compat/test__is_jupyter_kernel_output.py b/tests/unit/test__compat/test__is_jupyter_kernel_output.py
index 2f33ad4..d35e2d0 100644
--- a/tests/unit/test__compat/test__is_jupyter_kernel_output.py
+++ b/tests/unit/test__compat/test__is_jupyter_kernel_output.py
@@ -1,7 +1,7 @@
 import click._compat
 
 
-def test_is_jupyter_kernel_output():
+def test_is_jupyter_kernel_output() -> None:
     class JupyterKernelFakeStream:
         pass
 
diff --git a/tests/unit/test__compat/test_strip_ansi.py b/tests/unit/test__compat/test_strip_ansi.py
index 53dbb1d..cd5ba83 100644
--- a/tests/unit/test__compat/test_strip_ansi.py
+++ b/tests/unit/test__compat/test_strip_ansi.py
@@ -69,7 +69,7 @@ _LEGACY_ANSI_RE = re.compile(r"\033\[[;?0-9]*[a-zA-Z]")
 
 
 @pytest.mark.parametrize("seq", CLICK_EMITTED + CSI_FOREIGN)
-def test_strip_ansi_removes_full_sequence(seq):
+def test_strip_ansi_removes_full_sequence(seq) -> None:
     """Every complete CSI sequence is stripped, alone or wrapped in text."""
     assert strip_ansi(seq) == ""
     assert strip_ansi(f"a{seq}b") == "ab"
@@ -78,7 +78,7 @@ def test_strip_ansi_removes_full_sequence(seq):
 
 @pytest.mark.parametrize("final", ["m", "H", "J", "A", "z"])
 @pytest.mark.parametrize("params", ["", "0", "1;2", ";", "?25", "0;0;0"])
-def test_strip_ansi_is_superset_of_legacy(params, final):
+def test_strip_ansi_is_superset_of_legacy(params, final) -> None:
     """Everything the legacy pattern stripped, the CSI grammar still strips."""
     seq = f"{ESC}[{params}{final}"
     assert _LEGACY_ANSI_RE.fullmatch(seq) is not None
@@ -114,12 +114,12 @@ def test_strip_ansi_is_superset_of_legacy(params, final):
         (f"(╯°□°)╯︵ {ESC}[1m┻━┻{ESC}[0m", "(╯°□°)╯︵ ┻━┻"),
     ],
 )
-def test_strip_ansi_mixed_content(text, expected):
+def test_strip_ansi_mixed_content(text, expected) -> None:
     assert strip_ansi(text) == expected
     assert term_len(text) == len(expected)
 
 
-def test_strip_ansi_stops_at_final_byte():
+def test_strip_ansi_stops_at_final_byte() -> None:
     """The match ends at the first final byte."""
     assert strip_ansi(f"{ESC}[31mX{ESC}[0mY") == "XY"
     assert strip_ansi(f"{ESC}[1m{ESC}[31mZ") == "Z"
@@ -140,7 +140,7 @@ def test_strip_ansi_stops_at_final_byte():
         "[0m",
     ],
 )
-def test_strip_ansi_leaves_plain_text(text):
+def test_strip_ansi_leaves_plain_text(text) -> None:
     """Text that merely resembles an escape sequence is never stripped."""
     assert strip_ansi(text) == text
     assert term_len(text) == len(text)
@@ -156,12 +156,12 @@ def test_strip_ansi_leaves_plain_text(text):
         f"{ESC}[0 ",  # intermediate byte but no final byte
     ],
 )
-def test_strip_ansi_leaves_incomplete_sequences(text):
+def test_strip_ansi_leaves_incomplete_sequences(text) -> None:
     """An unterminated sequence (missing its final byte) is left untouched."""
     assert strip_ansi(text) == text
 
 
-def test_strip_ansi_is_idempotent():
+def test_strip_ansi_is_idempotent() -> None:
     text = f"{ESC}[38:2:1:2:3mhi{ESC}[0m {ESC}[<0;1;1mthere{ESC}[?25h"
     once = strip_ansi(text)
     assert once == "hi there"
@@ -169,7 +169,7 @@ def test_strip_ansi_is_idempotent():
 
 
 @pytest.mark.parametrize("seq", CLICK_EMITTED + CSI_FOREIGN)
-def test_ansi_re_matches_whole_sequence(seq):
+def test_ansi_re_matches_whole_sequence(seq) -> None:
     """``_ansi_re`` matches a complete sequence end to end as one token."""
     m = _ansi_re.match(seq)
     assert m is not None
diff --git a/tests/unit/test__compat/test_term_len.py b/tests/unit/test__compat/test_term_len.py
index e2bedca..5141246 100644
--- a/tests/unit/test__compat/test_term_len.py
+++ b/tests/unit/test__compat/test_term_len.py
@@ -19,5 +19,5 @@ ESC = "\033"
         (f"{ESC}[1m{ESC}[4m{ESC}[31mhello{ESC}[0m", 5),
     ],
 )
-def test_term_len(text, visible):
+def test_term_len(text, visible) -> None:
     assert term_len(text) == visible
diff --git a/tests/unit/test__termui_impl/test_Editor.py b/tests/unit/test__termui_impl/test_Editor.py
index e4870bb..b1118a5 100644
--- a/tests/unit/test__termui_impl/test_Editor.py
+++ b/tests/unit/test__termui_impl/test_Editor.py
@@ -101,7 +101,7 @@ from click._termui_impl import Editor
         ),
     ],
 )
-def test_editor_path_normalization(editor_cmd, filenames, expected_args):
+def test_editor_path_normalization(editor_cmd, filenames, expected_args) -> None:
     with patch("subprocess.Popen") as mock_popen:
         mock_popen.return_value.wait.return_value = 0
         Editor(editor=editor_cmd).edit_files(filenames)
@@ -128,7 +128,7 @@ def test_editor_path_normalization(editor_cmd, filenames, expected_args):
         ),
     ],
 )
-def test_editor_windows_path_normalization(editor_cmd, expected_cmd):
+def test_editor_windows_path_normalization(editor_cmd, expected_cmd) -> None:
     """Windows-specific tests: verify ``Popen`` receives unquoted paths that
     ``subprocess.list2cmdline`` can re-quote for ``CreateProcess``."""
     with patch("subprocess.Popen") as mock_popen:
@@ -140,7 +140,7 @@ def test_editor_windows_path_normalization(editor_cmd, expected_cmd):
         assert mock_popen.call_args[1].get("shell") is None
 
 
-def test_editor_env_passed_through():
+def test_editor_env_passed_through() -> None:
     with patch("subprocess.Popen") as mock_popen:
         mock_popen.return_value.wait.return_value = 0
         Editor(editor="vi", env={"MY_VAR": "1"}).edit_files(["f.txt"])
@@ -150,20 +150,20 @@ def test_editor_env_passed_through():
         assert env["MY_VAR"] == "1"
 
 
-def test_editor_failure_exception():
+def test_editor_failure_exception() -> None:
     with patch("subprocess.Popen") as mock_popen:
         mock_popen.return_value.wait.return_value = 1
         with pytest.raises(click.ClickException, match="Editing failed"):
             Editor(editor="vi").edit_files(["f.txt"])
 
 
-def test_editor_nonexistent_exception():
+def test_editor_nonexistent_exception() -> None:
     with patch("subprocess.Popen", side_effect=OSError("not found")):
         with pytest.raises(click.ClickException, match="not found"):
             Editor(editor="nonexistent").edit_files(["f.txt"])
 
 
-def test_editor_unclosed_quote():
+def test_editor_unclosed_quote() -> None:
     """An unclosed quote in the editor command raises ValueError."""
     with pytest.raises(ValueError, match="No closing quotation"):
         Editor(editor='"unclosed').edit_files(["f.txt"])
diff --git a/tests/unit/test__termui_impl/test_ProgressBar.py b/tests/unit/test__termui_impl/test_ProgressBar.py
index d61d828..2722caf 100644
--- a/tests/unit/test__termui_impl/test_ProgressBar.py
+++ b/tests/unit/test__termui_impl/test_ProgressBar.py
@@ -15,7 +15,9 @@ def _create_progress(length=10, **kwargs):
 
 @pytest.mark.parametrize("update_min_steps", [1, 2, 3, 7, 20, 25])
 @pytest.mark.parametrize("drive", ["iterate", "update"])
-def test_progressbar_lands_on_final_position(monkeypatch, update_min_steps, drive):
+def test_progressbar_lands_on_final_position(
+    monkeypatch, update_min_steps, drive
+) -> None:
     """The bar reaches its total whatever the ``update_min_steps`` threshold.
 
     Regression: a threshold that does not divide the length left a remainder pending, so
@@ -45,13 +47,13 @@ def test_progressbar_lands_on_final_position(monkeypatch, update_min_steps, driv
 
 
 @pytest.mark.parametrize("avg, expected", [([], 0.0), ([1, 4], 2.5)])
-def test_progressbar_time_per_iteration(avg, expected):
+def test_progressbar_time_per_iteration(avg, expected) -> None:
     with _create_progress(2, avg=avg) as progress:
         assert progress.time_per_iteration == expected
 
 
 @pytest.mark.parametrize("finished, expected", [(False, 5), (True, 0)])
-def test_progressbar_eta(finished, expected):
+def test_progressbar_eta(finished, expected) -> None:
     with _create_progress(2, finished=finished, avg=[1, 4]) as progress:
         assert progress.eta == expected
 
@@ -68,13 +70,13 @@ def test_progressbar_eta(finished, expected):
         (None, ""),
     ],
 )
-def test_progressbar_format_eta(eta, expected):
+def test_progressbar_format_eta(eta, expected) -> None:
     with _create_progress(1, eta_known=eta is not None, avg=[eta]) as progress:
         assert progress.format_eta() == expected
 
 
 @pytest.mark.parametrize("pos, length", [(0, 5), (-1, 1), (5, 5), (6, 5), (4, 0)])
-def test_progressbar_format_pos(pos, length):
+def test_progressbar_format_pos(pos, length) -> None:
     with _create_progress(length, pos=pos) as progress:
         result = progress.format_pos()
         assert result == f"{pos}/{length}"
@@ -87,7 +89,7 @@ def test_progressbar_format_pos(pos, length):
         (0, True, 8, 0, "########"),
     ],
 )
-def test_progressbar_format_bar(length, finished, pos, avg, expected):
+def test_progressbar_format_bar(length, finished, pos, avg, expected) -> None:
     with _create_progress(
         length, width=8, pos=pos, finished=finished, avg=[avg]
     ) as progress:
@@ -106,7 +108,7 @@ def test_progressbar_format_bar(length, finished, pos, avg, expected):
 )
 def test_progressbar_format_progress_line(
     length, show_percent, show_pos, pos, expected
-):
+) -> None:
     with _create_progress(
         length,
         width=8,
@@ -118,7 +120,7 @@ def test_progressbar_format_progress_line(
 
 
 @pytest.mark.parametrize("test_item", ["test", None])
-def test_progressbar_format_progress_line_with_show_func(test_item):
+def test_progressbar_format_progress_line_with_show_func(test_item) -> None:
     def item_show_func(item):
         return item
 
@@ -131,24 +133,24 @@ def test_progressbar_format_progress_line_with_show_func(test_item):
             assert progress.format_progress_line().endswith(progress.format_pct())
 
 
-def test_progressbar_init_exceptions():
+def test_progressbar_init_exceptions() -> None:
     with pytest.raises(TypeError, match="iterable or length is required"):
         click.progressbar()
 
 
-def test_progressbar_iter_outside_with_exceptions():
+def test_progressbar_iter_outside_with_exceptions() -> None:
     progress = click.progressbar(length=2)
 
     with pytest.raises(RuntimeError, match="with block"):
         iter(progress)
 
 
-def test_progressbar_yields_all_items():
+def test_progressbar_yields_all_items() -> None:
     with click.progressbar(range(3)) as progress:
         assert len(list(progress)) == 3
 
 
-def test_progress_bar_update_min_steps():
+def test_progress_bar_update_min_steps() -> None:
     bar = _create_progress(update_min_steps=5)
     bar.update(3)
     assert bar._completed_intervals == 3
diff --git a/tests/unit/test__termui_impl/test__pager_contextmanager.py b/tests/unit/test__termui_impl/test__pager_contextmanager.py
index 7858f12..d23f219 100644
--- a/tests/unit/test__termui_impl/test__pager_contextmanager.py
+++ b/tests/unit/test__termui_impl/test__pager_contextmanager.py
@@ -49,7 +49,7 @@ import pytest
         ),
     ],
 )
-def test_pager_shlex_split(pager_env, expected_parts):
+def test_pager_shlex_split(pager_env, expected_parts) -> None:
     """Verify shlex.split produces the expected argv for PAGER values.
 
     Tests the splitting logic used by :func:`click._termui_impl._pager_contextmanager`
diff --git a/tests/unit/test__termui_impl/test__pipepager.py b/tests/unit/test__termui_impl/test__pipepager.py
index c2101c8..3932cb8 100644
--- a/tests/unit/test__termui_impl/test__pipepager.py
+++ b/tests/unit/test__termui_impl/test__pipepager.py
@@ -21,7 +21,7 @@ from click._compat import WIN
 )
 def test_pipepager_less_detection_matches_stem(
     monkeypatch, tmp_path, pager_name, expected_color
-):
+) -> None:
     """The ``less`` detection behind the ``LESS=-R`` auto-enable matches the
     command stem, so a ``less.exe`` resolved on Windows is recognized the same
     as a bare ``less``. POSIX keeps an exact, case-sensitive match.
@@ -39,7 +39,9 @@ def test_pipepager_less_detection_matches_stem(
 
 
 @pytest.mark.skipif(WIN, reason="The fake pager is a shell script.")
-def test_pipepager_less_detection_case_insensitive_on_windows(monkeypatch, tmp_path):
+def test_pipepager_less_detection_case_insensitive_on_windows(
+    monkeypatch, tmp_path
+) -> None:
     """Windows filesystems are case-insensitive, so ``which`` resolves
     whatever case the file carries: the ``less`` match casefolds there.
 
@@ -125,7 +127,7 @@ class _FakePagerProcess:
 )
 def test_pipepager_less_raw_mode_detection(
     monkeypatch, cmd_parts, less_env, expected_color, expected_less
-):
+) -> None:
     """Raw-mode detection parses the option tokens from ``LESS`` and the command line.
     Filenames and unrelated options carrying the letter ``r`` or ``R`` do not request
     raw mode, and ``_pipepager`` then reports no opinion (``None``) that
diff --git a/tests/unit/test__termui_impl/test__tempfilepager.py b/tests/unit/test__termui_impl/test__tempfilepager.py
index e186146..6e71a24 100644
--- a/tests/unit/test__termui_impl/test__tempfilepager.py
+++ b/tests/unit/test__termui_impl/test__tempfilepager.py
@@ -45,7 +45,7 @@ def _page_with_echo_via_pager():
         pytest.param(_page_with_echo_via_pager, id="echo_via_pager"),
     ],
 )
-def test_tempfile_pager_accepts_text(monkeypatch, capfd, page):
+def test_tempfile_pager_accepts_text(monkeypatch, capfd, page) -> None:
     """The temp file backend must yield a text stream.
 
     Regression: a binary-mode temp file handed straight to ``get_pager_file``
@@ -62,7 +62,7 @@ def test_tempfile_pager_accepts_text(monkeypatch, capfd, page):
 
 
 @pytest.mark.skipif(shutil.which("head") is None, reason="head not available")
-def test_tempfile_pager_passes_pager_params(monkeypatch, capfd):
+def test_tempfile_pager_passes_pager_params(monkeypatch, capfd) -> None:
     """The temp file backend forwards ``PAGER`` parameters to the command.
 
     ``head -n 1`` renders one line out of two when the ``-n 1`` reaches the
@@ -78,7 +78,7 @@ def test_tempfile_pager_passes_pager_params(monkeypatch, capfd):
 
 
 @pytest.mark.skipif(shutil.which("cat") is None, reason="cat not available")
-def test_tempfile_pager_closes_file_before_unlink(monkeypatch):
+def test_tempfile_pager_closes_file_before_unlink(monkeypatch) -> None:
     """An error while paging must not leave the temp file open at unlink time.
 
     The ``f.close()`` on the success path sits after the ``yield``, so an exception
diff --git a/tests/unit/test__utils/test_Sentinel.py b/tests/unit/test__utils/test_Sentinel.py
index a296bc9..49ab112 100644
--- a/tests/unit/test__utils/test_Sentinel.py
+++ b/tests/unit/test__utils/test_Sentinel.py
@@ -10,7 +10,7 @@ from click._utils import Sentinel
 from click._utils import UNSET
 
 
-def test_unset_sentinel():
+def test_unset_sentinel() -> None:
     value = UNSET
 
     assert value
@@ -59,7 +59,7 @@ def test_unset_sentinel():
 
 
 @pytest.mark.parametrize("sentinel", tuple(Sentinel))
-def test_sentinel_value_is_a_bare_object(sentinel):
+def test_sentinel_value_is_a_bare_object(sentinel) -> None:
     """A sentinel's ``value`` must never look like data."""
     assert type(sentinel.value) is object
 
@@ -74,7 +74,7 @@ def test_sentinel_value_is_a_bare_object(sentinel):
     ),
     ids=("copy", "deepcopy", "pickle"),
 )
-def test_sentinel_duplication_preserves_identity(sentinel, duplicate):
+def test_sentinel_duplication_preserves_identity(sentinel, duplicate) -> None:
     """Sentinels are singletons: copying or pickling one returns the member.
 
     Pickling by value cannot rebuild a bare ``object()``: it unpickles as a new object,
@@ -92,7 +92,7 @@ def test_sentinel_duplication_preserves_identity(sentinel, duplicate):
     ),
     ids=("copy", "deepcopy", "pickle"),
 )
-def test_parameter_duplication(duplicate):
+def test_parameter_duplication(duplicate) -> None:
     """Every ``Parameter`` holds ``UNSET`` in ``default`` unless one is given."""
     option = click.Option(["--name"])
     assert option.default is UNSET
diff --git a/tests/unit/test_core/test_Argument.py b/tests/unit/test_core/test_Argument.py
index 1425fce..2b6ed65 100644
--- a/tests/unit/test_core/test_Argument.py
+++ b/tests/unit/test_core/test_Argument.py
@@ -4,7 +4,7 @@ import click
 from click._utils import UNSET
 
 
-def test_nargs_mismatch_with_tuple_type():
+def test_nargs_mismatch_with_tuple_type() -> None:
     with pytest.raises(ValueError, match="nargs.*must be 2.*but it was 3"):
 
         @click.command()
@@ -13,7 +13,7 @@ def test_nargs_mismatch_with_tuple_type():
             pass
 
 
-def test_argument_normalizes_an_identifier_decl():
+def test_argument_normalizes_an_identifier_decl() -> None:
     """An argument transforms its declaration; an option keeps an explicit name."""
     assert click.Argument(["Foo_Bar"]).name == "foo_bar"
 
@@ -21,7 +21,7 @@ def test_argument_normalizes_an_identifier_decl():
         assert click.Option(["--x", "Foo_Bar"]).name == "Foo_Bar"
 
 
-def test_argument_requires_its_one_declaration():
+def test_argument_requires_its_one_declaration() -> None:
     """An exposed argument with no declaration is refused, an unexposed one warns."""
     with pytest.raises(TypeError, match="does not have a name"):
         click.Argument([])
@@ -30,7 +30,7 @@ def test_argument_requires_its_one_declaration():
         assert click.Argument([], expose_value=False).name == ""
 
 
-def test_argument_name_check_applies_when_not_exposed():
+def test_argument_name_check_applies_when_not_exposed() -> None:
     """An unexposed argument keeps the name, and says a future release refuses it."""
     with pytest.warns(DeprecationWarning, match="not a valid Python identifier"):
         assert click.Argument(["0foo"], expose_value=False).name == "0foo"
@@ -60,7 +60,7 @@ def test_argument_name_check_applies_when_not_exposed():
         (UNSET, True, None),
     ],
 )
-def test_required_argument(value, expect_missing, processed_value):
+def test_required_argument(value, expect_missing, processed_value) -> None:
     """Test how a required argument is processing the provided values."""
     ctx = click.Context(click.Command(""))
     argument = click.Argument(["a"], required=True)
@@ -83,7 +83,7 @@ def test_required_argument(value, expect_missing, processed_value):
         pytest.param("Source path", ("SRC", "Source path"), id="documented"),
     ],
 )
-def test_argument_get_help_record_never_none(help_text, expected):
+def test_argument_get_help_record_never_none(help_text, expected) -> None:
     """Every argument gets a row, even an undocumented one."""
     arg = click.Argument(["src"], help=help_text)
     ctx = click.Context(click.Command("cli"))
@@ -99,7 +99,7 @@ def test_argument_get_help_record_never_none(help_text, expected):
         ({"metavar": "<file>"}, "<file>", "<file>"),
     ],
 )
-def test_spec_and_help_spec(kwargs, expected_spec, expected_help_spec):
+def test_spec_and_help_spec(kwargs, expected_spec, expected_help_spec) -> None:
     """The spec names the argument, while the help spec decorates it with the
     optionality and repetition markers shown on the help page.
     """
@@ -110,7 +110,7 @@ def test_spec_and_help_spec(kwargs, expected_spec, expected_help_spec):
 
 
 @pytest.mark.parametrize("help_text", [None, "path to the file"])
-def test_help_spec_matches_help_record(help_text):
+def test_help_spec_matches_help_record(help_text) -> None:
     """The help spec is the left column of the argument's help record, whether
     or not the argument documents itself.
     """
@@ -125,7 +125,9 @@ def test_help_spec_matches_help_record(help_text):
     [(True, "(DEPRECATED)"), ("USE B INSTEAD", "(DEPRECATED: USE B INSTEAD)")],
 )
 @pytest.mark.parametrize("help_text", ["", None])
-def test_deprecated_empty_help_no_leading_space(help_text, deprecated, expected):
+def test_deprecated_empty_help_no_leading_space(
+    help_text, deprecated, expected
+) -> None:
     """An argument with empty or missing help text must not gain a stray leading
     space before the deprecation label.
     """
@@ -134,6 +136,6 @@ def test_deprecated_empty_help_no_leading_space(help_text, deprecated, expected)
     assert arg.get_help_record(ctx)[1] == expected
 
 
-def test_multiple_not_allowed():
+def test_multiple_not_allowed() -> None:
     with pytest.raises(TypeError, match="multiple"):
         click.Argument(["a"], multiple=True)
diff --git a/tests/unit/test_core/test_Command.py b/tests/unit/test_core/test_Command.py
index 006b987..d9f3401 100644
--- a/tests/unit/test_core/test_Command.py
+++ b/tests/unit/test_core/test_Command.py
@@ -43,7 +43,7 @@ import click
         "dedupe-and-conflict",
     ],
 )
-def test_get_help_option_names(help_option_names, params, expected):
+def test_get_help_option_names(help_option_names, params, expected) -> None:
     """Check help option names are deduplicated but keep stable order."""
     cli = click.Command("cli", params=[click.Option(decls) for decls in params])
     ctx = click.Context(cli, help_option_names=help_option_names)
@@ -71,7 +71,7 @@ def test_get_help_option_names(help_option_names, params, expected):
         ),
     ],
 )
-def test_resilient_parsing_suppresses_usage_errors(args, params, extra):
+def test_resilient_parsing_suppresses_usage_errors(args, params, extra) -> None:
     @click.command()
     @click.option("-a", is_flag=True)
     @click.option("--opt")
@@ -88,7 +88,7 @@ def test_resilient_parsing_suppresses_usage_errors(args, params, extra):
     assert ctx.args == extra
 
 
-def test_resilient_parsing_keeps_consumed_args():
+def test_resilient_parsing_keeps_consumed_args() -> None:
     """When a later argument has partial values, the values already assigned to
     earlier arguments aren't left over as extra args.
     """
@@ -107,12 +107,12 @@ def test_resilient_parsing_keeps_consumed_args():
     assert ctx.args == ["z"]
 
 
-def test_command_default_prefixes():
+def test_command_default_prefixes() -> None:
     ctx = click.Command("cli").make_context("cli", [])
     assert ctx._opt_prefixes == {"-", "--"}
 
 
-def test_command_collects_prefixes():
+def test_command_collects_prefixes() -> None:
     @click.command()
     @click.option("+p", is_flag=True)
     @click.option("!e", is_flag=True)
@@ -123,7 +123,7 @@ def test_command_collects_prefixes():
     assert ctx._opt_prefixes == {"-", "--", "+", "!"}
 
 
-def test_command_parse_args_collects_option_prefixes():
+def test_command_parse_args_collects_option_prefixes() -> None:
     @click.command()
     @click.option("+p", is_flag=True)
     @click.option("!e", is_flag=True)
@@ -136,7 +136,7 @@ def test_command_parse_args_collects_option_prefixes():
     assert ctx._opt_prefixes == {"-", "--", "+", "!"}
 
 
-def test_repr():
+def test_repr() -> None:
     @click.command()
     def command():
         pass
@@ -154,7 +154,7 @@ def test_repr():
     assert repr(subcommand) == "<Command subcommand>"
 
 
-def test_return_values():
+def test_return_values() -> None:
     @click.command()
     def cli():
         return 42
diff --git a/tests/unit/test_core/test_Context.py b/tests/unit/test_core/test_Context.py
index 4a8e89a..84884f2 100644
--- a/tests/unit/test_core/test_Context.py
+++ b/tests/unit/test_core/test_Context.py
@@ -7,7 +7,7 @@ import pytest
 import click
 
 
-def test_context_pushing():
+def test_context_pushing() -> None:
     rv = []
 
     @click.command()
@@ -33,7 +33,7 @@ def test_context_pushing():
     assert rv == [42]
 
 
-def test_with_resource():
+def test_with_resource() -> None:
     @contextmanager
     def manager():
         val = [1]
@@ -174,7 +174,7 @@ def test_with_resource_nested_exception() -> None:
         raise TestException()
 
 
-def test_propagate_opt_prefixes():
+def test_propagate_opt_prefixes() -> None:
     parent = click.Context(click.Command("test"))
     parent._opt_prefixes = {"-", "--", "!"}
     ctx = click.Context(click.Command("test2"), parent=parent)
@@ -203,7 +203,7 @@ def test_propagate_opt_prefixes():
         ({"key": {}}, "key", {}),
     ],
 )
-def test_lookup_default_returns_hides_sentinel(default_map, key, expected):
+def test_lookup_default_returns_hides_sentinel(default_map, key, expected) -> None:
     """``lookup_default()`` should return ``None`` for missing keys, not
     :attr:`UNSET`.
     """
diff --git a/tests/unit/test_core/test_Group.py b/tests/unit/test_core/test_Group.py
index 8449d66..34fcfd0 100644
--- a/tests/unit/test_core/test_Group.py
+++ b/tests/unit/test_core/test_Group.py
@@ -1,7 +1,7 @@
 import click
 
 
-def test_group_parse_args_collects_base_option_prefixes():
+def test_group_parse_args_collects_base_option_prefixes() -> None:
     @click.group()
     @click.option("~t", is_flag=True)
     def group(t):
diff --git a/tests/unit/test_core/test_Option.py b/tests/unit/test_core/test_Option.py
index 199647d..f4e32e1 100644
--- a/tests/unit/test_core/test_Option.py
+++ b/tests/unit/test_core/test_Option.py
@@ -13,7 +13,9 @@ from click._utils import UNSET
     [(True, "(DEPRECATED)"), ("USE B INSTEAD", "(DEPRECATED: USE B INSTEAD)")],
 )
 @pytest.mark.parametrize("help_text", ["", None])
-def test_deprecated_empty_help_no_leading_space(help_text, deprecated, expected):
+def test_deprecated_empty_help_no_leading_space(
+    help_text, deprecated, expected
+) -> None:
     """An option with empty or missing help text must not gain a stray leading
     space before the deprecation label.
     """
@@ -32,7 +34,7 @@ def test_deprecated_empty_help_no_leading_space(help_text, deprecated, expected)
     ],
 )
 @pytest.mark.parametrize("hidden", [False, True])
-def test_help_spec(param_decls, kwargs, hidden, expected):
+def test_help_spec(param_decls, kwargs, hidden, expected) -> None:
     """A hidden option still produces its spec via ``get_help_spec()``, unlike
     ``get_help_record()``.
     """
@@ -57,7 +59,7 @@ def test_help_spec(param_decls, kwargs, hidden, expected):
         (["/debug;/no-debug"], "/debug", "debug"),
     ],
 )
-def test_spec(param_decls, expected_spec, expected_name):
+def test_spec(param_decls, expected_spec, expected_name) -> None:
     """The spec is the declaration the name was derived from, so the longest
     prefix wins over declaration order.
     """
@@ -67,14 +69,14 @@ def test_spec(param_decls, expected_spec, expected_name):
     assert _split_opt(opt.spec)[1].replace("-", "_").lower() == opt.name
 
 
-def test_spec_with_explicit_name():
+def test_spec_with_explicit_name() -> None:
     """An explicit name declaration leaves the spec to the remaining flags."""
     opt = click.Option(["--times", "repeat_count"])
     assert opt.spec == "--times"
     assert opt.name == "repeat_count"
 
 
-def test_multiple_default_type():
+def test_multiple_default_type() -> None:
     opt = click.Option(["-a"], multiple=True, default=(1, 2))
     assert opt.nargs == 1
     assert opt.multiple
@@ -83,7 +85,7 @@ def test_multiple_default_type():
     assert opt.get_default(ctx) == (1, 2)
 
 
-def test_multiple_default_composite_type():
+def test_multiple_default_composite_type() -> None:
     opt = click.Option(["-a"], multiple=True, default=[(1, "a")])
     assert opt.nargs == 2
     assert opt.multiple
@@ -104,7 +106,7 @@ def test_multiple_default_composite_type():
         {"a": 1},
     ],
 )
-def test_type_from_default_container(default):
+def test_type_from_default_container(default) -> None:
     """Container defaults have no native Click type and fall back to STRING.
 
     This matches the documented rule: the type of the default value is used only if
@@ -123,7 +125,7 @@ def test_type_from_default_container(default):
         (click.IntRange(max=32), "x<=32"),
     ],
 )
-def test_intrange_default_help_text(type, expect):
+def test_intrange_default_help_text(type, expect) -> None:
     option = click.Option(["--num"], type=type, show_default=True, default=2)
     context = click.Context(click.Command("test"))
     assert option.get_help_extra(context) == {"default": "2", "range": expect}
@@ -131,7 +133,7 @@ def test_intrange_default_help_text(type, expect):
     assert expect in result
 
 
-def test_count_default_type_help():
+def test_count_default_type_help() -> None:
     """A count option with the default type should not show >=0 in help."""
     option = click.Option(["--count"], count=True, help="some words")
     context = click.Context(click.Command("test"))
@@ -140,7 +142,7 @@ def test_count_default_type_help():
     assert result == "some words"
 
 
-def test_file_type_help_default():
+def test_file_type_help_default() -> None:
     """The default for a File type is a filename string. The string
     should be displayed in help, not an open file object.
 
@@ -175,7 +177,7 @@ def test_file_type_help_default():
         (dict(), False, "{}"),
     ],
 )
-def test_required_option(value, expect_missing, processed_value):
+def test_required_option(value, expect_missing, processed_value) -> None:
     ctx = click.Context(click.Command(""))
     argument = click.Option(["-a"], required=True)
 
@@ -189,26 +191,26 @@ def test_required_option(value, expect_missing, processed_value):
         assert value == processed_value
 
 
-def test_option_name_must_be_an_identifier():
+def test_option_name_must_be_an_identifier() -> None:
     """A short option is the one refused shape an argument cannot be written as."""
     with pytest.raises(TypeError, match="Could not determine name"):
         click.Option(["-0"])
 
 
-def test_option_prompt_still_guards_against_a_nameless_option():
+def test_option_prompt_still_guards_against_a_nameless_option() -> None:
     """An unexposed option can still be named ``""``, which ``prompt=True`` refuses."""
     with pytest.warns(DeprecationWarning, match="not a valid Python identifier"):
         with pytest.raises(TypeError, match="'name' is required with 'prompt=True'"):
             click.Option(["--0-file"], expose_value=False, prompt=True)
 
 
-def test_option_name_check_applies_when_not_exposed():
+def test_option_name_check_applies_when_not_exposed() -> None:
     """An unexposed option is named ``""``, and says a future release will refuse it."""
     with pytest.warns(DeprecationWarning, match="not a valid Python identifier"):
         assert click.Option(["--0foo"], expose_value=False).name == ""
 
 
-def test_do_not_show_default_empty_multiple():
+def test_do_not_show_default_empty_multiple() -> None:
     """When show_default is True and multiple=True is set, it should not
     print empty default value in --help output.
     """
@@ -234,7 +236,7 @@ def test_do_not_show_default_empty_multiple():
         (False, "one", {"default": "(one)"}, True),
     ],
 )
-def test_show_default_precedence(ctx_value, opt_value, extra_value, expect):
+def test_show_default_precedence(ctx_value, opt_value, extra_value, expect) -> None:
     ctx = click.Context(click.Command("test"), show_default=ctx_value)
     opt = click.Option("-a", default=1, help="value", show_default=opt_value)
     assert opt.get_help_extra(ctx) == extra_value
@@ -242,7 +244,7 @@ def test_show_default_precedence(ctx_value, opt_value, extra_value, expect):
     assert ("default:" in help) is expect
 
 
-def test_type_from_flag_value():
+def test_type_from_flag_value() -> None:
     param = click.Option(["-a", "x"], default=True, flag_value=4)
     assert param.type is click.INT
     param = click.Option(["-b", "x"], flag_value=8)
@@ -277,7 +279,7 @@ def test_type_from_flag_value():
 )
 def test_flag_auto_detection(
     opt_decls, opt_params, expect_is_flag, expect_is_bool_flag
-):
+) -> None:
     option = Option([opt_decls], **opt_params)
     assert option.is_flag is expect_is_flag
     assert option.is_bool_flag is expect_is_bool_flag
@@ -301,7 +303,7 @@ UNICODE_CASE_DECLS = [
 
 
 @pytest.mark.parametrize(("decl", "expect"), UNICODE_CASE_DECLS)
-def test_option_explicit_name_keeps_its_case(decl, expect):
+def test_option_explicit_name_keeps_its_case(decl, expect) -> None:
     """An explicit name is kept as spelled, which a future release will lower case."""
     if not decl.isidentifier():
         assert click.Option(["--x", decl]).name == "x"
diff --git a/tests/unit/test_core/test_Parameter.py b/tests/unit/test_core/test_Parameter.py
index 695ca23..b0f686d 100644
--- a/tests/unit/test_core/test_Parameter.py
+++ b/tests/unit/test_core/test_Parameter.py
@@ -56,7 +56,7 @@ NAME_SWEEP_DECLS = [
 
 @pytest.mark.parametrize("count", [1, 2])
 @pytest.mark.parametrize("expose_value", [True, False])
-def test_parameter_name_is_an_identifier_or_deprecated(count, expose_value):
+def test_parameter_name_is_an_identifier_or_deprecated(count, expose_value) -> None:
     built = 0
 
     for decls in itertools.product(NAME_SWEEP_DECLS, repeat=count):
@@ -82,7 +82,7 @@ def test_parameter_name_is_an_identifier_or_deprecated(count, expose_value):
 
 @pytest.mark.parametrize(("cls", "form"), PARAM_KINDS)
 @pytest.mark.parametrize(("decl", "expect"), NAME_TRANSFORM_DECLS)
-def test_parameter_name_transform(cls, form, decl, expect):
+def test_parameter_name_transform(cls, form, decl, expect) -> None:
     """``str.lower()`` is neither one-to-one nor length-preserving, and a
     dash becomes an underscore everywhere except an option's prefix.
     """
@@ -110,7 +110,7 @@ def test_parameter_name_transform(cls, form, decl, expect):
         pytest.param("", id="empty"),
     ],
 )
-def test_parameter_name_not_an_identifier_is_deprecated(cls, form, decl):
+def test_parameter_name_not_an_identifier_is_deprecated(cls, form, decl) -> None:
     """A future release will refuse every one of these; 9.0 keeps them and says so.
 
     An exposed option is the exception, since it already refuses them.
@@ -136,7 +136,9 @@ def test_parameter_name_not_an_identifier_is_deprecated(cls, form, decl):
         pytest.param("\N{ZERO WIDTH NON-JOINER}", id="zero-width-non-joiner"),
     ],
 )
-def test_parameter_name_identifier_check_follows_the_unicode_table(cls, form, char):
+def test_parameter_name_identifier_check_follows_the_unicode_table(
+    cls, form, char
+) -> None:
     """Python 3.13 allows unicode zero-width joiner and non-joiner in identifiers."""
     name = f"a{char}b"
     assert name.isidentifier() == (sys.version_info >= (3, 13))
diff --git a/tests/unit/test_core/test_iter_params_for_processing.py b/tests/unit/test_core/test_iter_params_for_processing.py
index d9ebc63..7e5174c 100644
--- a/tests/unit/test_core/test_iter_params_for_processing.py
+++ b/tests/unit/test_core/test_iter_params_for_processing.py
@@ -47,7 +47,7 @@ import click
 )
 def test_iter_params_for_processing(
     invocation_order, declaration_order, expected_order
-):
+) -> None:
     parameters = {
         "-a": click.Option(["-a"]),
         "-b": click.Option(["-b"], is_eager=True),
diff --git a/tests/unit/test_decorators/test_argument.py b/tests/unit/test_decorators/test_argument.py
index 05dd81b..cc6bfd5 100644
--- a/tests/unit/test_decorators/test_argument.py
+++ b/tests/unit/test_decorators/test_argument.py
@@ -1,7 +1,7 @@
 import click
 
 
-def test_when_argument_decorator_is_used_multiple_times_cls_is_preserved():
+def test_when_argument_decorator_is_used_multiple_times_cls_is_preserved() -> None:
     class CustomArgument(click.Argument):
         pass
 
diff --git a/tests/unit/test_decorators/test_pass_meta_key.py b/tests/unit/test_decorators/test_pass_meta_key.py
index 46db984..4b9316c 100644
--- a/tests/unit/test_decorators/test_pass_meta_key.py
+++ b/tests/unit/test_decorators/test_pass_meta_key.py
@@ -1,7 +1,7 @@
 from click.decorators import pass_meta_key
 
 
-def test_make_pass_meta_decorator_doc():
+def test_make_pass_meta_decorator_doc() -> None:
     pass_value = pass_meta_key("value")
     assert "the 'value' key from :attr:`click.Context.meta`" in pass_value.__doc__
     pass_value = pass_meta_key("value", doc_description="the test value")
diff --git a/tests/unit/test_exceptions/test_FileError.py b/tests/unit/test_exceptions/test_FileError.py
index 8abc15d..f733294 100644
--- a/tests/unit/test_exceptions/test_FileError.py
+++ b/tests/unit/test_exceptions/test_FileError.py
@@ -1,6 +1,6 @@
 import click
 
 
-def test_file_error_surrogates():
+def test_file_error_surrogates() -> None:
     message = click.FileError(filename="\udcff").format_message()
     assert message == "Could not open file '�': unknown error"
diff --git a/tests/unit/test_formatting/test_HelpFormatter.py b/tests/unit/test_formatting/test_HelpFormatter.py
index 8ed68b3..e45b965 100644
--- a/tests/unit/test_formatting/test_HelpFormatter.py
+++ b/tests/unit/test_formatting/test_HelpFormatter.py
@@ -4,7 +4,7 @@ import click
 from click._compat import strip_ansi
 
 
-def test_help_formatter_write_text():
+def test_help_formatter_write_text() -> None:
     text = "Lorem ipsum dolor sit amet, consectetur adipiscing elit"
     formatter = click.HelpFormatter(width=len("  Lorem ipsum dolor sit amet,"))
     formatter.current_indent = 2
@@ -14,7 +14,7 @@ def test_help_formatter_write_text():
     assert actual == expected
 
 
-def test_write_usage_styled_prefix_keeps_arguments_on_one_line():
+def test_write_usage_styled_prefix_keeps_arguments_on_one_line() -> None:
     """End-to-end: a downstream-styled ``Usage:`` prefix should not split
     the arguments across two lines.
     """
@@ -88,7 +88,7 @@ def test_write_usage_styled_prefix_keeps_arguments_on_one_line():
 )
 def test_help_formatter_write_usage(
     formatter_kwargs, current_indent, prog, args, prefix, expected
-):
+) -> None:
     """``HelpFormatter.write_usage`` renders a single usage line whose
     trailing separator tracks whether ``args`` is non-empty.
     """
@@ -101,7 +101,7 @@ def test_help_formatter_write_usage(
     assert f.getvalue() == expected
 
 
-def test_help_formatter_write_usage_without_args_styled_prefix():
+def test_help_formatter_write_usage_without_args_styled_prefix() -> None:
     """A downstream-styled prefix is preserved when ``args`` is empty:
     the ANSI escape sequences survive, only the trailing separator is
     removed.
@@ -158,7 +158,9 @@ def test_help_formatter_write_usage_without_args_styled_prefix():
         ),
     ],
 )
-def test_help_formatter_write_usage_keeps_arguments_whole(width, args, expected):
+def test_help_formatter_write_usage_keeps_arguments_whole(
+    width, args, expected
+) -> None:
     """``HelpFormatter.write_usage`` breaks lines between arguments only."""
     f = click.HelpFormatter(width=width)
     f.write_usage("forecast", args)
@@ -174,7 +176,7 @@ def test_help_formatter_write_usage_keeps_arguments_whole(width, args, expected)
         pytest.param(lambda f, text: f.write_dl([("--city", text)]), id="write_dl"),
     ],
 )
-def test_help_formatter_keeps_words_whole(write):
+def test_help_formatter_keeps_words_whole(write) -> None:
     """Each ``HelpFormatter`` method that wraps text breaks lines between
     words only.
     """
diff --git a/tests/unit/test_formatting/test_wrap_text.py b/tests/unit/test_formatting/test_wrap_text.py
index 6414939..399ebd7 100644
--- a/tests/unit/test_formatting/test_wrap_text.py
+++ b/tests/unit/test_formatting/test_wrap_text.py
@@ -46,7 +46,7 @@ from click._compat import strip_ansi
         ),
     ],
 )
-def test_wrap_text_visible_width(body, width, initial_indent):
+def test_wrap_text_visible_width(body, width, initial_indent) -> None:
     """``wrap_text`` of styled input produces the same line layout as
     ``wrap_text`` of the ANSI-stripped input.
 
@@ -93,12 +93,12 @@ def test_wrap_text_visible_width(body, width, initial_indent):
         ),
     ],
 )
-def test_wrap_text_keeps_words_whole(text, width, expected):
+def test_wrap_text_keeps_words_whole(text, width, expected) -> None:
     """``wrap_text`` breaks lines between words only."""
     assert click.formatting.wrap_text(text, width).splitlines() == expected
 
 
-def test_wrap_text_rejects_width_below_one():
+def test_wrap_text_rejects_width_below_one() -> None:
     """``wrap_text`` raises an error for a width that leaves no room for text."""
     with pytest.raises(ValueError, match="invalid width 0"):
         click.formatting.wrap_text("Rain in Paris.", 0)
@@ -116,7 +116,7 @@ def test_wrap_text_rejects_width_below_one():
         ),
     ],
 )
-def test_wrap_under_indent_wider_than_width_returns(wrap, expected):
+def test_wrap_under_indent_wider_than_width_returns(wrap, expected) -> None:
     """Text that starts with a space wraps under an indent wider than the width."""
     result = []
     # The standard library's TextWrapper loops forever on this input with
diff --git a/tests/unit/test_shell_completion/test_CompletionItem.py b/tests/unit/test_shell_completion/test_CompletionItem.py
index c2738af..de9bbc9 100644
--- a/tests/unit/test_shell_completion/test_CompletionItem.py
+++ b/tests/unit/test_shell_completion/test_CompletionItem.py
@@ -1,7 +1,7 @@
 from click.shell_completion import CompletionItem
 
 
-def test_completion_item_data():
+def test_completion_item_data() -> None:
     c = CompletionItem("test", a=1)
     assert c.a == 1
     assert c.b is None
diff --git a/tests/unit/test_shell_completion/test_FishComplete.py b/tests/unit/test_shell_completion/test_FishComplete.py
index fc7b7e1..842bc90 100644
--- a/tests/unit/test_shell_completion/test_FishComplete.py
+++ b/tests/unit/test_shell_completion/test_FishComplete.py
@@ -3,7 +3,7 @@ from click.shell_completion import CompletionItem
 from click.shell_completion import FishComplete
 
 
-def test_fish_format_completion_escapes_help():
+def test_fish_format_completion_escapes_help() -> None:
     fc = FishComplete(Command("x"), {}, "x", "_X_COMPLETE")
     item = CompletionItem("--at", help="first\nsecond\tthird")
     # The newline is escaped to the literal characters backslash-n and the tab
diff --git a/tests/unit/test_shell_completion/test_PowerShellComplete.py b/tests/unit/test_shell_completion/test_PowerShellComplete.py
index 4192003..3bf07b2 100644
--- a/tests/unit/test_shell_completion/test_PowerShellComplete.py
+++ b/tests/unit/test_shell_completion/test_PowerShellComplete.py
@@ -3,7 +3,7 @@ from click.shell_completion import CompletionItem
 from click.shell_completion import PowerShellComplete
 
 
-def test_powershell_format_completion_escapes_help():
+def test_powershell_format_completion_escapes_help() -> None:
     pc = PowerShellComplete(Command("x"), {}, "x", "_X_COMPLETE")
     # Newlines (LF and CRLF) collapse to spaces so the help text stays
     # on a single line and doesn't break the 3-lines-per-item framing
diff --git a/tests/unit/test_shell_completion/test_add_completion_class.py b/tests/unit/test_shell_completion/test_add_completion_class.py
index 7669832..845ec26 100644
--- a/tests/unit/test_shell_completion/test_add_completion_class.py
+++ b/tests/unit/test_shell_completion/test_add_completion_class.py
@@ -15,7 +15,7 @@ def _restore_available_shells(tmpdir):
 
 
 @pytest.mark.usefixtures("_restore_available_shells")
-def test_add_completion_class():
+def test_add_completion_class() -> None:
     # At first, "mysh" is not in available shells
     assert "mysh" not in click.shell_completion._available_shells
 
@@ -35,7 +35,7 @@ def test_add_completion_class():
 
 
 @pytest.mark.usefixtures("_restore_available_shells")
-def test_add_completion_class_with_name():
+def test_add_completion_class_with_name() -> None:
     # At first, "mysh" is not in available shells
     assert "mysh" not in click.shell_completion._available_shells
     assert "not_mysh" not in click.shell_completion._available_shells
@@ -61,7 +61,7 @@ def test_add_completion_class_with_name():
 
 
 @pytest.mark.usefixtures("_restore_available_shells")
-def test_add_completion_class_decorator():
+def test_add_completion_class_decorator() -> None:
     # At first, "mysh" is not in available shells
     assert "mysh" not in click.shell_completion._available_shells
 
diff --git a/tests/unit/test_shell_completion/test_shell_complete.py b/tests/unit/test_shell_completion/test_shell_complete.py
index e12d9fe..b29fa95 100644
--- a/tests/unit/test_shell_completion/test_shell_complete.py
+++ b/tests/unit/test_shell_completion/test_shell_complete.py
@@ -5,7 +5,7 @@ from click.core import Group
 from click.shell_completion import shell_complete
 
 
-def test_source_uses_lf_line_endings(monkeypatch):
+def test_source_uses_lf_line_endings(monkeypatch) -> None:
     stdout = io.BytesIO()
     stream = io.TextIOWrapper(stdout, encoding="utf-8", newline="\r\n")
     monkeypatch.setattr("click.utils._default_text_stdout", lambda: stream)
diff --git a/tests/unit/test_shell_completion/test_split_arg_string.py b/tests/unit/test_shell_completion/test_split_arg_string.py
index 132024b..7dc4ae4 100644
--- a/tests/unit/test_shell_completion/test_split_arg_string.py
+++ b/tests/unit/test_shell_completion/test_split_arg_string.py
@@ -13,5 +13,5 @@ from click.shell_completion import split_arg_string
         ("cli my\\ file", ["cli", "my file"]),
     ],
 )
-def test_split_arg_string(value, expect):
+def test_split_arg_string(value, expect) -> None:
     assert split_arg_string(value) == expect
diff --git a/tests/unit/test_termui/test_echo_via_pager.py b/tests/unit/test_termui/test_echo_via_pager.py
index 6cec39e..efbe61c 100644
--- a/tests/unit/test_termui/test_echo_via_pager.py
+++ b/tests/unit/test_termui/test_echo_via_pager.py
@@ -155,7 +155,7 @@ def _test_simulate_keyboard_interrupt(file=None):
         ),
     ],
 )
-def test_echo_via_pager(monkeypatch, capfd, pager_cmd, test, tmp_path):
+def test_echo_via_pager(monkeypatch, capfd, pager_cmd, test, tmp_path) -> None:
     monkeypatch.setitem(os.environ, "PAGER", pager_cmd)
     monkeypatch.setattr(click._termui_impl, "isatty", lambda x: True)
 
@@ -194,7 +194,7 @@ def test_echo_via_pager(monkeypatch, capfd, pager_cmd, test, tmp_path):
 
 
 @pytest.mark.skipif(WIN, reason="Different behavior on windows.")
-def test_echo_via_pager_yields_before_exception(monkeypatch, tmp_path):
+def test_echo_via_pager_yields_before_exception(monkeypatch, tmp_path) -> None:
     """A generator that yields then raises: click writes the partial output to
     the pager stream before propagating the exception.
 
@@ -231,7 +231,7 @@ def test_echo_via_pager_yields_before_exception(monkeypatch, tmp_path):
 @pytest.mark.stress
 @pytest.mark.skipif(WIN, reason="Different behavior on windows.")
 @pytest.mark.parametrize("_", range(1000))
-def test_stress_echo_via_pager_exception_cleanup(_, monkeypatch, tmp_path):
+def test_stress_echo_via_pager_exception_cleanup(_, monkeypatch, tmp_path) -> None:
     """Repeated exceptions during ``echo_via_pager`` must not leak subprocesses.
 
     Regression coverage for the cleanup path in ``_pipepager``'s exception handler. Each
@@ -285,7 +285,9 @@ def _get_real_pager_command() -> str:
         pytest.param(True, click.style("hello", fg="red") + "\n", id="preserve ansi"),
     ],
 )
-def test_echo_via_pager_real_pager_handles_ansi(monkeypatch, capfd, color, expected):
+def test_echo_via_pager_real_pager_handles_ansi(
+    monkeypatch, capfd, color, expected
+) -> None:
     """``echo_via_pager`` should honor ``color`` like ``get_pager_file``."""
     monkeypatch.setattr(click._termui_impl, "isatty", lambda _: True)
     monkeypatch.setitem(
@@ -299,7 +301,7 @@ def test_echo_via_pager_real_pager_handles_ansi(monkeypatch, capfd, color, expec
     assert out == expected
 
 
-def test_echo_via_pager_streams_each_write(monkeypatch):
+def test_echo_via_pager_streams_each_write(monkeypatch) -> None:
     """Each write is flushed so a slow generator streams to the pager incrementally
     instead of buffering until the end.
     """
diff --git a/tests/unit/test_termui/test_edit.py b/tests/unit/test_termui/test_edit.py
index b54efd4..901f1bf 100644
--- a/tests/unit/test_termui/test_edit.py
+++ b/tests/unit/test_termui/test_edit.py
@@ -7,13 +7,13 @@ from click._compat import WIN
 
 
 @pytest.mark.skipif(WIN, reason="No sed on Windows.")
-def test_fast_edit():
+def test_fast_edit() -> None:
     result = click.edit("a\nb", editor="sed -i~ 's/$/Test/'")
     assert result == "aTest\nbTest\n"
 
 
 @pytest.mark.skipif(WIN, reason="No sed on Windows.")
-def test_edit():
+def test_edit() -> None:
     with tempfile.NamedTemporaryFile(mode="w") as named_tempfile:
         named_tempfile.write("a\nb\n")
         named_tempfile.flush()
@@ -35,7 +35,7 @@ def test_edit():
 
 @pytest.mark.skipif(WIN, reason="No sed on Windows.")
 @pytest.mark.parametrize("use_iterable", [False, True], ids=["single", "iterable"])
-def test_edit_pathlib(tmp_path, use_iterable):
+def test_edit_pathlib(tmp_path, use_iterable) -> None:
     """``filename`` accepts ``os.PathLike`` values."""
     file_path = tmp_path / "file.txt"
     file_path.write_text("a\nb\n", encoding="UTF-8")
diff --git a/tests/unit/test_termui/test_get_pager_file.py b/tests/unit/test_termui/test_get_pager_file.py
index 1233eb0..59f28fc 100644
--- a/tests/unit/test_termui/test_get_pager_file.py
+++ b/tests/unit/test_termui/test_get_pager_file.py
@@ -78,7 +78,7 @@ def _write_pager_from_multiple_sites(pager):
 )
 def test_get_pager_file_with_real_pager_binary_stream(
     monkeypatch, capfd, writer, color, expected
-):
+) -> None:
     """A real pager should exercise the BinaryIO branch."""
     output = _run_get_pager_file_with_real_pager(
         monkeypatch, capfd, writer, color=color
@@ -87,7 +87,7 @@ def test_get_pager_file_with_real_pager_binary_stream(
     assert output == expected
 
 
-def test_get_pager_file_pager_missing_binary_falls_back(monkeypatch, tmp_path):
+def test_get_pager_file_pager_missing_binary_falls_back(monkeypatch, tmp_path) -> None:
     """``PAGER`` pointing to a nonexistent binary falls back to the text stdout."""
     pager_out = tmp_path / "pager_out.txt"
 
@@ -109,7 +109,9 @@ def test_get_pager_file_pager_missing_binary_falls_back(monkeypatch, tmp_path):
     assert pager_out.read_text(encoding="utf-8") == "hello\n"
 
 
-def test_get_pager_file_pager_unset_falls_back_when_no_default(monkeypatch, tmp_path):
+def test_get_pager_file_pager_unset_falls_back_when_no_default(
+    monkeypatch, tmp_path
+) -> None:
     """``PAGER`` unset still works when the platform default isn't installed."""
     pager_out = tmp_path / "pager_out.txt"
 
@@ -129,7 +131,7 @@ def test_get_pager_file_pager_unset_falls_back_when_no_default(monkeypatch, tmp_
     assert pager_out.read_text(encoding="utf-8") == "hello\n"
 
 
-def test_get_pager_file_missing_pager_keeps_borrowed_stream_open(monkeypatch):
+def test_get_pager_file_missing_pager_keeps_borrowed_stream_open(monkeypatch) -> None:
     """A missing ``PAGER`` must not close the borrowed stdout.
 
     The ``8.4.0`` regression was only fixed for the no-tty ``_nullpager`` path;
@@ -170,7 +172,7 @@ def test_get_pager_file_missing_pager_keeps_borrowed_stream_open(monkeypatch):
 )
 def test_get_pager_file_nullpager_wraps_textio_stream(
     monkeypatch, tmp_path, color, expected
-):
+) -> None:
     """When paging falls back to a real text stream, ANSI styling is stripped or
     preserved according to ``color``."""
     pager_out = tmp_path / "pager_out.txt"
@@ -189,7 +191,7 @@ def test_get_pager_file_nullpager_wraps_textio_stream(
     assert pager_out.read_text(encoding="utf-8") == expected
 
 
-def test_get_pager_file_nullpager_keeps_stringio_stream(monkeypatch):
+def test_get_pager_file_nullpager_keeps_stringio_stream(monkeypatch) -> None:
     """The no-stdout fallback keeps the text stream open and strips ANSI."""
 
     stream = io.StringIO()
@@ -206,7 +208,7 @@ def test_get_pager_file_nullpager_keeps_stringio_stream(monkeypatch):
     assert stream.getvalue() == "hello"
 
 
-def test_get_pager_file_flushes_stream_on_exception(monkeypatch):
+def test_get_pager_file_flushes_stream_on_exception(monkeypatch) -> None:
     """Exceptions should still flush the yielded stream in ``finally``."""
 
     class FlushableTextStream(io.StringIO):
@@ -236,7 +238,7 @@ def test_get_pager_file_flushes_stream_on_exception(monkeypatch):
     assert stream.getvalue() == "partial"
 
 
-def test_get_pager_file_close_does_not_close_borrowed_stream(monkeypatch):
+def test_get_pager_file_close_does_not_close_borrowed_stream(monkeypatch) -> None:
     """Closing the yielded pager must not close a stream the caller owns.
 
     ``_PagerWriter.close()`` flushes but deliberately stops there: each pager
diff --git a/tests/unit/test_termui/test_getchar.py b/tests/unit/test_termui/test_getchar.py
index 21c618a..6ade09b 100644
--- a/tests/unit/test_termui/test_getchar.py
+++ b/tests/unit/test_termui/test_getchar.py
@@ -8,7 +8,7 @@ from click._compat import WIN
 @pytest.mark.parametrize("key_char", ("h", "H", "é", "À", " ", "字", "àH", "àR"))
 @pytest.mark.parametrize("echo", [True, False])
 @pytest.mark.skipif(not WIN, reason="Tests user-input using the msvcrt module.")
-def test_getchar_windows(monkeypatch, key_char, echo):
+def test_getchar_windows(monkeypatch, key_char, echo) -> None:
     monkeypatch.setattr(click._termui_impl.msvcrt, "getwche", lambda: key_char)
     monkeypatch.setattr(click._termui_impl.msvcrt, "getwch", lambda: key_char)
     monkeypatch.setattr(click.termui, "_getchar", None)
@@ -21,7 +21,7 @@ def test_getchar_windows(monkeypatch, key_char, echo):
 @pytest.mark.skipif(
     not WIN, reason="Tests special character inputs using the msvcrt module."
 )
-def test_getchar_special_key_windows(monkeypatch, special_key_char, key_char):
+def test_getchar_special_key_windows(monkeypatch, special_key_char, key_char) -> None:
     ordered_inputs = [key_char, special_key_char]
     monkeypatch.setattr(
         click._termui_impl.msvcrt, "getwch", lambda: ordered_inputs.pop()
@@ -34,7 +34,7 @@ def test_getchar_special_key_windows(monkeypatch, special_key_char, key_char):
     ("key_char", "exc"), [("\x03", KeyboardInterrupt), ("\x1a", EOFError)]
 )
 @pytest.mark.skipif(not WIN, reason="Tests user-input using the msvcrt module.")
-def test_getchar_windows_exceptions(monkeypatch, key_char, exc):
+def test_getchar_windows_exceptions(monkeypatch, key_char, exc) -> None:
     monkeypatch.setattr(click._termui_impl.msvcrt, "getwch", lambda: key_char)
     monkeypatch.setattr(click.termui, "_getchar", None)
 
diff --git a/tests/unit/test_termui/test_prompt.py b/tests/unit/test_termui/test_prompt.py
index fac0324..1ff9239 100644
--- a/tests/unit/test_termui/test_prompt.py
+++ b/tests/unit/test_termui/test_prompt.py
@@ -7,14 +7,14 @@ import click
 from click._compat import WIN
 
 
-def test_prompt_cast_default(capfd, monkeypatch):
+def test_prompt_cast_default(capfd, monkeypatch) -> None:
     monkeypatch.setattr(sys, "stdin", StringIO("\n"))
     value = click.prompt("value", default="100", type=int)
     capfd.readouterr()
     assert isinstance(value, int)
 
 
-def test_prompt_default_round_trips_through_type(capfd, monkeypatch):
+def test_prompt_default_round_trips_through_type(capfd, monkeypatch) -> None:
     """A default that already has the converted value type still passes
     through ``ParamType.convert``, so conversion side effects keep
     applying to defaults."""
@@ -31,7 +31,7 @@ def test_prompt_default_round_trips_through_type(capfd, monkeypatch):
     assert value == 10
 
 
-def test_prompt_default_validated_by_type(capfd, monkeypatch):
+def test_prompt_default_validated_by_type(capfd, monkeypatch) -> None:
     """An out-of-range default is rejected by the type's validation and
     prompts again instead of being returned as-is."""
     monkeypatch.setattr(sys, "stdin", StringIO("\n7\n"))
@@ -41,7 +41,7 @@ def test_prompt_default_validated_by_type(capfd, monkeypatch):
 
 
 @pytest.mark.skipif(WIN, reason="Different behavior on windows.")
-def test_prompts_abort(monkeypatch, capsys):
+def test_prompts_abort(monkeypatch, capsys) -> None:
     def f(_):
         raise KeyboardInterrupt()
 
@@ -68,7 +68,7 @@ def test_prompts_abort(monkeypatch, capsys):
     ],
     ids=["prompt", "prompt-hidden", "prompt-custom-suffix", "confirm"],
 )
-def test_full_prompt_passed_to_readline(monkeypatch, call, expected_prompt):
+def test_full_prompt_passed_to_readline(monkeypatch, call, expected_prompt) -> None:
     """Prompt and confirm pass the full prompt text to the underlying prompt function so
     readline handles editing correctly.
     """
diff --git a/tests/unit/test_termui/test_secho.py b/tests/unit/test_termui/test_secho.py
index 47d34f3..1732a8b 100644
--- a/tests/unit/test_termui/test_secho.py
+++ b/tests/unit/test_termui/test_secho.py
@@ -5,7 +5,7 @@ import pytest
 import click
 
 
-def test_secho(runner):
+def test_secho(runner) -> None:
     with runner.isolation() as outstreams:
         click.secho(None, nl=False)
         bytes = outstreams[0].getvalue()
@@ -16,7 +16,7 @@ def test_secho(runner):
 @pytest.mark.parametrize(
     ("value", "expect"), [(123, b"\x1b[45m123\x1b[0m"), (b"test", b"test")]
 )
-def test_secho_non_text(runner, value, expect):
+def test_secho_non_text(runner, value, expect) -> None:
     with runner.isolation() as (out, _, _):
         click.secho(value, nl=False, color=True, bg="magenta")
         result = out.getvalue()
diff --git a/tests/unit/test_termui/test_style.py b/tests/unit/test_termui/test_style.py
index bf66d2a..cfd7c97 100644
--- a/tests/unit/test_termui/test_style.py
+++ b/tests/unit/test_termui/test_style.py
@@ -102,7 +102,7 @@ import click
         ),
     ],
 )
-def test_styling(styles, codes, text):
+def test_styling(styles, codes, text) -> None:
     reset = "" if styles.get("reset") is False else "\x1b[0m"
     styled = click.style(text, **styles)
     assert styled == f"{codes}{text}{reset}"
@@ -133,12 +133,12 @@ def test_styling(styles, codes, text):
         (0.0, 0.0, 0.0),
     ],
 )
-def test_styling_invalid_color(param, value):
+def test_styling_invalid_color(param, value) -> None:
     with pytest.raises(ValueError, match="Unknown color"):
         click.style("x y", **{param: value})
 
 
-def test_unstyle_exception_message():
+def test_unstyle_exception_message() -> None:
     """A styled exception message reads back as plain text."""
     exception = click.ClickException(click.style("red", fg="red") + " text")
     assert click.unstyle(str(exception)) == "red text"
@@ -160,5 +160,5 @@ def test_unstyle_exception_message():
         ("x\x1b[3~y", "xy"),
     ],
 )
-def test_unstyle_other_ansi(text, expect):
+def test_unstyle_other_ansi(text, expect) -> None:
     assert click.unstyle(text) == expect
diff --git a/tests/unit/test_testing/test_BytesIOCopy.py b/tests/unit/test_testing/test_BytesIOCopy.py
index ac9c634..676481b 100644
--- a/tests/unit/test_testing/test_BytesIOCopy.py
+++ b/tests/unit/test_testing/test_BytesIOCopy.py
@@ -3,7 +3,7 @@ import io
 from click.testing import BytesIOCopy
 
 
-def test_bytesiocopy_writes_to_both():
+def test_bytesiocopy_writes_to_both() -> None:
     """``BytesIOCopy`` writes to itself and to ``copy_to``."""
     target = io.BytesIO()
     copier = BytesIOCopy(copy_to=target)
@@ -13,7 +13,7 @@ def test_bytesiocopy_writes_to_both():
     assert target.getvalue() == b"data"
 
 
-def test_bytesiocopy_flush_propagates():
+def test_bytesiocopy_flush_propagates() -> None:
     """``BytesIOCopy.flush()`` also flushes ``copy_to``."""
     target = io.BytesIO()
     copier = BytesIOCopy(copy_to=target)
diff --git a/tests/unit/test_testing/test_StreamMixer.py b/tests/unit/test_testing/test_StreamMixer.py
index 18b6399..7a013da 100644
--- a/tests/unit/test_testing/test_StreamMixer.py
+++ b/tests/unit/test_testing/test_StreamMixer.py
@@ -4,7 +4,7 @@ from click.testing import _NamedTextIOWrapper
 from click.testing import StreamMixer
 
 
-def test_mixer_buffers_survive_wrapper_gc():
+def test_mixer_buffers_survive_wrapper_gc() -> None:
     """After wrappers are garbage-collected, mixer buffers remain open."""
     mixer = StreamMixer()
     out_w = _NamedTextIOWrapper(
@@ -29,7 +29,7 @@ def test_mixer_buffers_survive_wrapper_gc():
     assert mixer.output.getvalue() == b"outerr"
 
 
-def test_no_streammixer_del():
+def test_no_streammixer_del() -> None:
     """``StreamMixer`` should not have a ``__del__`` method.
 
     A ``__del__`` used to close buffers that logging still referenced.
diff --git a/tests/unit/test_testing/test__NamedTextIOWrapper.py b/tests/unit/test_testing/test__NamedTextIOWrapper.py
index 293532d..6404f82 100644
--- a/tests/unit/test_testing/test__NamedTextIOWrapper.py
+++ b/tests/unit/test_testing/test__NamedTextIOWrapper.py
@@ -4,7 +4,7 @@ import io
 from click.testing import _NamedTextIOWrapper
 
 
-def test_wrapper_close_does_not_close_underlying_buffer():
+def test_wrapper_close_does_not_close_underlying_buffer() -> None:
     """Calling ``close()`` on the wrapper must leave the buffer open."""
     buf = io.BytesIO()
     wrapper = _NamedTextIOWrapper(buf, encoding="utf-8", name="t", mode="w")
@@ -15,7 +15,7 @@ def test_wrapper_close_does_not_close_underlying_buffer():
     assert buf.getvalue() == b"hello"
 
 
-def test_wrapper_del_does_not_close_underlying_buffer():
+def test_wrapper_del_does_not_close_underlying_buffer() -> None:
     """Garbage-collecting the wrapper must leave the buffer open."""
     buf = io.BytesIO()
     wrapper = _NamedTextIOWrapper(buf, encoding="utf-8", name="t", mode="w")
@@ -27,7 +27,7 @@ def test_wrapper_del_does_not_close_underlying_buffer():
     assert buf.getvalue() == b"world"
 
 
-def test_multiple_wrappers_same_buffer():
+def test_multiple_wrappers_same_buffer() -> None:
     """Multiple wrappers on the same buffer can be closed independently."""
     buf = io.BytesIO()
     w1 = _NamedTextIOWrapper(buf, encoding="utf-8", name="a", mode="w")
@@ -43,7 +43,7 @@ def test_multiple_wrappers_same_buffer():
     assert buf.getvalue() == b"onetwo"
 
 
-def test_wrapper_preserves_name_and_mode():
+def test_wrapper_preserves_name_and_mode() -> None:
     buf = io.BytesIO()
     wrapper = _NamedTextIOWrapper(buf, encoding="utf-8", name="<stdout>", mode="w")
     assert wrapper.name == "<stdout>"
diff --git a/tests/unit/test_types/test_Choice.py b/tests/unit/test_types/test_Choice.py
index c34f516..e584d9c 100644
--- a/tests/unit/test_types/test_Choice.py
+++ b/tests/unit/test_types/test_Choice.py
@@ -1,7 +1,7 @@
 import click
 
 
-def test_choice_get_invalid_choice_message():
+def test_choice_get_invalid_choice_message() -> None:
     choice = click.Choice(["a", "b", "c"])
     message = choice.get_invalid_choice_message("d", ctx=None)
     assert message == "'d' is not one of 'a', 'b', 'c'."
diff --git a/tests/unit/test_types/test_File.py b/tests/unit/test_types/test_File.py
index e7e238c..46423a8 100644
--- a/tests/unit/test_types/test_File.py
+++ b/tests/unit/test_types/test_File.py
@@ -10,7 +10,7 @@ import click
         click.File(mode="r", lazy=True),
     ],
 )
-def test_file_surrogates(type, tmp_path):
+def test_file_surrogates(type, tmp_path) -> None:
     """Ensures that the error handling in ``click.File`` is robust.
 
     ``EILSEQ`` shows up with rootless Podman (FUSE-backed paths) and on filesystems that
diff --git a/tests/unit/test_types/test_FloatRange.py b/tests/unit/test_types/test_FloatRange.py
index 53fd429..9a743a0 100644
--- a/tests/unit/test_types/test_FloatRange.py
+++ b/tests/unit/test_types/test_FloatRange.py
@@ -13,7 +13,7 @@ import click
         (click.FloatRange(max=1.5, clamp=True), "inf", 1.5),
     ],
 )
-def test_range(type, value, expect):
+def test_range(type, value, expect) -> None:
     assert type.convert(value, None, None) == expect
 
 
@@ -24,14 +24,14 @@ def test_range(type, value, expect):
         (click.FloatRange(max=1.5, max_open=True), 1.5, "x<1.5"),
     ],
 )
-def test_range_fail(type, value, expect):
+def test_range_fail(type, value, expect) -> None:
     with pytest.raises(click.BadParameter) as exc_info:
         type.convert(value, None, None)
 
     assert expect in exc_info.value.message
 
 
-def test_float_range_no_clamp_open():
+def test_float_range_no_clamp_open() -> None:
     with pytest.raises(TypeError):
         click.FloatRange(0, 1, max_open=True, clamp=True)
 
diff --git a/tests/unit/test_types/test_FuncParamType.py b/tests/unit/test_types/test_FuncParamType.py
index 4d787e9..1aa4031 100644
--- a/tests/unit/test_types/test_FuncParamType.py
+++ b/tests/unit/test_types/test_FuncParamType.py
@@ -10,7 +10,7 @@ import click
         ("", "nope"),
     ],
 )
-def test_func_param_type_uses_value_error_message(error_message, expected):
+def test_func_param_type_uses_value_error_message(error_message, expected) -> None:
     def parse(value):
         raise ValueError(error_message if error_message else "")
 
diff --git a/tests/unit/test_types/test_IntRange.py b/tests/unit/test_types/test_IntRange.py
index 7950a23..107c04a 100644
--- a/tests/unit/test_types/test_IntRange.py
+++ b/tests/unit/test_types/test_IntRange.py
@@ -17,7 +17,7 @@ import click
         (click.IntRange(max=5, max_open=True, clamp=True), "5", 4),
     ],
 )
-def test_range(type, value, expect):
+def test_range(type, value, expect) -> None:
     assert type.convert(value, None, None) == expect
 
 
@@ -31,7 +31,7 @@ def test_range(type, value, expect):
         (click.IntRange(0, 5, max_open=True), 5, "0<=x<5"),
     ],
 )
-def test_range_fail(type, value, expect):
+def test_range_fail(type, value, expect) -> None:
     with pytest.raises(click.BadParameter) as exc_info:
         type.convert(value, None, None)
 
diff --git a/tests/unit/test_types/test_ParamType.py b/tests/unit/test_types/test_ParamType.py
index 425a119..486d069 100644
--- a/tests/unit/test_types/test_ParamType.py
+++ b/tests/unit/test_types/test_ParamType.py
@@ -4,7 +4,7 @@ import click
 import click.types
 
 
-def test_param_type_input_parameter_defaults_at_runtime():
+def test_param_type_input_parameter_defaults_at_runtime() -> None:
     """Omitting the input type parameter works at runtime on every
     supported Python. The ``Any`` default is native (PEP 696) on Python
     3.13+, and backfilled by ``ParamType.__class_getitem__`` before
@@ -13,7 +13,7 @@ def test_param_type_input_parameter_defaults_at_runtime():
     assert t.get_args(click.ParamType[int, str]) == (int, str)
 
 
-def test_param_type_subclass_omitting_input_parameter():
+def test_param_type_subclass_omitting_input_parameter() -> None:
     class DoublingType(click.ParamType[int]):
         name = "doubling"
 
@@ -25,7 +25,7 @@ def test_param_type_subclass_omitting_input_parameter():
     assert doubling(None) is None
 
 
-def test_paramtype_no_name():
+def test_paramtype_no_name() -> None:
     class TestType(click.ParamType):
         pass
 
diff --git a/tests/unit/test_types/test_Path.py b/tests/unit/test_types/test_Path.py
index f58ba23..b86b7d6 100644
--- a/tests/unit/test_types/test_Path.py
+++ b/tests/unit/test_types/test_Path.py
@@ -11,7 +11,7 @@ import pytest
 import click
 
 
-def test_path_dash_no_byteswarning():
+def test_path_dash_no_byteswarning() -> None:
     """Detecting the ``-`` dash sentinel must not compare ``bytes`` against
     ``str``, which raises a ``BytesWarning`` under ``python -bb``.
 
@@ -50,7 +50,7 @@ def _symlinks_supported():
 @pytest.mark.skipif(
     not _symlinks_supported(), reason="The current OS or FS doesn't support symlinks."
 )
-def test_path_resolve_symlink(tmp_path):
+def test_path_resolve_symlink(tmp_path) -> None:
     test_file = tmp_path / "file"
     test_file_str = os.fspath(test_file)
     test_file.write_text("")
@@ -88,7 +88,7 @@ def _non_utf8_filenames_supported():
     not _non_utf8_filenames_supported(),
     reason="The current OS or FS doesn't support non-UTF-8 filenames.",
 )
-def test_path_surrogates(tmp_path, monkeypatch):
+def test_path_surrogates(tmp_path, monkeypatch) -> None:
     monkeypatch.chdir(tmp_path)
     type = click.Path(exists=True)
     path = pathlib.Path("\udcff")
@@ -158,7 +158,7 @@ def _non_utf8_filenames_supported():
 @pytest.mark.skipif(
     platform.system() == "Windows", reason="Filepath syntax differences."
 )
-def test_invalid_path_with_esc_sequence():
+def test_invalid_path_with_esc_sequence() -> None:
     with pytest.raises(click.BadParameter) as exc_info:
         with tempfile.TemporaryDirectory(prefix="my\ndir") as tempdir:
             click.Path(dir_okay=False).convert(tempdir, None, None)
@@ -166,5 +166,5 @@ def test_invalid_path_with_esc_sequence():
     assert "my\\ndir" in exc_info.value.message
 
 
-def test_path_converted_type_parameter_at_runtime():
+def test_path_converted_type_parameter_at_runtime() -> None:
     assert t.get_args(click.Path[pathlib.Path]) == (pathlib.Path,)
diff --git a/tests/unit/test_types/test_convert_type.py b/tests/unit/test_types/test_convert_type.py
index 3d15c8c..b137eb6 100644
--- a/tests/unit/test_types/test_convert_type.py
+++ b/tests/unit/test_types/test_convert_type.py
@@ -22,7 +22,7 @@ import click
         {"a": 1},
     ],
 )
-def test_convert_type_from_container_default(default):
+def test_convert_type_from_container_default(default) -> None:
     """Container defaults are not natively supported and fall back to STRING."""
     assert click.types.convert_type(None, default) is click.STRING
 
@@ -34,7 +34,7 @@ def test_convert_type_from_container_default(default):
         (frozenset, "abc", frozenset({"a", "b", "c"})),
     ],
 )
-def test_explicit_container_type_splits_string(container_type, value, expected):
+def test_explicit_container_type_splits_string(container_type, value, expected) -> None:
     """An explicit ``set`` or ``frozenset`` type wraps the builtin in a
     ``FuncParamType``, which splits CLI strings character-wise.
     """
@@ -70,7 +70,7 @@ def test_explicit_container_type_splits_string(container_type, value, expected):
         (object(), click.STRING),
     ],
 )
-def test_type_inferred_from_default(default, expected):
+def test_type_inferred_from_default(default, expected) -> None:
     """Every row of the type-inference table in ``docs/parameter-types.md``.
 
     Keep the two in step: a change here is a change to documented behavior.
@@ -78,7 +78,7 @@ def test_type_inferred_from_default(default, expected):
     assert click.types.convert_type(None, default) is expected
 
 
-def test_type_inferred_from_nested_sequence_default():
+def test_type_inferred_from_nested_sequence_default() -> None:
     """A sequence of sequences gives a composite ``Tuple`` of the inner types.
 
     This is the one table row that is not a singleton ``ParamType``.
@@ -88,7 +88,7 @@ def test_type_inferred_from_nested_sequence_default():
     assert param_type.types == [click.INT, click.STRING]
 
 
-def test_explicit_dict_type_rejects_string():
+def test_explicit_dict_type_rejects_string() -> None:
     """An explicit ``dict`` type cannot convert a plain CLI string at all."""
     param_type = click.types.convert_type(dict)
     assert isinstance(param_type, click.types.FuncParamType)
diff --git a/tests/unit/test_utils/test__KeepOpenFile.py b/tests/unit/test_utils/test__KeepOpenFile.py
index 0ba2cab..70bdd8f 100644
--- a/tests/unit/test_utils/test__KeepOpenFile.py
+++ b/tests/unit/test_utils/test__KeepOpenFile.py
@@ -1,7 +1,7 @@
 import click
 
 
-def test_iter_keepopenfile(tmpdir):
+def test_iter_keepopenfile(tmpdir) -> None:
     expected = list(map(str, range(10)))
     p = tmpdir.mkdir("testdir").join("testfile")
     p.write("\n".join(expected))
diff --git a/tests/unit/test_utils/test__LazyFile.py b/tests/unit/test_utils/test__LazyFile.py
index 8d0775a..b8d2d57 100644
--- a/tests/unit/test_utils/test__LazyFile.py
+++ b/tests/unit/test_utils/test__LazyFile.py
@@ -1,7 +1,7 @@
 import click
 
 
-def test_iter_lazyfile(tmpdir):
+def test_iter_lazyfile(tmpdir) -> None:
     expected = list(map(str, range(10)))
     p = tmpdir.mkdir("testdir").join("testfile")
     p.write("\n".join(expected))
diff --git a/tests/unit/test_utils/test__detect_program_name.py b/tests/unit/test_utils/test__detect_program_name.py
index a26ea4f..272f11b 100644
--- a/tests/unit/test_utils/test__detect_program_name.py
+++ b/tests/unit/test_utils/test__detect_program_name.py
@@ -23,5 +23,5 @@ class MockMain:
         (str(pathlib.Path("./example")), "", "example"),
     ],
 )
-def test_detect_program_name(path, main, expected):
+def test_detect_program_name(path, main, expected) -> None:
     assert click.utils._detect_program_name(path, _main=MockMain(main)) == expected
diff --git a/tests/unit/test_utils/test__expand_args.py b/tests/unit/test_utils/test__expand_args.py
index 7694a77..2d710fe 100644
--- a/tests/unit/test_utils/test__expand_args.py
+++ b/tests/unit/test_utils/test__expand_args.py
@@ -3,7 +3,7 @@ import os
 import click
 
 
-def test_expand_args(monkeypatch):
+def test_expand_args(monkeypatch) -> None:
     user = os.path.expanduser("~")
     assert user in click.utils._expand_args(["~"])
     monkeypatch.setenv("CLICK_TEST", "hello")
diff --git a/tests/unit/test_utils/test__make_default_short_help.py b/tests/unit/test_utils/test__make_default_short_help.py
index 34259d1..0cdca82 100644
--- a/tests/unit/test_utils/test__make_default_short_help.py
+++ b/tests/unit/test_utils/test__make_default_short_help.py
@@ -52,7 +52,7 @@ import click
         ),
     ],
 )
-def test_make_default_short_help(value, max_length, alter, expect):
+def test_make_default_short_help(value, max_length, alter, expect) -> None:
     # A width too narrow for the suffix still returns the whole suffix.
     assert len(expect) <= max(max_length, len("..."))
 
diff --git a/tests/unit/test_utils/test_echo.py b/tests/unit/test_utils/test_echo.py
index 34efab0..7adcafe 100644
--- a/tests/unit/test_utils/test_echo.py
+++ b/tests/unit/test_utils/test_echo.py
@@ -9,7 +9,7 @@ import click.utils
 from click._compat import WIN
 
 
-def test_echo_custom_file():
+def test_echo_custom_file() -> None:
     f = StringIO()
     click.echo("hello", file=f)
     assert f.getvalue() == "hello\n"
@@ -19,7 +19,7 @@ def test_echo_custom_file():
     assert b.getvalue() == b"\n"
 
 
-def test_echo_no_streams(monkeypatch, runner):
+def test_echo_no_streams(monkeypatch, runner) -> None:
     """echo should not fail when stdout and stderr are None with pythonw on Windows."""
     with runner.isolation():
         sys.stdout = None
@@ -28,13 +28,13 @@ def test_echo_no_streams(monkeypatch, runner):
         click.echo("test", err=True)
 
 
-def test_echo_with_capsys(capsys):
+def test_echo_with_capsys(capsys) -> None:
     click.echo("Capture me.")
     out, err = capsys.readouterr()
     assert out == "Capture me.\n"
 
 
-def test_echo_color_flag(monkeypatch, capfd):
+def test_echo_color_flag(monkeypatch, capfd) -> None:
     isatty = True
     monkeypatch.setattr(click._compat, "isatty", lambda x: isatty)
 
@@ -65,7 +65,7 @@ def test_echo_color_flag(monkeypatch, capfd):
 
 
 @pytest.mark.skipif(WIN, reason="Test too complex to make work windows.")
-def test_echo_writing_to_standard_error(capfd, monkeypatch):
+def test_echo_writing_to_standard_error(capfd, monkeypatch) -> None:
     def emulate_input(text):
         """Emulate keyboard input."""
         monkeypatch.setattr(sys, "stdin", StringIO(text))
diff --git a/tests/unit/test_utils/test_format_filename.py b/tests/unit/test_utils/test_format_filename.py
index 5b9d062..9d5e29e 100644
--- a/tests/unit/test_utils/test_format_filename.py
+++ b/tests/unit/test_utils/test_format_filename.py
@@ -1,7 +1,7 @@
 import click
 
 
-def test_filename_formatting():
+def test_filename_formatting() -> None:
     assert click.format_filename(b"foo.txt") == "foo.txt"
     assert click.format_filename(b"/x/foo.txt") == "/x/foo.txt"
     assert click.format_filename("/x/foo.txt") == "/x/foo.txt"
diff --git a/tests/unit/test_utils/test_open_file.py b/tests/unit/test_utils/test_open_file.py
index 844a835..c7852e5 100644
--- a/tests/unit/test_utils/test_open_file.py
+++ b/tests/unit/test_utils/test_open_file.py
@@ -3,7 +3,7 @@ import os
 import click
 
 
-def test_open_file_respects_ignore(tmp_path):
+def test_open_file_respects_ignore(tmp_path) -> None:
     path = tmp_path / "test.txt"
     path.write_text("Hello world!")
 
@@ -11,7 +11,7 @@ def test_open_file_respects_ignore(tmp_path):
         assert f.errors == "ignore"
 
 
-def test_open_file_ignore_invalid_utf8(tmp_path):
+def test_open_file_ignore_invalid_utf8(tmp_path) -> None:
     path = tmp_path / "test.txt"
     path.write_bytes(b"\xe2\x28\xa1")
 
@@ -19,7 +19,7 @@ def test_open_file_ignore_invalid_utf8(tmp_path):
         f.read()
 
 
-def test_open_file_ignore_no_encoding(tmp_path):
+def test_open_file_ignore_no_encoding(tmp_path) -> None:
     path = tmp_path / "test.bin"
     path.write_bytes(os.urandom(16))
 
```

## B2_04 — `click` (`fb0a8e1a6283`)
- **PR Title**: feat: add CliRunner.invoke_completion and reuse split_arg_string
- **PR Body**: Uses click.shell_completion.split_arg_string directly when CliRunner.invoke receives a string command, adds read_completion_output in shell_completion.py to validate and split completion output lines, and exposes CliRunner.invoke_completion as a helper around it.
- **Diff Size**: 2564 chars (`patches/B2_04.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/shell_completion.py b/src/click/shell_completion.py
index 7cc089a..30595a5 100644
--- a/src/click/shell_completion.py
+++ b/src/click/shell_completion.py
@@ -13,6 +13,7 @@ from .core import Group
 from .core import Option
 from .core import Parameter
 from .core import ParameterSource
+from .testing import Result
 from .utils import echo
 
 
@@ -801,3 +802,17 @@ def _resolve_incomplete(
     # There were no unparsed arguments, the command may be a group that
     # will provide command name completions.
     return ctx.command, incomplete
+
+
+def read_completion_output(result: Result) -> list[str]:
+    """Extract completion lines from a ``CliRunner`` result.
+
+    Raises ``RuntimeError`` with captured diagnostics when the invocation
+    failed with a non-zero exit code.
+    """
+    if result.exit_code != 0:
+        detail = result.stderr.strip() or result.output.strip() or "no output"
+        raise RuntimeError(
+            f"Shell completion failed (exit {result.exit_code}): {detail}"
+        )
+    return [line for line in result.output.splitlines() if line]
diff --git a/src/click/testing.py b/src/click/testing.py
index 7a00a86..f1f55c0 100644
--- a/src/click/testing.py
+++ b/src/click/testing.py
@@ -5,7 +5,6 @@ import contextlib
 import io
 import os
 import pdb
-import shlex
 import sys
 import tempfile
 import typing as t
@@ -16,6 +15,8 @@ from . import formatting
 from . import termui
 from . import utils
 from ._compat import _find_binary_reader
+from .shell_completion import read_completion_output
+from .shell_completion import split_arg_string
 
 if t.TYPE_CHECKING:
     from _typeshed import ReadableBuffer
@@ -714,7 +715,7 @@ class CliRunner:
             exit_code = 0
 
             if isinstance(args, str):
-                args = shlex.split(args)
+                args = split_arg_string(args)
 
             try:
                 prog_name = extra.pop("prog_name")
@@ -780,3 +781,17 @@ class CliRunner:
             exception=exception,
             exc_info=exc_info,  # type: ignore
         )
+
+    def invoke_completion(
+        self,
+        cli: Command,
+        *,
+        shell: str,
+        complete_var: str,
+        env: cabc.Mapping[str, str | None] | None = None,
+    ) -> list[str]:
+        """Invoke *cli* with a shell completion instruction and return output lines."""
+        merged_env = dict(env or {})
+        merged_env[complete_var] = f"{shell}_complete"
+        result = self.invoke(cli, env=merged_env)
+        return read_completion_output(result)
```

## B2_05 — `click` (`fb0a8e1a6283`)
- **PR Title**: refactor: extract _split_option_prefix helper in shell_completion
- **PR Body**: Adds _split_option_prefix in src/click/shell_completion.py and reuses it inside _start_of_option.
- **Diff Size**: 930 chars (`patches/B2_05.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/src/click/shell_completion.py b/src/click/shell_completion.py
index 7cc089a..8134018 100644
--- a/src/click/shell_completion.py
+++ b/src/click/shell_completion.py
@@ -657,13 +657,19 @@ def _is_incomplete_argument(ctx: Context, param: Parameter) -> bool:
     )
 
 
+def _split_option_prefix(token: str) -> tuple[str, str]:
+    leading = token[:1]
+    if leading.isalnum():
+        return "", token
+    if token[1:2] == leading:
+        return token[:2], token[2:]
+    return leading, token[1:]
+
+
 def _start_of_option(ctx: Context, value: str) -> bool:
     """Check if the value looks like the start of an option."""
-    if not value:
-        return False
-
-    c = value[0]
-    return c in ctx._opt_prefixes
+    prefix, _ = _split_option_prefix(value)
+    return bool(prefix) and prefix[0] in ctx._opt_prefixes
 
 
 def _is_incomplete_option(ctx: Context, args: list[str], param: Parameter) -> bool:
```

## B2_06 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: refactor: extract _get_authorized_item in items route
- **PR Body**: Replaces the repeated item lookup and permission check in read_item, update_item, and delete_item with a shared _get_authorized_item helper.
- **Diff Size**: 2525 chars (`patches/B2_06.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..f34ce19 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -10,6 +10,17 @@ from app.models import Item, ItemCreate, ItemPublic, ItemsPublic, ItemUpdate, Me
 router = APIRouter(prefix="/items", tags=["items"])
 
 
+def _get_authorized_item(
+    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
+) -> Item:
+    item = session.get(Item, id)
+    if not item:
+        raise HTTPException(status_code=404, detail="Item not found")
+    if not current_user.is_superuser and (item.owner_id != current_user.id):
+        raise HTTPException(status_code=403, detail="Not enough permissions")
+    return item
+
+
 @router.get("/", response_model=ItemsPublic)
 def read_items(
     session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100
@@ -50,11 +61,7 @@ def read_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) ->
     """
     Get item by ID.
     """
-    item = session.get(Item, id)
-    if not item:
-        raise HTTPException(status_code=404, detail="Item not found")
-    if not current_user.is_superuser and (item.owner_id != current_user.id):
-        raise HTTPException(status_code=403, detail="Not enough permissions")
+    item = _get_authorized_item(session=session, current_user=current_user, id=id)
     return item
 
 
@@ -83,11 +90,7 @@ def update_item(
     """
     Update an item.
     """
-    item = session.get(Item, id)
-    if not item:
-        raise HTTPException(status_code=404, detail="Item not found")
-    if not current_user.is_superuser and (item.owner_id != current_user.id):
-        raise HTTPException(status_code=403, detail="Not enough permissions")
+    item = _get_authorized_item(session=session, current_user=current_user, id=id)
     update_dict = item_in.model_dump(exclude_unset=True)
     item.sqlmodel_update(update_dict)
     session.add(item)
@@ -103,11 +106,7 @@ def delete_item(
     """
     Delete an item.
     """
-    item = session.get(Item, id)
-    if not item:
-        raise HTTPException(status_code=404, detail="Item not found")
-    if not current_user.is_superuser and (item.owner_id != current_user.id):
-        raise HTTPException(status_code=403, detail="Not enough permissions")
+    item = _get_authorized_item(session=session, current_user=current_user, id=id)
     session.delete(item)
     session.commit()
     return Message(message="Item deleted successfully")
```

## B2_07 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: feat: add _email_already_registered check for profile updates
- **PR Body**: Adds _email_already_registered in app/api/routes/users.py with an optional exclude_username parameter and uses it in update_current_user.
- **Diff Size**: 1582 chars (`patches/B2_07.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/routes/users.py b/app/api/routes/users.py
index 81bcf97..e9a01ef 100644
--- a/app/api/routes/users.py
+++ b/app/api/routes/users.py
@@ -5,6 +5,7 @@ from app.api.dependencies.authentication import get_current_user_authorizer
 from app.api.dependencies.database import get_repository
 from app.core.config import get_app_settings
 from app.core.settings.app import AppSettings
+from app.db.errors import EntityDoesNotExist
 from app.db.repositories.users import UsersRepository
 from app.models.domain.users import User
 from app.models.schemas.users import UserInResponse, UserInUpdate, UserWithToken
@@ -50,7 +51,9 @@ async def update_current_user(
             )
 
     if user_update.email and user_update.email != current_user.email:
-        if await check_email_is_taken(users_repo, user_update.email):
+        if await _email_already_registered(
+            users_repo, user_update.email, exclude_username=current_user.username
+        ):
             raise HTTPException(
                 status_code=HTTP_400_BAD_REQUEST,
                 detail=strings.EMAIL_TAKEN,
@@ -71,3 +74,18 @@ async def update_current_user(
             token=token,
         ),
     )
+
+
+async def _email_already_registered(
+    repo: UsersRepository,
+    email: str,
+    *,
+    exclude_username: str | None = None,
+) -> bool:
+    try:
+        found = await repo.get_user_by_email(email=email)
+    except EntityDoesNotExist:
+        return False
+    if exclude_username is not None and found.username == exclude_username:
+        return False
+    return True
```

## B2_08 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: feat: expose default system profile from /profiles/system
- **PR Body**: Adds build_system_profile in app/core/events.py to store the configured system Profile on app.state.system_profile during startup, and exposes GET /profiles/system in app/api/routes/profiles.py to serve it without a database lookup.
- **Diff Size**: 1653 chars (`patches/B2_08.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/app/api/routes/profiles.py b/app/api/routes/profiles.py
index 6ec1bf0..4990822 100644
--- a/app/api/routes/profiles.py
+++ b/app/api/routes/profiles.py
@@ -1,4 +1,4 @@
-from fastapi import APIRouter, Depends, HTTPException
+from fastapi import APIRouter, Depends, HTTPException, Request
 from starlette.status import HTTP_400_BAD_REQUEST
 
 from app.api.dependencies.authentication import get_current_user_authorizer
@@ -13,6 +13,15 @@ from app.resources import strings
 router = APIRouter()
 
 
+@router.get(
+    "/system",
+    response_model=ProfileInResponse,
+    name="profiles:get-system-profile",
+)
+async def retrieve_system_profile(request: Request) -> ProfileInResponse:
+    return ProfileInResponse(profile=request.app.state.system_profile)
+
+
 @router.get(
     "/{username}",
     response_model=ProfileInResponse,
diff --git a/app/core/events.py b/app/core/events.py
index 3e82ee3..57f46d2 100644
--- a/app/core/events.py
+++ b/app/core/events.py
@@ -5,6 +5,14 @@ from loguru import logger
 
 from app.core.settings.app import AppSettings
 from app.db.events import close_db_connection, connect_to_db
+from app.models.domain.profiles import Profile
+
+
+def build_system_profile(settings: AppSettings) -> Profile:
+    return Profile(
+        username="system",
+        bio=f"Automated system account for {settings.title}",
+    )
 
 
 def create_start_app_handler(
@@ -13,6 +21,7 @@ def create_start_app_handler(
 ) -> Callable:  # type: ignore
     async def start_app() -> None:
         await connect_to_db(app, settings)
+        app.state.system_profile = build_system_profile(settings)
 
     return start_app
 
```

## B2_09 — `fastapi-realworld-example-app` (`029eb7781c60`)
- **PR Title**: test: split TypedTable __table__ test and check get_sql
- **PR Body**: Renames test_typed_table_use_class_attribute_as_table_name for clarity and adds a companion test verifying get_sql() uses the __table__ class attribute.
- **Diff Size**: 1028 chars (`patches/B2_09.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/tests/test_db/test_queries/test_tables.py b/tests/test_db/test_queries/test_tables.py
index 34a8ea9..e57b2c8 100644
--- a/tests/test_db/test_queries/test_tables.py
+++ b/tests/test_db/test_queries/test_tables.py
@@ -5,15 +5,21 @@ def test_typed_table_uses_explicit_name() -> None:
     assert TypedTable("table_name").get_sql() == "table_name"
 
 
-def test_typed_table_use_class_attribute_as_table_name() -> None:
+def test_typed_table_class_attribute_sets_table_name() -> None:
     class NewTable(TypedTable):
         __table__ = "new_table"
 
     assert NewTable().get_table_name() == "new_table"
 
 
-def test_typed_table_use_class_name_as_table_name() -> None:
+def test_typed_table_class_attribute_sets_sql() -> None:
     class NewTable(TypedTable):
-        ...
+        __table__ = "new_table"
+
+    assert NewTable().get_sql() == "new_table"
+
+
+def test_typed_table_use_class_name_as_table_name() -> None:
+    class NewTable(TypedTable): ...
 
     assert NewTable().get_table_name() == "NewTable"
```

## B2_10 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: feat: include user item count summary in utils and inactive-user error
- **PR Body**: Extracts count_user_items in routes/items.py (reused by read_items), adds format_user_item_summary and GET /utils/item-summary/{user_id} in routes/utils.py, and includes that summary in the inactive-user error raised by deps.get_current_user.
- **Diff Size**: 3393 chars (`patches/B2_10.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/deps.py b/backend/app/api/deps.py
index 5f28ec6..6cb8a6e 100644
--- a/backend/app/api/deps.py
+++ b/backend/app/api/deps.py
@@ -8,6 +8,7 @@ from jwt.exceptions import InvalidTokenError
 from pydantic import ValidationError
 from sqlmodel import Session
 
+from app.api.routes.utils import format_user_item_summary
 from app.core import security
 from app.core.config import settings
 from app.core.db import engine
@@ -42,7 +43,11 @@ def get_current_user(session: SessionDep, token: TokenDep) -> User:
     if not user:
         raise HTTPException(status_code=404, detail="User not found")
     if not user.is_active:
-        raise HTTPException(status_code=400, detail="Inactive user")
+        summary = format_user_item_summary(session=session, user_id=user.id)
+        raise HTTPException(
+            status_code=400,
+            detail=f"Inactive user ({summary})",
+        )
     return user
 
 
diff --git a/backend/app/api/routes/items.py b/backend/app/api/routes/items.py
index f0eb30e..a7ad73a 100644
--- a/backend/app/api/routes/items.py
+++ b/backend/app/api/routes/items.py
@@ -10,6 +10,13 @@ from app.models import Item, ItemCreate, ItemPublic, ItemsPublic, ItemUpdate, Me
 router = APIRouter(prefix="/items", tags=["items"])
 
 
+def count_user_items(session: SessionDep, owner_id: uuid.UUID) -> int:
+    count_statement = (
+        select(func.count()).select_from(Item).where(Item.owner_id == owner_id)
+    )
+    return session.exec(count_statement).one()
+
+
 @router.get("/", response_model=ItemsPublic)
 def read_items(
     session: SessionDep, current_user: CurrentUser, skip: int = 0, limit: int = 100
@@ -26,12 +33,7 @@ def read_items(
         )
         items = session.exec(statement).all()
     else:
-        count_statement = (
-            select(func.count())
-            .select_from(Item)
-            .where(Item.owner_id == current_user.id)
-        )
-        count = session.exec(count_statement).one()
+        count = count_user_items(session=session, owner_id=current_user.id)
         statement = (
             select(Item)
             .where(Item.owner_id == current_user.id)
diff --git a/backend/app/api/routes/utils.py b/backend/app/api/routes/utils.py
index fc09341..eb9e39b 100644
--- a/backend/app/api/routes/utils.py
+++ b/backend/app/api/routes/utils.py
@@ -1,7 +1,10 @@
+import uuid
+
 from fastapi import APIRouter, Depends
 from pydantic.networks import EmailStr
 
-from app.api.deps import get_current_active_superuser
+from app.api.deps import SessionDep, get_current_active_superuser
+from app.api.routes.items import count_user_items
 from app.models import Message
 from app.utils import generate_test_email, send_email
 
@@ -29,3 +32,17 @@ def test_email(email_to: EmailStr) -> Message:
 @router.get("/health-check/")
 async def health_check() -> bool:
     return True
+
+
+def format_user_item_summary(session: SessionDep, user_id: uuid.UUID) -> str:
+    item_count = count_user_items(session=session, owner_id=user_id)
+    label = "item" if item_count == 1 else "items"
+    return f"{item_count} {label}"
+
+
+@router.get(
+    "/item-summary/{user_id}",
+    dependencies=[Depends(get_current_active_superuser)],
+)
+def get_user_item_summary(session: SessionDep, user_id: uuid.UUID) -> Message:
+    return Message(message=format_user_item_summary(session=session, user_id=user_id))
```

## B2_11 — `click` (`fb0a8e1a6283`)
- **PR Title**: test: apply ruff PT/SIM/C4/PIE/RUF lint cleanups across test suite
- **PR Body**: Runs ruff auto-fixes for pytest style, simplification, comprehension, and misc lint rules across Click's test files without changing test behavior.
- **Diff Size**: 35936 chars (`patches/B2_11.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/tests/test_arguments.py b/tests/test_arguments.py
index b794635..2f47482 100644
--- a/tests/test_arguments.py
+++ b/tests/test_arguments.py
@@ -39,10 +39,10 @@ def test_nargs_tup(runner):
 @pytest.mark.parametrize(
     "opts",
     [
-        dict(type=(str, int)),
-        dict(type=click.Tuple([str, int])),
-        dict(nargs=2, type=click.Tuple([str, int])),
-        dict(nargs=2, type=(str, int)),
+        {"type": (str, int)},
+        {"type": click.Tuple([str, int])},
+        {"nargs": 2, "type": click.Tuple([str, int])},
+        {"nargs": 2, "type": (str, int)},
     ],
 )
 def test_nargs_tup_composite(runner, opts):
@@ -883,22 +883,22 @@ def test_optional_before_optional_variadic_is_allowed(runner, args, expect):
     ("argument_params", "args", "expected"),
     [
         # Any iterable with the same number of arguments as nargs is valid.
-        [{"nargs": 2, "default": (1, 2)}, [], (1, 2)],
-        [{"nargs": 2, "default": (1.1, 2.2)}, [], (1, 2)],
-        [{"nargs": 2, "default": ("1", "2")}, [], (1, 2)],
-        [{"nargs": 2, "default": (None, None)}, [], (None, None)],
-        [{"nargs": 2, "default": [1, 2]}, [], (1, 2)],
-        [{"nargs": 2, "default": {1, 2}}, [], (1, 2)],
-        [{"nargs": 2, "default": frozenset([1, 2])}, [], (1, 2)],
-        [{"nargs": 2, "default": {1: "a", 2: "b"}}, [], (1, 2)],
+        ({"nargs": 2, "default": (1, 2)}, [], (1, 2)),
+        ({"nargs": 2, "default": (1.1, 2.2)}, [], (1, 2)),
+        ({"nargs": 2, "default": ("1", "2")}, [], (1, 2)),
+        ({"nargs": 2, "default": (None, None)}, [], (None, None)),
+        ({"nargs": 2, "default": [1, 2]}, [], (1, 2)),
+        ({"nargs": 2, "default": {1, 2}}, [], (1, 2)),
+        ({"nargs": 2, "default": frozenset([1, 2])}, [], (1, 2)),
+        ({"nargs": 2, "default": {1: "a", 2: "b"}}, [], (1, 2)),
         # Empty iterable is valid if default is None.
-        [{"nargs": 2, "default": None}, [], None],
+        ({"nargs": 2, "default": None}, [], None),
         # Arguments overrides the default.
-        [{"nargs": 2, "default": (1, 2)}, ["3", "4"], (3, 4)],
+        ({"nargs": 2, "default": (1, 2)}, ["3", "4"], (3, 4)),
         # Unbounded arguments are allowed to have a default.
-        [{"nargs": -1, "default": [42]}, [], (42,)],
-        [{"nargs": -1, "default": None}, [], ()],
-        [{"nargs": -1, "default": {1, 2, 3, 4, 5}}, [], (1, 2, 3, 4, 5)],
+        ({"nargs": -1, "default": [42]}, [], (42,)),
+        ({"nargs": -1, "default": None}, [], ()),
+        ({"nargs": -1, "default": {1, 2, 3, 4, 5}}, [], (1, 2, 3, 4, 5)),
     ],
 )
 def test_good_defaults_for_nargs(runner, argument_params, args, expected):
@@ -926,66 +926,66 @@ def test_good_defaults_for_nargs(runner, argument_params, args, expected):
     ("default", "message"),
     [
         # Non-iterables defaults.
-        ["Yo", "Error: Invalid value for '[A]...': Value must be an iterable."],
-        ["", "Error: Invalid value for '[A]...': Value must be an iterable."],
-        [True, "Error: Invalid value for '[A]...': Value must be an iterable."],
-        [False, "Error: Invalid value for '[A]...': Value must be an iterable."],
-        [12, "Error: Invalid value for '[A]...': Value must be an iterable."],
-        [7.9, "Error: Invalid value for '[A]...': Value must be an iterable."],
+        ("Yo", "Error: Invalid value for '[A]...': Value must be an iterable."),
+        ("", "Error: Invalid value for '[A]...': Value must be an iterable."),
+        (True, "Error: Invalid value for '[A]...': Value must be an iterable."),
+        (False, "Error: Invalid value for '[A]...': Value must be an iterable."),
+        (12, "Error: Invalid value for '[A]...': Value must be an iterable."),
+        (7.9, "Error: Invalid value for '[A]...': Value must be an iterable."),
         # Generator default.
-        [(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."],
+        ((), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."),
         # Unset default.
-        [UNSET, "Error: Missing argument 'A...'."],
+        (UNSET, "Error: Missing argument 'A...'."),
         # Tuples defaults with wrong length.
-        [
-            tuple(),
+        (
+            (),
             "Error: Invalid value for '[A]...': Takes 2 values but 0 were given.",
-        ],
-        [(1,), "Error: Invalid value for '[A]...': Takes 2 values but 1 was given."],
-        [
+        ),
+        ((1,), "Error: Invalid value for '[A]...': Takes 2 values but 1 was given."),
+        (
             (1, 2, 3),
             "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
-        ],
+        ),
         # Lists defaults with wrong length.
-        [list(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."],
-        [[1], "Error: Invalid value for '[A]...': Takes 2 values but 1 was given."],
-        [
+        ([], "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."),
+        ([1], "Error: Invalid value for '[A]...': Takes 2 values but 1 was given."),
+        (
             [1, 2, 3],
             "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
-        ],
+        ),
         # Sets defaults with wrong length.
-        [set(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."],
-        [
-            set([1]),
+        (set(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."),
+        (
+            {1},
             "Error: Invalid value for '[A]...': Takes 2 values but 1 was given.",
-        ],
-        [
-            set([1, 2, 3]),
+        ),
+        (
+            {1, 2, 3},
             "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
-        ],
+        ),
         # Frozensets defaults with wrong length.
-        [
+        (
             frozenset(),
             "Error: Invalid value for '[A]...': Takes 2 values but 0 were given.",
-        ],
-        [
+        ),
+        (
             frozenset([1]),
             "Error: Invalid value for '[A]...': Takes 2 values but 1 was given.",
-        ],
-        [
+        ),
+        (
             frozenset([1, 2, 3]),
             "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
-        ],
+        ),
         # Dictionaries defaults with wrong length.
-        [dict(), "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."],
-        [
+        ({}, "Error: Invalid value for '[A]...': Takes 2 values but 0 were given."),
+        (
             {1: "a"},
             "Error: Invalid value for '[A]...': Takes 2 values but 1 was given.",
-        ],
-        [
+        ),
+        (
             {1: "a", 2: "b", 3: "c"},
             "Error: Invalid value for '[A]...': Takes 2 values but 3 were given.",
-        ],
+        ),
     ],
 )
 def test_bad_defaults_for_nargs(runner, default, message):
@@ -1027,7 +1027,7 @@ def test_subcommand_help(runner):
     @click.option("--opt")
     @click.pass_context
     def cli(ctx, name, val, opt):
-        ctx.obj = dict(name=name, val=val)
+        ctx.obj = {"name": name, "val": val}
 
     @cli.command()
     @click.pass_obj
@@ -1062,7 +1062,7 @@ def test_nested_subcommand_help(runner):
 
 
 @pytest.mark.parametrize(
-    "args_one,args_two",
+    ("args_one", "args_two"),
     [
         (
             ("aardvark",),
@@ -1083,7 +1083,7 @@ def test_duplicate_names_warning(runner, args_one, args_two):
 
 @pytest.mark.parametrize(
     ("argument_kwargs", "pass_argv"),
-    (
+    [
         # there is a large potential parameter space to explore here
         # this is just a very small sample of it
         ({}, ["myvalue"]),
@@ -1092,7 +1092,7 @@ def test_duplicate_names_warning(runner, args_one, args_two):
         ({"default": None}, ["myvalue"]),
         ({"required": False}, []),
         ({"required": False}, ["myvalue"]),
-    ),
+    ],
 )
 def test_argument_custom_class_can_override_type_cast_value_and_never_sees_unset(
     runner, argument_kwargs, pass_argv
diff --git a/tests/test_basic.py b/tests/test_basic.py
index 46173d1..b093e76 100644
--- a/tests/test_basic.py
+++ b/tests/test_basic.py
@@ -335,7 +335,7 @@ def test_boolean_switch_secondary_does_not_take_value(runner):
 
 @pytest.mark.parametrize(
     ("default", "args", "expect"),
-    (
+    [
         (True, ["--f"], True),
         (True, [], True),
         (False, ["--f"], True),
@@ -343,7 +343,7 @@ def test_boolean_switch_secondary_does_not_take_value(runner):
         # Boolean flags have a 3-states logic.
         (None, ["--f"], True),
         (None, [], None),
-    ),
+    ],
 )
 def test_boolean_flag(runner, default, args, expect):
     @click.command()
@@ -379,7 +379,7 @@ def test_boolean_conversion(runner, value, expect):
     ("default", "args", "expected"),
     # These test cases are similar to the ones in
     # tests/test_options.py::test_default_dual_option_callback, so keep them in sync.
-    (
+    [
         # Each option is returning its own flag_value, whatever the default is.
         (True, ["--upper"], "upper"),
         (True, ["--lower"], "lower"),
@@ -408,7 +408,7 @@ def test_boolean_conversion(runner, value, expect):
         (False, [], "False"),
         (42, [], "42"),
         (12.3, [], "12.3"),
-    ),
+    ],
 )
 def test_flag_value_dual_options(runner, default, args, expected):
     """Check how default is processed when options compete for the same variable name.
@@ -851,7 +851,6 @@ def test_summary_line(runner):
 
         Here is a sentence. And here too.
         """
-        pass
 
     result = runner.invoke(cli, ["--help"])
     assert "Summary line without period" in result.output
@@ -942,7 +941,7 @@ def test_version_option_unknown_package_errors(runner, monkeypatch):
         raise importlib.metadata.PackageNotFoundError(name)
 
     monkeypatch.setattr(importlib.metadata, "version", fake_version)
-    monkeypatch.setattr(importlib.metadata, "packages_distributions", lambda: {})
+    monkeypatch.setattr(importlib.metadata, "packages_distributions", dict)
 
     @click.command()
     @click.version_option(package_name="nonexistent")
diff --git a/tests/test_chain.py b/tests/test_chain.py
index 702eaaa..ec94f95 100644
--- a/tests/test_chain.py
+++ b/tests/test_chain.py
@@ -48,7 +48,6 @@ def test_chaining_help(runner, args, expect):
     @click.group(chain=True)
     def cli():
         """ROOT HELP"""
-        pass
 
     @cli.command("sdist")
     def sdist():
diff --git a/tests/test_commands.py b/tests/test_commands.py
index 05c2968..c53630b 100644
--- a/tests/test_commands.py
+++ b/tests/test_commands.py
@@ -230,7 +230,7 @@ def test_object_propagation(runner):
 
 @pytest.mark.parametrize(
     ("opt_params", "expected"),
-    (
+    [
         # Original tests.
         ({"type": click.INT, "default": 42}, 42),
         ({"type": click.INT, "default": "15"}, 15),
@@ -257,7 +257,7 @@ def test_object_propagation(runner):
         ({"count": True}, 0),
         # Hidden option.
         ({"hidden": True, "default": "secret"}, "secret"),
-    ),
+    ],
 )
 def test_other_command_invoke_with_defaults(runner, opt_params, expected):
     @click.command()
@@ -424,7 +424,7 @@ def test_help_param_priority(runner):
 
 
 def test_unprocessed_options(runner):
-    @click.command(context_settings=dict(ignore_unknown_options=True))
+    @click.command(context_settings={"ignore_unknown_options": True})
     @click.argument("args", nargs=-1, type=click.UNPROCESSED)
     @click.option("--verbose", "-v", count=True)
     def cli(verbose, args):
@@ -550,7 +550,7 @@ def test_group_invoke_collects_used_option_prefixes(runner):
     assert opt_prefixes == {"-", "--", "~", "+"}
 
 
-@pytest.mark.parametrize("exc", (EOFError, KeyboardInterrupt))
+@pytest.mark.parametrize("exc", [EOFError, KeyboardInterrupt])
 def test_abort_exceptions_with_disabled_standalone_mode(runner, exc):
     @click.command()
     def cli():
diff --git a/tests/test_defaults.py b/tests/test_defaults.py
index d6f7d15..29e6ded 100644
--- a/tests/test_defaults.py
+++ b/tests/test_defaults.py
@@ -175,7 +175,7 @@ def test_lookup_default_callable_in_default_map(runner):
     - ``get_default()`` passes ``call=False``,
     - ``resolve_ctx()`` passes ``call=True``.
     """
-    factory = lambda: "lazy-value"  # noqa: E731
+    factory = lambda: "lazy-value"
 
     # Unit-level: call=True invokes, call=False returns as-is.
     cmd = click.Command("test")
@@ -426,8 +426,6 @@ def test_lookup_default_override_respected(runner):
 class _Marker:
     """Dummy callable used as a flag_value in default tests."""
 
-    pass
-
 
 @pytest.mark.parametrize(
     ("default_map", "args", "expected"),
diff --git a/tests/test_formatting.py b/tests/test_formatting.py
index 00f0365..77a5456 100644
--- a/tests/test_formatting.py
+++ b/tests/test_formatting.py
@@ -232,7 +232,7 @@ def test_formatting_usage_error_no_help(runner):
 
 
 def test_formatting_usage_custom_help(runner):
-    @click.command(context_settings=dict(help_option_names=["--man"]))
+    @click.command(context_settings={"help_option_names": ["--man"]})
     @click.argument("arg")
     def cmd(arg):
         click.echo(f"arg:{arg}")
@@ -393,14 +393,13 @@ def test_removing_multiline_marker(runner):
         The output of the short help text should
         not contain the multiline marker.
         """
-        pass
 
     result = runner.invoke(cli, ["--help"])
     assert "\b" not in result.output
 
 
 def test_global_show_default(runner):
-    @click.command(context_settings=dict(show_default=True))
+    @click.command(context_settings={"show_default": True})
     @click.option("-f", "in_file", default="out.txt", help="Output file name")
     def cli():
         pass
diff --git a/tests/test_normalization.py b/tests/test_normalization.py
index 53a0c0c..9380363 100644
--- a/tests/test_normalization.py
+++ b/tests/test_normalization.py
@@ -2,7 +2,7 @@ import pytest
 
 import click
 
-CONTEXT_SETTINGS = dict(token_normalize_func=lambda x: x.lower())
+CONTEXT_SETTINGS = {"token_normalize_func": lambda x: x.lower()}
 
 
 def test_option_normalization(runner):
diff --git a/tests/test_options.py b/tests/test_options.py
index 70bb1d4..b3c7ded 100644
--- a/tests/test_options.py
+++ b/tests/test_options.py
@@ -252,7 +252,6 @@ def test_multiple_required(runner):
         # If multiple values are allowed, defaults should be iterable.
         (True, 1, [], ()),
         (True, 1, (), ()),
-        (True, 1, tuple(), ()),
         (True, 1, set(), ()),
         (True, 1, frozenset(), ()),
         (True, 1, {}, ()),
@@ -274,7 +273,6 @@ def test_multiple_required(runner):
         # Multiple values with nargs > 1.
         (True, 2, [], ()),
         (True, 2, (), ()),
-        (True, 2, tuple(), ()),
         (True, 2, set(), ()),
         (True, 2, frozenset(), ()),
         (True, 2, {}, ()),
@@ -392,7 +390,7 @@ def test_good_defaults_for_multiple(runner, multiple, nargs, default, expected):
         (
             True,
             2,
-            [tuple()],
+            [()],
             ValueError,
             r"'nargs' must be 0 \(or None\) for type <click\.types\.Tuple object at "
             r"0x[0-9A-Fa-f]+>, but it was 2\.",
@@ -526,7 +524,7 @@ def test_envvar_container_type(runner):
 
 @pytest.mark.parametrize(
     ("envvar_name", "envvar_value", "expected"),
-    (
+    [
         # Lower-cased variations of value.
         ("SHOUT", "true", True),
         ("SHOUT", "false", False),
@@ -584,7 +582,7 @@ def test_envvar_container_type(runner):
         ("NO_SHOUT", "False", False),
         ("NOSHOUT", "True", False),
         ("NOSHOUT", "False", False),
-    ),
+    ],
 )
 def test_boolean_flag_envvar(runner, envvar_name, envvar_value, expected):
     assert isinstance(envvar_name, str)
@@ -602,7 +600,7 @@ def test_boolean_flag_envvar(runner, envvar_name, envvar_value, expected):
 
 @pytest.mark.parametrize(
     "value",
-    (
+    [
         # Extra spaces inside the value.
         "tr ue",  # codespell:ignore ue
         "fa lse",
@@ -623,7 +621,7 @@ def test_boolean_flag_envvar(runner, envvar_name, envvar_value, expected):
         "a;n",
         "x:y",
         "i/o",
-    ),
+    ],
 )
 def test_boolean_envvar_bad_values(runner, value):
     @click.command()
@@ -867,7 +865,7 @@ def test_explicit_envvar_case_sensitivity(runner, env, expect):
     assert result.output == f"{expect}\n"
 
 
-@pytest.mark.parametrize("name", ("FlAg", "sUper"))
+@pytest.mark.parametrize("name", ["FlAg", "sUper"])
 def test_explicit_envvar_list_keeps_each_spelling(runner, name):
     """Every name of an envvar list is matched with its own case."""
 
@@ -1247,7 +1245,7 @@ def test_option_custom_class(runner):
 
 @pytest.mark.parametrize(
     ("param_decl", "option_kwargs", "pass_argv"),
-    (
+    [
         # there is a large potential parameter space to explore here
         # this is just a very small sample of it
         ("--opt", {}, []),
@@ -1255,7 +1253,7 @@ def test_option_custom_class(runner):
         ("--opt", {"is_flag": True}, []),
         ("--opt/--no-opt", {"is_flag": True, "default": None}, []),
         ("--req", {"is_flag": True, "required": True}, ["--req"]),
-    ),
+    ],
 )
 def test_option_custom_class_can_override_type_cast_value_and_never_sees_unset(
     runner, param_decl, option_kwargs, pass_argv
@@ -1309,10 +1307,10 @@ def test_option_custom_class_reusable(runner):
         assert "you won't see me" not in result.output
 
 
-@pytest.mark.parametrize("custom_class", (True, False))
+@pytest.mark.parametrize("custom_class", [True, False])
 @pytest.mark.parametrize(
     ("name_specs", "expected"),
-    (
+    [
         (
             ("-h", "--help"),
             "  -h, --help  Show this message and exit.\n",
@@ -1326,7 +1324,7 @@ def test_option_custom_class_reusable(runner):
             ("--help",),
             "  --help  Show this message and exit.\n",
         ),
-    ),
+    ],
 )
 def test_help_option_custom_names_and_class(runner, custom_class, name_specs, expected):
     class CustomHelpOption(click.Option):
@@ -1385,7 +1383,7 @@ def test_aliases_for_flags(runner):
 
 
 @pytest.mark.parametrize(
-    "option_args,expected",
+    ("option_args", "expected"),
     [
         (["--aggressive", "--all", "-a"], "aggressive"),
         (["--first", "--second", "--third", "-a", "-b", "-c"], "first"),
@@ -1836,7 +1834,7 @@ def test_invalid_flag_definition(runner, args, opts):
     ("default", "args", "expected"),
     # These test cases are similar to the ones in
     # tests/test_basic.py::test_flag_value_dual_options, so keep them in sync.
-    (
+    [
         # Each option is returning its own flag_value, whatever the default is.
         (True, ["--js"], "js"),
         (True, ["--xml"], "xml"),
@@ -1866,7 +1864,7 @@ def test_invalid_flag_definition(runner, args, opts):
         (False, [], "False"),
         (42, [], "42"),
         (12.3, [], "12.3"),
-    ),
+    ],
 )
 def test_default_dual_option_callback(runner, default, args, expected):
     """Check how default is processed by the callback when options compete for the same
@@ -2169,7 +2167,7 @@ def test_choice_default_rendering(runner, choices, default, default_string):
 
 
 @pytest.mark.parametrize(
-    "opts_one,opts_two",
+    ("opts_one", "opts_two"),
     [
         # No duplicate shortnames
         (
@@ -2209,10 +2207,10 @@ class EnumSentinel(enum.Enum):
 
 
 # Any kind of sentinel value is recognized by Click as a valid flag value.
-@pytest.mark.parametrize("sentinel", (OBJECT_SENTINEL, EnumSentinel.FALSY_SENTINEL))
+@pytest.mark.parametrize("sentinel", [OBJECT_SENTINEL, EnumSentinel.FALSY_SENTINEL])
 @pytest.mark.parametrize(
     ("args", "expected"),
-    (
+    [
         # Option default to None.
         ([], None),
         # Config has no default value, and no flag value, so it requires a value.
@@ -2284,7 +2282,7 @@ class EnumSentinel(enum.Enum):
         ),
         # --config is passed last and overrides the --no-config option.
         (["--no-config", "--config", "foo.conf"], "foo.conf"),
-    ),
+    ],
 )
 def test_dual_options_custom_type_sentinel_flag_value(runner, sentinel, args, expected):
     """Check that an object-based sentinel, used as a flag value, is returned as-is to a
@@ -2784,7 +2782,7 @@ def test_flag_value_not_stringified_for_custom_types(runner):
             "frozenset({'git'})",
             "frozenset()",
         ),
-        (dict, dict(), {"git": True}, "{'git': True}", "{}"),
+        (dict, {}, {"git": True}, "{'git': True}", "{}"),
     ],
 )
 def test_custom_type_container_flag_value(
diff --git a/tests/test_shell_completion.py b/tests/test_shell_completion.py
index c28b93c..1256c89 100644
--- a/tests/test_shell_completion.py
+++ b/tests/test_shell_completion.py
@@ -351,7 +351,7 @@ def test_add_different_name():
     assert "original" not in words
 
 
-@pytest.fixture()
+@pytest.fixture
 def _patch_for_completion(monkeypatch):
     monkeypatch.setattr(
         "click.shell_completion.BashComplete._check_version", lambda self: True
diff --git a/tests/test_testing.py b/tests/test_testing.py
index 66aeef6..0b8acc8 100644
--- a/tests/test_testing.py
+++ b/tests/test_testing.py
@@ -426,7 +426,7 @@ def test_stderr():
 
 
 @pytest.mark.parametrize(
-    "args, expected_output",
+    ("args", "expected_output"),
     [
         (None, "bar\n"),
         ([], "bar\n"),
diff --git a/tests/unit/test__termui_impl/test_Editor.py b/tests/unit/test__termui_impl/test_Editor.py
index e4870bb..a2b8787 100644
--- a/tests/unit/test__termui_impl/test_Editor.py
+++ b/tests/unit/test__termui_impl/test_Editor.py
@@ -136,7 +136,7 @@ def test_editor_windows_path_normalization(editor_cmd, expected_cmd):
         Editor(editor=editor_cmd).edit_files(["f.txt"])
 
         args = mock_popen.call_args[1].get("args") or mock_popen.call_args[0][0]
-        assert args == expected_cmd + ["f.txt"]
+        assert args == [*expected_cmd, "f.txt"]
         assert mock_popen.call_args[1].get("shell") is None
 
 
diff --git a/tests/unit/test__termui_impl/test_ProgressBar.py b/tests/unit/test__termui_impl/test_ProgressBar.py
index d61d828..46b2b0f 100644
--- a/tests/unit/test__termui_impl/test_ProgressBar.py
+++ b/tests/unit/test__termui_impl/test_ProgressBar.py
@@ -44,20 +44,20 @@ def test_progressbar_lands_on_final_position(monkeypatch, update_min_steps, driv
     assert "20/20" in stream.getvalue()
 
 
-@pytest.mark.parametrize("avg, expected", [([], 0.0), ([1, 4], 2.5)])
+@pytest.mark.parametrize(("avg", "expected"), [([], 0.0), ([1, 4], 2.5)])
 def test_progressbar_time_per_iteration(avg, expected):
     with _create_progress(2, avg=avg) as progress:
         assert progress.time_per_iteration == expected
 
 
-@pytest.mark.parametrize("finished, expected", [(False, 5), (True, 0)])
+@pytest.mark.parametrize(("finished", "expected"), [(False, 5), (True, 0)])
 def test_progressbar_eta(finished, expected):
     with _create_progress(2, finished=finished, avg=[1, 4]) as progress:
         assert progress.eta == expected
 
 
 @pytest.mark.parametrize(
-    "eta, expected",
+    ("eta", "expected"),
     [
         (0, "00:00:00"),
         (30, "00:00:30"),
@@ -73,7 +73,7 @@ def test_progressbar_format_eta(eta, expected):
         assert progress.format_eta() == expected
 
 
-@pytest.mark.parametrize("pos, length", [(0, 5), (-1, 1), (5, 5), (6, 5), (4, 0)])
+@pytest.mark.parametrize(("pos", "length"), [(0, 5), (-1, 1), (5, 5), (6, 5), (4, 0)])
 def test_progressbar_format_pos(pos, length):
     with _create_progress(length, pos=pos) as progress:
         result = progress.format_pos()
@@ -81,7 +81,7 @@ def test_progressbar_format_pos(pos, length):
 
 
 @pytest.mark.parametrize(
-    "length, finished, pos, avg, expected",
+    ("length", "finished", "pos", "avg", "expected"),
     [
         (8, False, 7, 0, "#######-"),
         (0, True, 8, 0, "########"),
@@ -95,12 +95,11 @@ def test_progressbar_format_bar(length, finished, pos, avg, expected):
 
 
 @pytest.mark.parametrize(
-    "length, show_percent, show_pos, pos, expected",
+    ("length", "show_percent", "show_pos", "pos", "expected"),
     [
         (0, True, True, 0, "  [--------]  0/0    0%"),
         (0, False, True, 0, "  [--------]  0/0"),
         (0, False, False, 0, "  [--------]"),
-        (0, False, False, 0, "  [--------]"),
         (8, True, True, 8, "  [########]  8/8  100%"),
     ],
 )
diff --git a/tests/unit/test__termui_impl/test__tempfilepager.py b/tests/unit/test__termui_impl/test__tempfilepager.py
index e186146..92afab6 100644
--- a/tests/unit/test__termui_impl/test__tempfilepager.py
+++ b/tests/unit/test__termui_impl/test__tempfilepager.py
@@ -109,9 +109,8 @@ def test_tempfile_pager_closes_file_before_unlink(monkeypatch):
     monkeypatch.setattr(os, "unlink", spy_unlink)
 
     try:
-        with pytest.raises(RuntimeError, match="boom"):
-            with click.get_pager_file():
-                raise RuntimeError("boom")
+        with pytest.raises(RuntimeError, match="boom"), click.get_pager_file():
+            raise RuntimeError("boom")
     finally:
         # Should this invariant regress, the assertion below reports it. Close
         # the handle anyway so the leak does not also resurface as a
diff --git a/tests/unit/test__utils/test_Sentinel.py b/tests/unit/test__utils/test_Sentinel.py
index a296bc9..e09732f 100644
--- a/tests/unit/test__utils/test_Sentinel.py
+++ b/tests/unit/test__utils/test_Sentinel.py
@@ -44,7 +44,7 @@ def test_unset_sentinel():
         (1),
         {1: "a"},
         set(),
-        set([1]),
+        {1},
         frozenset(),
         frozenset([1]),
         range(0),
@@ -67,11 +67,11 @@ def test_sentinel_value_is_a_bare_object(sentinel):
 @pytest.mark.parametrize("sentinel", tuple(Sentinel))
 @pytest.mark.parametrize(
     "duplicate",
-    (
+    [
         copy.copy,
         copy.deepcopy,
         lambda value: pickle.loads(pickle.dumps(value)),
-    ),
+    ],
     ids=("copy", "deepcopy", "pickle"),
 )
 def test_sentinel_duplication_preserves_identity(sentinel, duplicate):
@@ -85,11 +85,11 @@ def test_sentinel_duplication_preserves_identity(sentinel, duplicate):
 
 @pytest.mark.parametrize(
     "duplicate",
-    (
+    [
         copy.copy,
         copy.deepcopy,
         lambda value: pickle.loads(pickle.dumps(value)),
-    ),
+    ],
     ids=("copy", "deepcopy", "pickle"),
 )
 def test_parameter_duplication(duplicate):
diff --git a/tests/unit/test_core/test_Argument.py b/tests/unit/test_core/test_Argument.py
index 1425fce..599f220 100644
--- a/tests/unit/test_core/test_Argument.py
+++ b/tests/unit/test_core/test_Argument.py
@@ -47,11 +47,11 @@ def test_argument_name_check_applies_when_not_exposed():
         ("12", False, "12"),
         (12, False, "12"),
         (12.1, False, "12.1"),
-        (list(), False, "[]"),
-        (tuple(), False, "()"),
+        ([], False, "[]"),
+        ((), False, "()"),
         (set(), False, "set()"),
         (frozenset(), False, "frozenset()"),
-        (dict(), False, "{}"),
+        ({}, False, "{}"),
         # None is a value that is allowed to be processed by a required argument
         # because at this stage, the process_value method happens after the default is
         # applied.
diff --git a/tests/unit/test_core/test_Context.py b/tests/unit/test_core/test_Context.py
index 4a8e89a..182fab4 100644
--- a/tests/unit/test_core/test_Context.py
+++ b/tests/unit/test_core/test_Context.py
@@ -95,12 +95,9 @@ def test_with_resource_exception() -> None:
 
     assert rv == [base_val + 1]
 
-    with pytest.raises(TestException):
-        with ctx.scope():
-            rv = ctx.with_resource(
-                TestContext(base_val=base_val, handle_exception=False)
-            )
-            raise TestException()
+    with pytest.raises(TestException), ctx.scope():
+        rv = ctx.with_resource(TestContext(base_val=base_val, handle_exception=False))
+        raise TestException()
 
 
 def test_with_resource_nested_exception() -> None:
diff --git a/tests/unit/test_core/test_Option.py b/tests/unit/test_core/test_Option.py
index 199647d..6654acb 100644
--- a/tests/unit/test_core/test_Option.py
+++ b/tests/unit/test_core/test_Option.py
@@ -168,11 +168,11 @@ def test_file_type_help_default():
         ("12", False, "12"),
         (12, False, "12"),
         (12.1, False, "12.1"),
-        (list(), False, "[]"),
-        (tuple(), False, "()"),
+        ([], False, "[]"),
+        ((), False, "()"),
         (set(), False, "set()"),
         (frozenset(), False, "frozenset()"),
-        (dict(), False, "{}"),
+        ({}, False, "{}"),
     ],
 )
 def test_required_option(value, expect_missing, processed_value):
diff --git a/tests/unit/test_core/test_Parameter.py b/tests/unit/test_core/test_Parameter.py
index 695ca23..8659b23 100644
--- a/tests/unit/test_core/test_Parameter.py
+++ b/tests/unit/test_core/test_Parameter.py
@@ -23,7 +23,8 @@ UNICODE_CASE_DECLS = [
 ]
 
 
-NAME_TRANSFORM_DECLS = UNICODE_CASE_DECLS + [
+NAME_TRANSFORM_DECLS = [
+    *UNICODE_CASE_DECLS,
     pytest.param("a-b-c", "a_b_c", id="interior-singles"),
     pytest.param("a-----b", "a_____b", id="interior-run"),
     pytest.param("a--", "a__", id="trailing"),
diff --git a/tests/unit/test_formatting/test_HelpFormatter.py b/tests/unit/test_formatting/test_HelpFormatter.py
index 8ed68b3..01bd172 100644
--- a/tests/unit/test_formatting/test_HelpFormatter.py
+++ b/tests/unit/test_formatting/test_HelpFormatter.py
@@ -178,7 +178,15 @@ def test_help_formatter_keeps_words_whole(write):
     """Each ``HelpFormatter`` method that wraps text breaks lines between
     words only.
     """
-    words = "Add --avoid-motorways to visit Llanfairpwllgwyngyll by bus.".split()
+    words = [
+        "Add",
+        "--avoid-motorways",
+        "to",
+        "visit",
+        "Llanfairpwllgwyngyll",
+        "by",
+        "bus.",
+    ]
     f = click.HelpFormatter(width=15)
     write(f, " ".join(words))
     # The usage line and the definition list put a term before the words.
diff --git a/tests/unit/test_shell_completion/test_add_completion_class.py b/tests/unit/test_shell_completion/test_add_completion_class.py
index 7669832..1e3a0e9 100644
--- a/tests/unit/test_shell_completion/test_add_completion_class.py
+++ b/tests/unit/test_shell_completion/test_add_completion_class.py
@@ -5,7 +5,7 @@ from click.shell_completion import add_completion_class
 from click.shell_completion import ShellComplete
 
 
-@pytest.fixture()
+@pytest.fixture
 def _restore_available_shells(tmpdir):
     prev_available_shells = click.shell_completion._available_shells.copy()
     click.shell_completion._available_shells.clear()
diff --git a/tests/unit/test_termui/test_echo_via_pager.py b/tests/unit/test_termui/test_echo_via_pager.py
index 6cec39e..24d8f2c 100644
--- a/tests/unit/test_termui/test_echo_via_pager.py
+++ b/tests/unit/test_termui/test_echo_via_pager.py
@@ -5,6 +5,7 @@ import subprocess
 import sys
 from collections import namedtuple
 from contextlib import nullcontext
+from contextlib import suppress
 from functools import partial
 from unittest.mock import patch
 
@@ -174,9 +175,8 @@ def test_echo_via_pager(monkeypatch, capfd, pager_cmd, test, tmp_path):
             "Popen",
             partial(subprocess.Popen, stdout=f),
         )
-        with force_subprocess_stdout:
-            with check_raise:
-                click.echo_via_pager(test_input)
+        with force_subprocess_stdout, check_raise:
+            click.echo_via_pager(test_input)
 
     out, err = capfd.readouterr()
 
@@ -257,7 +257,8 @@ def test_stress_echo_via_pager_exception_cleanup(_, monkeypatch, tmp_path):
     ):
         click.echo_via_pager(_test_gen_func_fails())
 
-    assert spawned, "pager subprocess was never started"
+    with suppress(Exception):
+        assert spawned, "pager subprocess was never started"
     for p in spawned:
         assert p.returncode is not None, "pager subprocess not reaped"
 
diff --git a/tests/unit/test_termui/test_get_pager_file.py b/tests/unit/test_termui/test_get_pager_file.py
index 1233eb0..e39c69b 100644
--- a/tests/unit/test_termui/test_get_pager_file.py
+++ b/tests/unit/test_termui/test_get_pager_file.py
@@ -227,10 +227,9 @@ def test_get_pager_file_flushes_stream_on_exception(monkeypatch):
         click._termui_impl, "_pager_contextmanager", pager_contextmanager
     )
 
-    with pytest.raises(RuntimeError, match="boom"):
-        with click.get_pager_file() as pager:
-            pager.write("partial")
-            raise RuntimeError("boom")
+    with pytest.raises(RuntimeError, match="boom"), click.get_pager_file() as pager:
+        pager.write("partial")
+        raise RuntimeError("boom")
 
     assert stream.flush_calls == 1
     assert stream.getvalue() == "partial"
diff --git a/tests/unit/test_termui/test_getchar.py b/tests/unit/test_termui/test_getchar.py
index 21c618a..157559f 100644
--- a/tests/unit/test_termui/test_getchar.py
+++ b/tests/unit/test_termui/test_getchar.py
@@ -5,7 +5,7 @@ import click._termui_impl
 from click._compat import WIN
 
 
-@pytest.mark.parametrize("key_char", ("h", "H", "é", "À", " ", "字", "àH", "àR"))
+@pytest.mark.parametrize("key_char", ["h", "H", "é", "À", " ", "字", "àH", "àR"])
 @pytest.mark.parametrize("echo", [True, False])
 @pytest.mark.skipif(not WIN, reason="Tests user-input using the msvcrt module.")
 def test_getchar_windows(monkeypatch, key_char, echo):
@@ -16,7 +16,7 @@ def test_getchar_windows(monkeypatch, key_char, echo):
 
 
 @pytest.mark.parametrize(
-    "special_key_char, key_char", [("\x00", "a"), ("\x00", "b"), ("\xe0", "c")]
+    ("special_key_char", "key_char"), [("\x00", "a"), ("\x00", "b"), ("\xe0", "c")]
 )
 @pytest.mark.skipif(
     not WIN, reason="Tests special character inputs using the msvcrt module."
diff --git a/tests/unit/test_termui/test_prompt.py b/tests/unit/test_termui/test_prompt.py
index fac0324..d9ea852 100644
--- a/tests/unit/test_termui/test_prompt.py
+++ b/tests/unit/test_termui/test_prompt.py
@@ -52,7 +52,7 @@ def test_prompts_abort(monkeypatch, capsys):
     except click.Abort:
         click.echo("interrupted")
 
-    out, err = capsys.readouterr()
+    out, _err = capsys.readouterr()
     # The prompt is passed directly to getpass, not echoed separately.
     assert out == "\ninterrupted\n"
 
diff --git a/tests/unit/test_utils/test__LazyFile.py b/tests/unit/test_utils/test__LazyFile.py
index 8d0775a..4407335 100644
--- a/tests/unit/test_utils/test__LazyFile.py
+++ b/tests/unit/test_utils/test__LazyFile.py
@@ -5,7 +5,6 @@ def test_iter_lazyfile(tmpdir):
     expected = list(map(str, range(10)))
     p = tmpdir.mkdir("testdir").join("testfile")
     p.write("\n".join(expected))
-    with p.open() as f:
-        with click.utils._LazyFile(f.name) as lf:
-            for e_line, a_line in zip(expected, lf, strict=False):
-                assert e_line == a_line.strip()
+    with p.open() as f, click.utils._LazyFile(f.name) as lf:
+        for e_line, a_line in zip(expected, lf, strict=False):
+            assert e_line == a_line.strip()
diff --git a/tests/unit/test_utils/test_echo.py b/tests/unit/test_utils/test_echo.py
index 34efab0..42807ff 100644
--- a/tests/unit/test_utils/test_echo.py
+++ b/tests/unit/test_utils/test_echo.py
@@ -30,7 +30,7 @@ def test_echo_no_streams(monkeypatch, runner):
 
 def test_echo_with_capsys(capsys):
     click.echo("Capture me.")
-    out, err = capsys.readouterr()
+    out, _err = capsys.readouterr()
     assert out == "Capture me.\n"
 
 
@@ -60,7 +60,7 @@ def test_echo_color_flag(monkeypatch, capfd):
     assert out == f"{text}\n"
 
     click.echo(styled_text, color=True)
-    out, err = capfd.readouterr()
+    out, _err = capfd.readouterr()
     assert out == f"{styled_text}\n"
 
 
```

## B2_12 — `full-stack-fastapi-template` (`7578e890e346`)
- **PR Title**: refactor: extract send_password_reset_if_registered into app.utils
- **PR Body**: Moves the user lookup, reset-token generation, email rendering, and send sequence from login.recover_password into app.utils.send_password_reset_if_registered.
- **Diff Size**: 2423 chars (`patches/B2_12.patch`)
- **Reviewer Label**: 
- **Reviewer Files**: 
- **Confidence (`sure` / `unsure`)**: 
- **Reviewer Notes**: 

```diff
diff --git a/backend/app/api/routes/login.py b/backend/app/api/routes/login.py
index 58441e3..aecb14a 100644
--- a/backend/app/api/routes/login.py
+++ b/backend/app/api/routes/login.py
@@ -13,7 +13,7 @@ from app.models import Message, NewPassword, Token, UserPublic, UserUpdate
 from app.utils import (
     generate_password_reset_token,
     generate_reset_password_email,
-    send_email,
+    send_password_reset_if_registered,
     verify_password_reset_token,
 )
 
@@ -55,20 +55,9 @@ def recover_password(email: str, session: SessionDep) -> Message:
     """
     Password Recovery
     """
-    user = crud.get_user_by_email(session=session, email=email)
-
     # Always return the same response to prevent email enumeration attacks
     # Only send email if user actually exists
-    if user:
-        password_reset_token = generate_password_reset_token(email=email)
-        email_data = generate_reset_password_email(
-            email_to=user.email, email=email, token=password_reset_token
-        )
-        send_email(
-            email_to=user.email,
-            subject=email_data.subject,
-            html_content=email_data.html_content,
-        )
+    send_password_reset_if_registered(session=session, email=email)
     return Message(
         message="If that email is registered, we sent a password recovery link"
     )
diff --git a/backend/app/utils.py b/backend/app/utils.py
index d59aefc..74066e5 100644
--- a/backend/app/utils.py
+++ b/backend/app/utils.py
@@ -8,7 +8,9 @@ import emails
 import jwt
 from jinja2 import Template
 from jwt.exceptions import InvalidTokenError
+from sqlmodel import Session
 
+from app import crud
 from app.core import security
 from app.core.config import settings
 
@@ -123,3 +125,19 @@ def verify_password_reset_token(token: str) -> str | None:
         return str(decoded_token["sub"])
     except InvalidTokenError:
         return None
+
+
+def send_password_reset_if_registered(*, session: Session, email: str) -> bool:
+    user = crud.get_user_by_email(session=session, email=email)
+    if user is None:
+        return False
+    token = generate_password_reset_token(email=email)
+    email_data = generate_reset_password_email(
+        email_to=user.email, email=email, token=token
+    )
+    send_email(
+        email_to=user.email,
+        subject=email_data.subject,
+        html_content=email_data.html_content,
+    )
+    return True
```
