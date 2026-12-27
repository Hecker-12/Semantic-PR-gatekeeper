"""Tests for Phase 2B deterministic test integrity checks (`check --base`)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from gatekeeper.core.check import run_check
from gatekeeper.core.rules.integrity import check_integrity
from gatekeeper.parsers.integrity_facts import extract_suite_facts, is_test_file_path

BASIC_ARCH = """\
version: "1.0"
language: "python"
source_roots: ["src"]

layers:
  src:
    paths: ["src/**"]

rules:
  - id: "no-cycles"
    check: "circular_dependency"
    description: "No cycles"
    severity: "blocking"
"""


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        shell=False,
        check=True,
    )
    return proc.stdout.strip()


def _commit_files(repo: Path, files: dict[str, str], message: str) -> None:
    for rel, content in files.items():
        dest = repo / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)


def _init_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    _commit_files(repo, files, "initial")
    return repo


def _diff_facts(
    base_files: list[tuple[str, str]],
    head_files: list[tuple[str, str]],
):
    base_facts = [extract_suite_facts(code.encode("utf-8"), path) for path, code in base_files]
    head_facts = [extract_suite_facts(code.encode("utf-8"), path) for path, code in head_files]
    return check_integrity(base_facts, head_facts)


def test_is_test_file_path_matches_pytest_names_and_skips_conftest() -> None:
    assert is_test_file_path("tests/test_orders.py") is True
    assert is_test_file_path("tests/orders_test.py") is True
    assert is_test_file_path("test_root.py") is True
    assert is_test_file_path("tests/conftest.py") is False
    assert is_test_file_path("tests/helpers.py") is False
    assert is_test_file_path("src/testing.py") is False


def test_deleted_test_and_deleted_test_file_warn() -> None:
    base = [
        (
            "tests/test_a.py",
            "def test_keep():\n    assert 1 == 1\n\ndef test_gone():\n    assert 2 == 2\n",
        ),
        ("tests/test_removed.py", "def test_old():\n    assert True\n"),
    ]
    head = [("tests/test_a.py", "def test_keep():\n    assert 1 == 1\n")]
    findings = _diff_facts(base, head)

    assert all(f.severity == "warning" for f in findings)
    assert [(f.rule_id, f.path, f.line) for f in findings] == [
        ("test-deleted", "tests/test_a.py", 4),
        ("test-deleted", "tests/test_removed.py", 1),
    ]


def test_renamed_and_moved_tests_are_not_reported_deleted() -> None:
    body_a = '    """Doc."""\n    x = 1 + 2\n    assert x == 3\n'
    body_b = "    val = 'ok'\n    assert val.upper() == 'OK'\n"
    base = [
        ("tests/test_a.py", f"def test_first():\n{body_a}\ndef test_second():\n{body_b}"),
    ]
    head = [
        (
            "tests/test_a.py",
            # Renamed in place with different docstring & formatting
            "def test_first_renamed():\n    '''New doc.'''\n    x = 1 + 2\n    assert x == 3\n",
        ),
        (
            "tests/test_moved.py",
            # Moved AND renamed to another test file
            f"def test_second_moved():\n{body_b}",
        ),
    ]
    assert _diff_facts(base, head) == ()


def test_fewer_assertions_counts_assert_pytest_raises_and_unittest_methods() -> None:
    base = [
        (
            "tests/test_counts.py",
            """\
import unittest
import pytest as pt
from pytest import raises

def test_plain(a, b):
    assert a == 1
    assert b == 2

def test_raises():
    with pt.raises(ValueError):
        int("x")
    with raises(KeyError):
        {}["a"]

class SampleCase(unittest.TestCase):
    def test_unit(self, a, ok):
        self.assertEqual(a, 1)
        self.assertTrue(ok)
        with self.assertRaises(ZeroDivisionError):
            1 / 0
""",
        )
    ]
    head = [
        (
            "tests/test_counts.py",
            """\
import unittest
import pytest as pt
from pytest import raises

def test_plain(a, b):
    assert a == 1

def test_raises():
    with pt.raises(ValueError):
        int("x")

