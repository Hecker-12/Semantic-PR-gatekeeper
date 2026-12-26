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

def test_plain():
    assert 1 == 1
    assert 2 == 2

def test_raises():
    with pt.raises(ValueError):
        int("x")
    with raises(KeyError):
        {}["a"]

class SampleCase(unittest.TestCase):
    def test_unit(self):
        self.assertEqual(1, 1)
        self.assertTrue(True)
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

def test_plain():
    assert 1 == 1

def test_raises():
    with pt.raises(ValueError):
        int("x")

class SampleCase(unittest.TestCase):
    def test_unit(self):
        self.assertEqual(1, 1)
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