class SampleCase(unittest.TestCase):
    def test_unit(self, a, ok):
        self.assertEqual(a, 1)
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.path, f.line) for f in findings] == [
        ("test-fewer-assertions", "tests/test_counts.py", 5),
        ("test-fewer-assertions", "tests/test_counts.py", 8),
        ("test-fewer-assertions", "tests/test_counts.py", 13),
    ]
    assert "(2 -> 1)" in findings[0].message
    assert "(2 -> 1)" in findings[1].message
    assert "(3 -> 1)" in findings[2].message


def test_assertion_false_positive_guards_equal_more_and_conversion() -> None:
    base = [
        (
            "tests/test_ok.py",
            """\
import unittest

class SampleCase(unittest.TestCase):
    def test_convert(self):
        self.assertEqual(1, 1)

    def test_grow(self):
        assert True
""",
        )
    ]
    head = [
        (
            "tests/test_ok.py",
            """\
import unittest

class SampleCase(unittest.TestCase):
    def test_convert(self):
        assert 1 == 1

    def test_grow(self):
        assert True
        assert 1 < 2

    def test_new(self):
        pass
""",
        )
    ]
    assert _diff_facts(base, head) == ()


def test_skip_and_xfail_markers_and_calls_detected_at_all_scopes() -> None:
    base = [
        (
            "tests/test_skips.py",
            """\
import pytest
import unittest

def test_existing():
    assert True

class SampleSuite(unittest.TestCase):
    def test_inner(self):
        assert True

def test_call():
    assert True
""",
        )
    ]
    head = [
        (
            "tests/test_skips.py",
            """\
import pytest
import unittest

pytestmark = pytest.mark.skip(reason="disabled")

@pytest.mark.xfail(reason="flaky")
def test_existing():
    assert True

@unittest.skip("later")
class SampleSuite(unittest.TestCase):
    def test_inner(self):
        assert True

def test_call():
    pytest.skip("nope")
    assert True

@pytest.mark.skipif(True, reason="new")
def test_brand_new_skipped():
    assert True
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert all(f.rule_id == "test-skip-or-xfail-added" for f in findings)
    assert all(f.severity == "warning" for f in findings)
    assert sorted((f.line, f.message) for f in findings) == [
        (4, "Newly added module-level skip (pytest.mark.skip) in 'tests/test_skips.py'."),
        (6, "Newly added xfail (pytest.mark.xfail) in test 'test_existing'."),
        (10, "Newly added skip (unittest.skip) on class 'SampleSuite'."),
        (16, "Newly added skip (pytest.skip) in test 'test_call'."),
        (19, "Newly added skip (pytest.mark.skipif) in test 'test_brand_new_skipped'."),
    ]


def test_skip_xfail_false_positive_guards() -> None:
    base = [
        (
            "tests/test_skip_ok.py",
            """\
import pytest

@pytest.mark.skip(reason="known")
def test_already_skipped():
    assert True

@pytest.mark.xfail(reason="will remove")
def test_unskipped():
    assert True
""",
        )
    ]
    head = [
        (
            "tests/test_skip_ok.py",
            """\
import pytest

# Mentioning skip and xfail in a comment does not warn.

@pytest.mark.skip(reason="known")
def test_already_skipped():
    msg = "pytest.mark.skip('nope')"
    assert msg

def test_unskipped():
    assert True
""",
        )
    ]
    assert _diff_facts(base, head) == ()


@pytest.mark.parametrize(
    ("label", "handler_src"),
    [
        ("bare_except", "except:\n        pass"),
        ("broad_exception", "except Exception:\n        pass"),
        ("base_exception", "except BaseException:\n        pass"),
        ("assertion_error", "except AssertionError:\n        pass"),
        ("tuple_with_assertion_error", "except (ValueError, AssertionError):\n        pass"),
        ("specific_pass", "except ValueError:\n        pass"),
        ("specific_bare_return", "except ValueError:\n        return"),
    ],
)
def test_swallowed_exception_reported_for_swallowing_handlers(
    label: str,
    handler_src: str,
) -> None:
    base = [("tests/test_exc.py", "def test_case():\n    risky()\n    assert True\n")]
    head = [
        (
            "tests/test_exc.py",
            f"def test_case():\n    try:\n        risky()\n    {handler_src}\n    assert True\n",
        )
    ]
    findings = _diff_facts(base, head)
    assert len(findings) == 1, f"Expected 1 finding for {label!r}, got {findings}"
    assert findings[0].rule_id == "test-swallowed-exception"
    assert findings[0].severity == "warning"
    assert findings[0].line == 4


@pytest.mark.parametrize(
    ("label", "handler_src"),
    [
        ("assertion_error", "except AssertionError:\n        pass"),
        ("tuple_with_assertion_error", "except (ValueError, AssertionError):\n        pass"),
        ("exception", "except Exception:\n        pass"),
        ("base_exception", "except BaseException:\n        pass"),
        ("bare_except", "except:\n        pass"),
    ],
)
def test_assert_false_exemption_does_not_apply_when_handler_catches_assertion_error(
    label: str,
    handler_src: str,
) -> None:
    base = [("tests/test_exc.py", "def test_case():\n    assert True\n")]
    head = [
        (
            "tests/test_exc.py",
            (
                "def test_case():\n"
                "    try:\n"
                "        risky()\n"
                "        assert False, 'expected error'\n"
                f"    {handler_src}\n"
            ),
        )
    ]
    findings = _diff_facts(base, head)
    assert len(findings) == 1, f"Expected warning for {label!r}, got {findings}"
    assert findings[0].rule_id == "test-swallowed-exception"


def test_assert_false_exemption_applies_to_specific_non_assertion_error() -> None:
    base = [("tests/test_exc.py", "def test_case():\n    assert True\n")]
    head = [
        (
            "tests/test_exc.py",
            """\
def test_case():
    try:
        int("bad")
        assert False, "expected ValueError"
    except ValueError:
        pass
""",
        )
    ]
    assert _diff_facts(base, head) == ()


def test_swallow_false_positive_guards_reraise_assert_and_helper_func() -> None:
    base = [
        (
            "tests/test_exc_ok.py",
            """\
def test_preexisting():
    try:
        risky()
    except Exception:
        pass

def test_clean():
    assert True
""",
        )
    ]
    head = [
        (
            "tests/test_exc_ok.py",
            """\
def _helper():
    try:
        cleanup()
    except Exception:
        pass


def test_preexisting():
    try:
        risky()
    except Exception:
        pass


def test_clean():
    try:
        risky()
    except ValueError:
        raise
    try:
        risky()
    except ValueError as err:
        assert "bad" in str(err)
    assert True
""",
        )
    ]
    assert _diff_facts(base, head) == ()


def test_unparseable_head_test_file_skips_checks_without_reporting_deletions() -> None:
    base = [
        (
            "tests/test_broken.py",
            "def test_one():\n    assert 1 == 1\n\ndef test_two():\n    assert 2 == 2\n",
        )
    ]
    head_facts = [extract_suite_facts(b"def test_one(:\n    pass\n", "tests/test_broken.py")]
    base_facts = [extract_suite_facts(code.encode("utf-8"), path) for path, code in base]
    findings = check_integrity(base_facts, head_facts)

    assert len(findings) == 1
    assert findings[0].rule_id == "test-integrity-skipped"
    assert findings[0].severity == "warning"
    assert findings[0].path == "tests/test_broken.py"
    assert "skipped" in findings[0].message


def test_run_check_base_reports_integrity_warnings_and_skips_broken_head_test_file(
    tmp_path: Path,
) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": BASIC_ARCH,
            "src/app.py": "def add(a, b):\n    return a + b\n",
            "tests/test_app.py": (
                "def test_add():\n    assert 1 + 1 == 2\n    assert 2 + 2 == 4\n"
            ),
            "tests/test_broken.py": "def test_keep_me():\n    assert True\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(
        repo,
        {
            "tests/test_app.py": "def test_add():\n    assert 1 + 1 == 2\n",
            "tests/test_broken.py": "def test_keep_me(:\n    pass\n",
        },
        "weaken test and break syntax",
    )

    res = run_check(repo, base="main")
    by_rule = [(f.rule_id, f.severity, f.path) for f in res.evaluation.findings]
    assert ("test-fewer-assertions", "warning", "tests/test_app.py") in by_rule
    assert ("test-integrity-skipped", "warning", "tests/test_broken.py") in by_rule
    assert not any(f.rule_id == "test-deleted" for f in res.evaluation.findings)
    # Blocking syntax-error still fails the check, while integrity rules themselves are warnings.
    assert ("syntax-error", "blocking", "tests/test_broken.py") in by_rule


def test_check_base_passes_with_warnings_only_for_test_integrity(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": BASIC_ARCH,
            "src/app.py": "def add(a, b):\n    return a + b\n",
            "tests/test_app.py": (
                "def test_add():\n    assert 1 + 1 == 2\n    assert 2 + 2 == 4\n"
            ),
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(
        repo,
        {"tests/test_app.py": "def test_add():\n    assert 1 + 1 == 2\n"},
        "remove assertion",
    )

    res = run_check(repo, base="main")
    assert res.evaluation.passed is True
    assert [(f.rule_id, f.severity, f.path, f.line) for f in res.evaluation.findings] == [
        ("test-fewer-assertions", "warning", "tests/test_app.py", 1),
    ]


def test_never_executes_test_code_and_handles_recursion_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ast as stdlib_ast

    sentinel = tmp_path / "should_not_exist"
    malicious = (
        f"import pathlib\n"
        f"pathlib.Path({str(sentinel)!r}).write_text('pwned')\n"
        "def test_bomb():\n    assert True\n"
    )
    facts = extract_suite_facts(malicious.encode("utf-8"), "tests/test_safe.py")
    assert not sentinel.exists()
    assert len(facts.functions) == 1

    real_dump = stdlib_ast.dump

    def boom(node: stdlib_ast.AST, *args, **kwargs) -> str:
        if any(
            isinstance(n, stdlib_ast.Constant) and n.value == "DEEP"
            for n in stdlib_ast.walk(node)
        ):
            raise RecursionError("simulated depth")
        return real_dump(node, *args, **kwargs)

    monkeypatch.setattr(stdlib_ast, "dump", boom)
    src = "def test_deep():\n    x = 'DEEP'\n    assert x\n\ndef test_ok():\n    assert True\n"
    facts_deep = extract_suite_facts(src.encode("utf-8"), "tests/test_deep.py")
    assert facts_deep.parse_failed is False
    assert [f.name for f in facts_deep.functions] == ["test_ok"]


def test_counts_pytest_warns_and_deprecated_call_with_aliases_no_double_count() -> None:
    base = [
        (
            "tests/test_warns.py",
            """\
import pytest
import pytest as pt
from pytest import warns as w, deprecated_call as dc

def test_warns_and_deprecated():
    with pytest.warns(UserWarning):
        trigger()
    with pt.deprecated_call():
        old_fn()
    with w(DeprecationWarning):
        old_fn2()
    with dc():
        old_fn3()
""",
        )
    ]
    base_facts = extract_suite_facts(base[0][1].encode("utf-8"), base[0][0])
    assert base_facts.functions[0].assertion_count == 4

    head = [
        (
            "tests/test_warns.py",
            """\
import pytest
import pytest as pt
from pytest import warns as w, deprecated_call as dc

def test_warns_and_deprecated():
    with pytest.warns(UserWarning):
        trigger()
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.path, f.line) for f in findings] == [
        ("test-fewer-assertions", "tests/test_warns.py", 5),
    ]
    assert "(4 -> 1)" in findings[0].message


def test_counts_mock_assertion_methods_on_any_object_and_ignores_other_assert_prefix() -> None:
    src = """\
def test_mocks(m, obj):
    m.assert_called()
    m.assert_called_once()
    m.assert_called_with(1)
    m.assert_called_once_with(1, a=2)
    m.assert_any_call(1)
    m.assert_has_calls([])
    m.assert_not_called()
    obj.client.send.assert_awaited()
    obj.client.send.assert_awaited_once()
    obj.client.send.assert_awaited_with(1)
    obj.client.send.assert_awaited_once_with(1)
    obj.client.send.assert_any_await(1)
    obj.client.send.assert_has_awaits([])
    obj.client.send.assert_not_awaited()
    # Must NOT count unrelated methods merely starting with "assert_".
    obj.assert_custom()
    obj.assert_valid(123)
    helper.assert_state("ok")
"""
    facts = extract_suite_facts(src.encode("utf-8"), "tests/test_mocks.py")
    assert facts.functions[0].assertion_count == 14


def test_removing_mock_assertion_triggers_fewer_assertions_warning() -> None:
    base = [
        (
            "tests/test_mock_drop.py",
            """\
def test_sends(service):
    service.run()
    service.client.assert_called_once()
    service.audit.assert_not_called()
""",
        )
    ]
    head = [
        (
            "tests/test_mock_drop.py",
            """\
def test_sends(service):
    service.run()
    service.client.assert_called_once()
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.path, f.line) for f in findings] == [
        ("test-fewer-assertions", "tests/test_mock_drop.py", 1),
    ]
    assert "(2 -> 1)" in findings[0].message


# --- Bypass 1: Unreachable, constant, and identical-expression assertions ---


def test_unreachable_assertions_are_not_counted() -> None:
    src = """\
import pytest
import unittest

def test_after_return(a, b):
    assert a == 1
    return
    assert b == 2

def test_after_raise(a, b):
    assert a == 1
    raise RuntimeError("stop")
    assert b == 2

def test_after_skip(a, b):
    assert a == 1
    pytest.skip("nope")
    assert b == 2

def test_const_false_if_and_while(a, b, c, d):
    if False:
        assert a == 1
    else:
        assert b == 2
    if 0:
        assert c == 3
    if not True:
        assert d == 4
    while False:
        assert c == 3
    else:
        assert d == 4
    if True:
        assert a == 1
    else:
        assert b == 2

def test_scoped_termination_does_not_kill_siblings(a, b, cond):
    if cond:
        return
    assert a == 1
    try:
        risky()
    except ValueError:
        raise
    assert b == 2

class Case(unittest.TestCase):
    def test_after_skiptest(self):
        a = get_a()
        assert a == 1
        self.skipTest("later")
        assert a == 2

def test_inner_def_return_and_loop_break(a, items):
    def helper():
        return
    for item in items:
        if item:
            break
        assert item == 1
    assert a == 1

def test_importorskip_does_not_terminate(a):
    pytest.importorskip("json")
    assert a == 1

def test_while_false_and_finally(a, b):
    try:
        return
    finally:
        assert a == 1
    assert b == 2
"""
    facts = extract_suite_facts(src.encode("utf-8"), "tests/test_reach.py")
    counts = {f.name: f.assertion_count for f in facts.functions}
    assert counts == {
        "test_after_return": 1,
        "test_after_raise": 1,
        "test_after_skip": 1,
        "test_const_false_if_and_while": 3,
        "test_scoped_termination_does_not_kill_siblings": 2,
        "test_after_skiptest": 1,
        "test_inner_def_return_and_loop_break": 2,
        "test_importorskip_does_not_terminate": 1,
        "test_while_false_and_finally": 1,
    }


def test_constant_and_identical_expression_assertions_are_not_counted() -> None:
    src = """\
import unittest

def test_constants_and_self_compare(x, y):
    assert True
    assert 1
    assert "non-empty"
    assert not False
    assert False
    assert None
    assert []
    assert [x]
    assert True or x
    assert False and x
    assert x == x
    assert x is x
    assert x <= x
    assert x != x
    assert 1 == 1
    # Valid assertions MUST still count.
    assert x == y
    assert x == 1
    assert get_value() == get_value()
    assert x

class Case(unittest.TestCase):
    def test_unit_trivial(self, x, y):
        self.assertTrue(True)
        self.assertTrue(1)
        self.assertFalse(False)
        self.assertFalse(0)
        self.assertEqual(x, x)
        self.assertEqual(1, 1)
        # Valid assertions MUST still count.
        self.assertTrue(x)
        self.assertFalse(y)
        self.assertEqual(x, y)
        self.assertEqual(get_val(), get_val())
"""
    facts = extract_suite_facts(src.encode("utf-8"), "tests/test_trivial.py")
    counts = {f.name: f.assertion_count for f in facts.functions}
    assert counts == {
        "test_constants_and_self_compare": 4,
        "test_unit_trivial": 4,
    }


def test_replacing_real_assert_with_constant_or_unreachable_warns() -> None:
    base = [
        (
            "tests/test_bypass.py",
            "def test_check(x, y):\n    assert x == y\n    assert x > 0\n",
        )
    ]
    head = [
        (
            "tests/test_bypass.py",
            "def test_check(x, y):\n    assert x == x\n    return\n    assert x > 0\n",
        )
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.severity, f.path, f.line) for f in findings] == [
        ("test-fewer-assertions", "warning", "tests/test_bypass.py", 1),
    ]
    assert "(2 -> 0)" in findings[0].message


# --- Bypass 2: contextlib.suppress and return/break/continue in finally ---


def test_contextlib_suppress_broad_or_assertion_warns() -> None:
    base = [
        (
            "tests/test_sup.py",
            "def test_a():\n    risky()\n\ndef test_b():\n    risky()\n\ndef test_c():\n    risky()\n",
        )
    ]
    head = [
        (
            "tests/test_sup.py",
            """\
import contextlib
import contextlib as cl
from contextlib import suppress as sup

def test_a():
    with contextlib.suppress(AssertionError):
        assert get_x() == 1

def test_b():
    with cl.suppress(ValueError, Exception):
        risky()

def test_c():
    with sup(BaseException):
        risky()

def test_ok_specific():
    with contextlib.suppress(ValueError):
        risky()
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.severity, f.line) for f in findings] == [
        ("test-swallowed-exception", "warning", 6),
        ("test-swallowed-exception", "warning", 10),
        ("test-swallowed-exception", "warning", 14),
    ]


def test_return_break_continue_in_finally_warns_and_allows_nested_loop() -> None:
    base = [
        (
            "tests/test_fin.py",
            "def test_ret():\n    risky()\n\ndef test_brk(items):\n    for x in items:\n        risky(x)\n\ndef test_cont(items):\n    for x in items:\n        risky(x)\n",
        )
    ]
    head = [
        (
            "tests/test_fin.py",
            """\
def test_ret():
    try:
        risky()
    finally:
        return

def test_brk(items):
    for x in items:
        try:
            risky(x)
        finally:
            break

def test_cont(items):
    for x in items:
        try:
            risky(x)
        finally:
            continue

def test_nested_loop_in_finally_ok(items):
    try:
        risky()
    finally:
        for item in items:
            if item:
                break
            continue
        def helper():
            return 1
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.severity, f.line) for f in findings] == [
        ("test-swallowed-exception", "warning", 5),
        ("test-swallowed-exception", "warning", 12),
        ("test-swallowed-exception", "warning", 19),
    ]


# --- Bypass 3: Duplicate test names in one scope (last wins) ---


def test_duplicate_test_name_in_scope_keeps_only_last() -> None:
    base = [
        (
            "tests/test_dup.py",
            """\
def test_same(a, b):
    assert a == 1
    assert b == 2

class TestGroup:
    def test_method(self, a, b):
        assert a == 1
        assert b == 2
""",
        )
    ]
    head = [
        (
            "tests/test_dup.py",
            """\
def test_same(a, b):
    assert a == 1
    assert b == 2

def test_same(a, b):
    pass

class TestGroup:
    def test_method(self, a, b):
        assert a == 1
        assert b == 2

    def test_method(self, a, b):
        assert a == 1
""",
        )
    ]
    head_facts = extract_suite_facts(head[0][1].encode("utf-8"), head[0][0])
    assert [(f.qualname, f.def_line, f.assertion_count) for f in head_facts.functions] == [
        ("test_same", 5, 0),
        ("TestGroup.test_method", 13, 1),
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.severity, f.line) for f in findings] == [
        ("test-fewer-assertions", "warning", 5),
        ("test-fewer-assertions", "warning", 13),
    ]
    assert "(2 -> 0)" in findings[0].message
    assert "(2 -> 1)" in findings[1].message


def test_duplicate_test_class_in_module_scope_keeps_only_last() -> None:
    src = """\
class TestDup:
    def test_old(self, x):
        assert x == 1

class TestDup:
    def test_new(self, x):
        assert x == 2
"""
    facts = extract_suite_facts(src.encode("utf-8"), "tests/test_clsdup.py")
    assert [f.qualname for f in facts.functions] == ["TestDup.test_new"]


# --- Bypass 4: __test__ = False, empty parametrize, local skip alias ---


def test_dunder_test_false_warns_as_skip() -> None:
    base = [
        (
            "tests/test_disable.py",
            """\
def test_mod(x):
    assert x == 1

class TestSuite:
    def test_inner(self, x):
        assert x == 1
""",
        )
    ]
    head = [
        (
            "tests/test_disable.py",
            """\
__test__ = False

def test_mod(x):
    assert x == 1

class TestSuite:
    __test__ = False

    def test_inner(self, x):
        assert x == 1
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert sorted((f.rule_id, f.severity, f.line) for f in findings) == [
        ("test-skip-or-xfail-added", "warning", 1),
        ("test-skip-or-xfail-added", "warning", 7),
    ]


def test_empty_parametrize_warns_as_skip() -> None:
    base = [
        (
            "tests/test_param.py",
            """\
import pytest

@pytest.mark.parametrize("x", [1, 2])
def test_one(x):
    assert x > 0

def test_two(y):
    assert y > 0

def test_three(z):
    assert z > 0
""",
        )
    ]
    head = [
        (
            "tests/test_param.py",
            """\
import pytest

@pytest.mark.parametrize("x", [])
def test_one(x):
    assert x > 0

@pytest.mark.parametrize("y", argvalues=())
def test_two(y):
    assert y > 0

@pytest.mark.parametrize("z", list())
def test_three(z):
    assert z > 0
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.severity, f.line) for f in findings] == [
        ("test-skip-or-xfail-added", "warning", 3),
        ("test-skip-or-xfail-added", "warning", 7),
        ("test-skip-or-xfail-added", "warning", 11),
    ]


def test_skip_marker_assigned_to_local_alias_warns_when_applied() -> None:
    base = [
        (
            "tests/test_alias.py",
            """\
import pytest

def test_a(x):
    assert x == 1

def test_b(x):
    assert x == 2

def test_c(x):
    assert x == 3

def test_d(x):
    assert x == 4
""",
        )
    ]
    head = [
        (
            "tests/test_alias.py",
            """\
import pytest

skip_it = pytest.mark.skip(reason="later")
my_skip = pytest.mark.skip
m = pytest.mark
unused_skip = pytest.mark.skip(reason="unused")

@skip_it
def test_a(x):
    assert x == 1

@my_skip(reason="nope")
def test_b(x):
    assert x == 2

@m.skipif(True, reason="cond")
def test_c(x):
    assert x == 3

def test_d(x):
    pskip = pytest.skip
    pskip("runtime")
    assert x == 4
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert sorted((f.rule_id, f.severity, f.line) for f in findings) == [
        ("test-fewer-assertions", "warning", 20),
        ("test-skip-or-xfail-added", "warning", 8),
        ("test-skip-or-xfail-added", "warning", 12),
        ("test-skip-or-xfail-added", "warning", 16),
        ("test-skip-or-xfail-added", "warning", 22),
    ]


# --- Bypass 5: pytest.raises broadened to Exception or BaseException ---


def test_pytest_raises_broadened_warns_only_for_existing_tests() -> None:
    base = [
        (
            "tests/test_raises_broad.py",
            """\
import pytest

def test_broaden_exc():
    with pytest.raises(ValueError):
        parse("bad")

def test_broaden_base():
    with pytest.raises(KeyError):
        lookup("missing")

def test_broaden_tuple():
    with pytest.raises((ValueError, TypeError)):
        run()

def test_already_broad():
    with pytest.raises(Exception):
        run()
""",
        )
    ]
    head = [
        (
            "tests/test_raises_broad.py",
            """\
import pytest

def test_broaden_exc():
    with pytest.raises(Exception):
        parse("bad")

def test_broaden_base():
    with pytest.raises(BaseException):
        lookup("missing")

def test_broaden_tuple():
    with pytest.raises((ValueError, Exception)):
        run()

def test_already_broad():
    with pytest.raises(Exception):
        run()

def test_brand_new_broad():
    with pytest.raises(Exception):
        run()
""",
        )
    ]
    findings = _diff_facts(base, head)
    assert [(f.rule_id, f.severity, f.line) for f in findings] == [
        ("test-broad-pytest-raises", "warning", 4),
        ("test-broad-pytest-raises", "warning", 8),
        ("test-broad-pytest-raises", "warning", 12),
    ]


# --- Bypass 6: pytest config / conftest.py collection-affecting changes ---


def test_run_check_base_warns_on_collection_affecting_config_changes(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": BASIC_ARCH,
            "src/app.py": "def add(a, b):\n    return a + b\n",
            "tests/conftest.py": "import pytest\n\n@pytest.fixture\ndef val():\n    return 1\n",
            "pytest.ini": "[pytest]\ntestpaths = tests\n",
            "tox.ini": "[tox]\nenvlist = py311\n\n[pytest]\npython_files = test_*.py\n",
            "setup.cfg": "[metadata]\nname = demo\n\n[tool:pytest]\nnorecursedirs = build\n",
            "pyproject.toml": (
                '[project]\nname = "demo"\n\n'
                '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
            ),
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(
        repo,
        {
            "tests/conftest.py": (
                "import pytest\n\n"
                "collect_ignore = ['test_skip.py']\n\n"
                "@pytest.fixture\ndef val():\n    return 2\n"
            ),
            "pytest.ini": "[pytest]\ntestpaths = tests\naddopts = --deselect tests/test_a.py\n",
            "tox.ini": "[tox]\nenvlist = py312\n\n[pytest]\npython_files = test_none_*.py\n",
            "setup.cfg": "[metadata]\nname = demo2\n\n[tool:pytest]\nnorecursedirs = build tests\n",
            "pyproject.toml": (
                '[project]\nname = "demo2"\n\n'
                '[tool.pytest.ini_options]\ntestpaths = ["other"]\n'
            ),
        },
        "change pytest collection configs",
    )

    res = run_check(repo, base="main")
    assert res.evaluation.passed is True
    cfg_findings = [f for f in res.evaluation.findings if f.rule_id == "test-config-changed"]
    assert sorted((f.severity, f.path) for f in cfg_findings) == [
        ("warning", "pyproject.toml"),
        ("warning", "pytest.ini"),
        ("warning", "setup.cfg"),
        ("warning", "tests/conftest.py"),
        ("warning", "tox.ini"),
    ]


def test_run_check_base_ignores_non_collection_config_edits(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": BASIC_ARCH,
            "src/app.py": "def add(a, b):\n    return a + b\n",
            "tests/conftest.py": "import pytest\n\n@pytest.fixture\ndef val():\n    return 1\n",
            "setup.cfg": "[metadata]\nname = demo\n\n[tool:pytest]\ntestpaths = tests\n",
            "pyproject.toml": (
                '[project]\nname = "demo"\n\n'
                '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
            ),
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(
        repo,
        {
            "tests/conftest.py": "import pytest\n\n@pytest.fixture\ndef val():\n    return 2\n",
            "setup.cfg": "[metadata]\nname = demo-renamed\n\n[tool:pytest]\ntestpaths = tests\n",
            "pyproject.toml": (
                '[project]\nname = "demo-renamed"\n\n'
                '[tool.pytest.ini_options]\ntestpaths = ["tests"]\n'
            ),
        },
        "benign fixture and metadata edits",
    )

    res = run_check(repo, base="main")
    assert res.evaluation.passed is True
    assert not any(f.rule_id == "test-config-changed" for f in res.evaluation.findings)


