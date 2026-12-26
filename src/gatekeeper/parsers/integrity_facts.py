"""Deterministic stdlib `ast` extractor for Python test integrity facts.

Strictly static analysis: never executes or imports target source code.
"""

from __future__ import annotations

import ast
import configparser
import hashlib
import json
import tomllib
import warnings
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _FactsModel(BaseModel):
    """Base frozen Pydantic v2 model forbidding unexpected fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class SkipXfailSite(_FactsModel):
    """A skip or xfail decorator, call, or module-level pytestmark."""

    kind: Literal["skip", "xfail"]
    line: int = Field(ge=1)
    label: str


class SwallowHandlerSite(_FactsModel):
    """An exception handler, suppress call, or finally jump that swallows errors."""

    line: int = Field(ge=1)
    label: str


class BroadRaisesSite(_FactsModel):
    """A pytest.raises call catching Exception or BaseException."""

    line: int = Field(ge=1)
    label: str


class SuiteFunctionFacts(_FactsModel):
    """Integrity facts extracted from a single test function or method."""

    path: str
    qualname: str
    name: str
    def_line: int = Field(ge=1)
    body_fingerprint: str
    assertion_count: int = Field(ge=0)
    skip_xfail_sites: tuple[SkipXfailSite, ...] = ()
    swallow_handlers: tuple[SwallowHandlerSite, ...] = ()
    broad_raises_sites: tuple[BroadRaisesSite, ...] = ()


class SuiteClassFacts(_FactsModel):
    """Class-level skip/xfail markers on a pytest or unittest test class."""

    path: str
    qualname: str
    def_line: int = Field(ge=1)
    skip_xfail_sites: tuple[SkipXfailSite, ...] = ()


class SuiteFileFacts(_FactsModel):
    """All test integrity facts extracted from a single test file."""

    path: str
    parse_failed: bool = False
    functions: tuple[SuiteFunctionFacts, ...] = ()
    classes: tuple[SuiteClassFacts, ...] = ()
    module_skip_xfail: tuple[SkipXfailSite, ...] = ()


class PytestConfigFacts(_FactsModel):
    """Collection-affecting facts extracted from conftest.py or pytest config files."""

    path: str
    kind: Literal["conftest", "ini", "pyproject"]
    parse_failed: bool = False
    entries: tuple[tuple[str, str], ...] = ()
    line_by_key: tuple[tuple[str, int], ...] = ()


_UNITTEST_TESTCASE_BASES = frozenset(
    {
        "TestCase",
        "IsolatedAsyncioTestCase",
        "unittest.TestCase",
        "unittest.IsolatedAsyncioTestCase",
        "unittest.case.TestCase",
        "unittest.async_case.IsolatedAsyncioTestCase",
    }
)

_PYTEST_ASSERT_CALLS = frozenset({"raises", "warns", "deprecated_call"})
_PYTEST_SKIP_CALLS = frozenset({"skip", "importorskip"})
_PYTEST_UNCONDITIONAL_SKIP_CALLS = frozenset({"skip"})
_PYTEST_XFAIL_CALLS = frozenset({"xfail"})
_PYTEST_SKIP_MARKS = frozenset({"skip", "skipif"})
_PYTEST_XFAIL_MARKS = frozenset({"xfail"})
_UNITTEST_SKIP_DECS = frozenset({"skip", "skipIf", "skipUnless"})
_UNITTEST_XFAIL_DECS = frozenset({"expectedFailure"})

_MOCK_ASSERT_EXACT = frozenset(
    {
        "assert_any_call",
        "assert_has_calls",
        "assert_not_called",
        "assert_any_await",
        "assert_has_awaits",
        "assert_not_awaited",
    }
)
_MOCK_ASSERT_PREFIXES = ("assert_called", "assert_awaited")

_BROAD_EXC_NAMES = frozenset(
    {
        "Exception",
        "BaseException",
        "builtins.Exception",
        "builtins.BaseException",
    }
)

_ALWAYS_SWALLOW_EXC_NAMES = frozenset(
    {
        "AssertionError",
        "builtins.AssertionError",
        *_BROAD_EXC_NAMES,
    }
)

_IMPURE_EXPR_NODES = (
    ast.Call,
    ast.Await,
    ast.Yield,
    ast.YieldFrom,
    ast.NamedExpr,
)

_PYTEST_CONFIG_FILENAMES = frozenset(
    {"conftest.py", "pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml"}
)

_COLLECTION_HOOK_NAMES = frozenset(
    {
        "pytest_ignore_collect",
        "pytest_collect_file",
        "pytest_collect_directory",
        "pytest_collection_modifyitems",
        "pytest_collection_finish",
        "pytest_generate_tests",
        "pytest_pycollect_makeitem",
        "pytest_pycollect_makemodule",
        "pytest_itemcollected",
        "pytest_deselected",
        "pytest_configure",
        "pytest_addoption",
        "pytest_cmdline_main",
        "pytest_runtest_setup",
    }
)

_COLLECTION_CONFTEST_VARS = frozenset(
    {"collect_ignore", "collect_ignore_glob", "pytest_plugins", "pytestmark"}
)

_COLLECTION_INI_KEYS = frozenset(
    {
        "testpaths",
        "norecursedirs",
        "python_files",
        "python_classes",
        "python_functions",
        "addopts",
        "pythonpath",
        "consider_namespace_packages",
        "empty_parameter_set_mark",
        "collect_imported_tests",
        "markers",
        "usefixtures",
        "required_plugins",
    }
)


@dataclass
class _ImportAliases:
    pytest_modules: set[str] = field(default_factory=lambda: {"pytest"})
    unittest_modules: set[str] = field(default_factory=lambda: {"unittest"})
    contextlib_modules: set[str] = field(default_factory=lambda: {"contextlib"})
    mark_objs: set[str] = field(default_factory=set)
    pytest_assert_names: set[str] = field(default_factory=set)
    pytest_raises_names: set[str] = field(default_factory=set)
    pytest_fail_names: set[str] = field(default_factory=set)
    pytest_skip_names: set[str] = field(default_factory=set)
    pytest_unconditional_skip_names: set[str] = field(default_factory=set)
    pytest_xfail_names: set[str] = field(default_factory=set)
    unittest_skip_names: set[str] = field(default_factory=set)
    unittest_xfail_names: set[str] = field(default_factory=set)
    suppress_names: set[str] = field(default_factory=set)
    skip_mark_aliases: dict[str, str] = field(default_factory=dict)
    xfail_mark_aliases: dict[str, str] = field(default_factory=dict)
    parametrize_aliases: set[str] = field(default_factory=set)

    def copy(self) -> _ImportAliases:
        return _ImportAliases(
            pytest_modules=set(self.pytest_modules),
            unittest_modules=set(self.unittest_modules),
            contextlib_modules=set(self.contextlib_modules),
            mark_objs=set(self.mark_objs),
            pytest_assert_names=set(self.pytest_assert_names),
            pytest_raises_names=set(self.pytest_raises_names),
            pytest_fail_names=set(self.pytest_fail_names),
            pytest_skip_names=set(self.pytest_skip_names),
            pytest_unconditional_skip_names=set(self.pytest_unconditional_skip_names),
            pytest_xfail_names=set(self.pytest_xfail_names),
            unittest_skip_names=set(self.unittest_skip_names),
            unittest_xfail_names=set(self.unittest_xfail_names),
            suppress_names=set(self.suppress_names),
            skip_mark_aliases=dict(self.skip_mark_aliases),
            xfail_mark_aliases=dict(self.xfail_mark_aliases),
            parametrize_aliases=set(self.parametrize_aliases),
        )


def is_test_file_path(rel_path: str) -> bool:
    """Return True if a repo-relative POSIX path follows pytest/unittest test naming."""
    name = PurePosixPath(rel_path).name
    if name == "conftest.py" or not name.endswith(".py"):
        return False
    return name.startswith("test_") or name.endswith("_test.py")


def is_pytest_config_path(rel_path: str) -> bool:
    """Return True if a repo-relative POSIX path is conftest.py or a pytest config file."""
    return PurePosixPath(rel_path).name in _PYTEST_CONFIG_FILENAMES


def _dotted_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted_name(node.value)
        if parent is None:
            return None
        return f"{parent}.{node.attr}"
    return None


def _is_mark_obj_expr(expr: ast.expr, aliases: _ImportAliases) -> bool:
    dotted = _dotted_name(expr)
    if dotted is None:
        return False
    parts = dotted.split(".")
    if len(parts) == 1:
        return parts[0] in aliases.mark_objs
    if len(parts) == 2:
        return parts[0] in aliases.pytest_modules and parts[1] == "mark"
    return False


def _is_parametrize_target(target: ast.expr, aliases: _ImportAliases) -> bool:
    dotted = _dotted_name(target)
    if dotted is None:
        return False
    parts = dotted.split(".")
    if len(parts) == 1:
        return parts[0] in aliases.parametrize_aliases
    if len(parts) == 2:
        return parts[0] in aliases.mark_objs and parts[1] == "parametrize"
    if len(parts) == 3:
        return (
            parts[0] in aliases.pytest_modules
            and parts[1] == "mark"
            and parts[2] == "parametrize"
        )
    return False


def _is_empty_collection_expr(expr: ast.expr) -> bool:
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
        return len(expr.elts) == 0
    if (
        isinstance(expr, ast.Call)
        and isinstance(expr.func, ast.Name)
        and expr.func.id in ("list", "tuple", "set")
        and len(expr.args) == 0
        and len(expr.keywords) == 0
    ):
        return True
    return False


def _is_empty_parametrize_call(expr: ast.expr, aliases: _ImportAliases) -> bool:
    if not isinstance(expr, ast.Call):
        return False
    if not _is_parametrize_target(expr.func, aliases):
        return False
    argvalues: ast.expr | None = None
    if len(expr.args) >= 2:
        argvalues = expr.args[1]
    else:
        for kw in expr.keywords:
            if kw.arg == "argvalues":
                argvalues = kw.value
                break
    return argvalues is not None and _is_empty_collection_expr(argvalues)


def _classify_marker_expr(expr: ast.expr, aliases: _ImportAliases) -> SkipXfailSite | None:
    """Classify a decorator or pytestmark expression as skip or xfail, if applicable."""
    if _is_empty_parametrize_call(expr, aliases):
        return SkipXfailSite(
            kind="skip",
            line=expr.lineno,
            label="pytest.mark.parametrize (empty)",
        )

    target = expr.func if isinstance(expr, ast.Call) else expr
    dotted = _dotted_name(target)
    if dotted is None:
        return None

    parts = dotted.split(".")
    if len(parts) == 1:
        name = parts[0]
        if name in aliases.unittest_skip_names:
            return SkipXfailSite(kind="skip", line=expr.lineno, label=name)
        if name in aliases.unittest_xfail_names:
            return SkipXfailSite(kind="xfail", line=expr.lineno, label=name)
        if name in aliases.skip_mark_aliases:
            return SkipXfailSite(
                kind="skip",
                line=expr.lineno,
                label=aliases.skip_mark_aliases[name],
            )
        if name in aliases.xfail_mark_aliases:
            return SkipXfailSite(
                kind="xfail",
                line=expr.lineno,
                label=aliases.xfail_mark_aliases[name],
            )
        return None

    if len(parts) == 2:
        root, attr = parts
        if root in aliases.mark_objs:
            if attr in _PYTEST_SKIP_MARKS:
                return SkipXfailSite(kind="skip", line=expr.lineno, label=f"pytest.mark.{attr}")
            if attr in _PYTEST_XFAIL_MARKS:
                return SkipXfailSite(kind="xfail", line=expr.lineno, label=f"pytest.mark.{attr}")
        if root in aliases.unittest_modules:
            if attr in _UNITTEST_SKIP_DECS:
                return SkipXfailSite(kind="skip", line=expr.lineno, label=f"unittest.{attr}")
            if attr in _UNITTEST_XFAIL_DECS:
                return SkipXfailSite(kind="xfail", line=expr.lineno, label=f"unittest.{attr}")
        return None

    if len(parts) == 3:
        root, mid, attr = parts
        if root in aliases.pytest_modules and mid == "mark":
            if attr in _PYTEST_SKIP_MARKS:
                return SkipXfailSite(kind="skip", line=expr.lineno, label=f"pytest.mark.{attr}")
            if attr in _PYTEST_XFAIL_MARKS:
                return SkipXfailSite(kind="xfail", line=expr.lineno, label=f"pytest.mark.{attr}")
    return None


def _extend_aliases_from_stmts(
    stmts: list[ast.stmt],
    aliases: _ImportAliases,
) -> _ImportAliases:
    """Resolve local variable aliases for skip/xfail markers, mark, and skip callables."""
    assignments: list[tuple[str, ast.expr]] = []
    for stmt in stmts:
        if isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id not in ("pytestmark", "__test__"):
                    assignments.append((target.id, stmt.value))
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            if isinstance(stmt.target, ast.Name) and stmt.target.id not in (
                "pytestmark",
                "__test__",
            ):
                assignments.append((stmt.target.id, stmt.value))

    if not assignments:
        return aliases

    out = aliases.copy()
    for _ in range(4):
        changed = False
        for name, value in assignments:
            if name not in out.mark_objs and _is_mark_obj_expr(value, out):
                out.mark_objs.add(name)
                changed = True
                continue
            if name not in out.parametrize_aliases and _is_parametrize_target(value, out):
                out.parametrize_aliases.add(name)
                changed = True
                continue

            marker_site = _classify_marker_expr(value, out)
            if marker_site is not None:
                if marker_site.kind == "skip" and name not in out.skip_mark_aliases:
                    out.skip_mark_aliases[name] = marker_site.label
                    changed = True
                    continue
                if marker_site.kind == "xfail" and name not in out.xfail_mark_aliases:
                    out.xfail_mark_aliases[name] = marker_site.label
                    changed = True
                    continue

            dotted = _dotted_name(value)
            if dotted is not None:
                parts = dotted.split(".")
                if len(parts) == 1:
                    src = parts[0]
                    if src in out.pytest_skip_names and name not in out.pytest_skip_names:
                        out.pytest_skip_names.add(name)
                        changed = True
                    if (
                        src in out.pytest_unconditional_skip_names
                        and name not in out.pytest_unconditional_skip_names
                    ):
                        out.pytest_unconditional_skip_names.add(name)
                        changed = True
                    if src in out.pytest_xfail_names and name not in out.pytest_xfail_names:
                        out.pytest_xfail_names.add(name)
                        changed = True
                    if src in out.suppress_names and name not in out.suppress_names:
                        out.suppress_names.add(name)
                        changed = True
                elif len(parts) == 2:
                    root, attr = parts
                    if root in out.pytest_modules:
                        if attr in _PYTEST_SKIP_CALLS and name not in out.pytest_skip_names:
                            out.pytest_skip_names.add(name)
                            changed = True
                        if (
                            attr in _PYTEST_UNCONDITIONAL_SKIP_CALLS
                            and name not in out.pytest_unconditional_skip_names
                        ):
                            out.pytest_unconditional_skip_names.add(name)
                            changed = True
                        if attr in _PYTEST_XFAIL_CALLS and name not in out.pytest_xfail_names:
                            out.pytest_xfail_names.add(name)
                            changed = True
                    elif root in out.contextlib_modules and attr == "suppress":
                        if name not in out.suppress_names:
                            out.suppress_names.add(name)
                            changed = True
        if not changed:
            break
    return out


def _collect_aliases(module: ast.Module) -> _ImportAliases:
    aliases = _ImportAliases()
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            for alias in node.names:
                local = alias.asname or alias.name.split(".")[0]
                if alias.name == "pytest":
                    aliases.pytest_modules.add(local)
                elif alias.name == "unittest":
                    aliases.unittest_modules.add(local)
                elif alias.name == "contextlib":
                    aliases.contextlib_modules.add(local)
        elif isinstance(node, ast.ImportFrom):
            if node.level != 0 or not node.module:
                continue
            if node.module == "pytest":
                for alias in node.names:
                    local = alias.asname or alias.name
                    if alias.name == "mark":
                        aliases.mark_objs.add(local)
                    elif alias.name in _PYTEST_ASSERT_CALLS:
                        aliases.pytest_assert_names.add(local)
                        if alias.name == "raises":
                            aliases.pytest_raises_names.add(local)
                    elif alias.name == "fail":
                        aliases.pytest_fail_names.add(local)
                    elif alias.name in _PYTEST_SKIP_CALLS:
                        aliases.pytest_skip_names.add(local)
                        if alias.name in _PYTEST_UNCONDITIONAL_SKIP_CALLS:
                            aliases.pytest_unconditional_skip_names.add(local)
                    elif alias.name in _PYTEST_XFAIL_CALLS:
                        aliases.pytest_xfail_names.add(local)
            elif node.module == "unittest":
                for alias in node.names:
                    local = alias.asname or alias.name
                    if alias.name in _UNITTEST_SKIP_DECS:
                        aliases.unittest_skip_names.add(local)
                    elif alias.name in _UNITTEST_XFAIL_DECS:
                        aliases.unittest_xfail_names.add(local)
            elif node.module == "contextlib":
                for alias in node.names:
                    local = alias.asname or alias.name
                    if alias.name == "suppress":
                        aliases.suppress_names.add(local)
    return _extend_aliases_from_stmts(module.body, aliases)


def _is_test_class(cls_node: ast.ClassDef) -> bool:
    if cls_node.name.startswith("Test"):
        return True
    for base in cls_node.bases:
        dotted = _dotted_name(base)
        if dotted is not None and dotted in _UNITTEST_TESTCASE_BASES:
            return True
    return False


def _strip_docstring(stmts: list[ast.stmt]) -> list[ast.stmt]:
    if (
        stmts
        and isinstance(stmts[0], ast.Expr)
        and isinstance(stmts[0].value, ast.Constant)
        and isinstance(stmts[0].value.value, str)
    ):
        return stmts[1:]
    return stmts


def _fingerprint_body(stmts: list[ast.stmt]) -> str:
    stripped = _strip_docstring(stmts)
    wrapper = ast.Module(body=stripped, type_ignores=[])
    dumped = ast.dump(wrapper, annotate_fields=True, include_attributes=False)
    return hashlib.sha256(dumped.encode("utf-8")).hexdigest()


def _const_bool(expr: ast.expr) -> bool | None:
    """Evaluate pure constant truthiness, or return None if not statically constant."""
    if isinstance(expr, ast.Constant):
        return bool(expr.value)
    if isinstance(expr, ast.UnaryOp):
        if isinstance(expr.op, ast.Not):
            inner = _const_bool(expr.operand)
            return None if inner is None else (not inner)
        if (
            isinstance(expr.operand, ast.Constant)
            and isinstance(expr.operand.value, (int, float, bool))
            and not isinstance(expr.operand.value, str)
        ):
            val = expr.operand.value
            if isinstance(expr.op, ast.UAdd):
                return bool(+val)
            if isinstance(expr.op, ast.USub):
                return bool(-val)
            if isinstance(expr.op, ast.Invert) and isinstance(val, int):
                return bool(~val)
        return None
    if isinstance(expr, ast.BoolOp):
        results = [_const_bool(v) for v in expr.values]
        if isinstance(expr.op, ast.And):
            if any(r is False for r in results):
                return False
            if all(r is True for r in results):
                return True
            return None
        if isinstance(expr.op, ast.Or):
            if any(r is True for r in results):
                return True
            if all(r is False for r in results):
                return False
            return None
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
        if len(expr.elts) == 0:
            return False
        if any(not isinstance(elt, ast.Starred) for elt in expr.elts):
            return True
        return None
    if isinstance(expr, ast.Dict):
        if len(expr.keys) == 0:
            return False
        if any(key is not None for key in expr.keys):
            return True
        return None
    return None


def _contains_impure_expr(expr: ast.AST) -> bool:
    return any(isinstance(node, _IMPURE_EXPR_NODES) for node in ast.walk(expr))


def _is_identical_pure_expr(left: ast.expr, right: ast.expr) -> bool:
    if _contains_impure_expr(left) or _contains_impure_expr(right):
        return False
    return ast.dump(left, annotate_fields=True, include_attributes=False) == ast.dump(
        right,
        annotate_fields=True,
        include_attributes=False,
    )


def _is_trivial_assert_expr(expr: ast.expr) -> bool:
    """Return True for constant asserts or pure comparisons of two identical expressions."""
    if _const_bool(expr) is not None:
        return True
    if isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.Not):
        return _is_trivial_assert_expr(expr.operand)
    if isinstance(expr, ast.Compare) and len(expr.ops) == 1:
        return _is_identical_pure_expr(expr.left, expr.comparators[0])
    return False


def _is_pytest_assert_call(call: ast.Call, aliases: _ImportAliases) -> bool:
    """Return True for pytest.raises, pytest.warns, or pytest.deprecated_call (incl. aliases)."""
    if isinstance(call.func, ast.Name):
        return call.func.id in aliases.pytest_assert_names
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
        return (
            call.func.value.id in aliases.pytest_modules
            and call.func.attr in _PYTEST_ASSERT_CALLS
        )
    return False


def _is_pytest_raises_call(call: ast.Call, aliases: _ImportAliases) -> bool:
    if isinstance(call.func, ast.Name):
        return call.func.id in aliases.pytest_raises_names
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
        return call.func.value.id in aliases.pytest_modules and call.func.attr == "raises"
    return False


def _is_mock_assert_call(call: ast.Call) -> bool:
    """Return True for stdlib unittest.mock assertion method calls on any object."""
    if not isinstance(call.func, ast.Attribute):
        return False
    attr = call.func.attr
    return attr in _MOCK_ASSERT_EXACT or attr.startswith(_MOCK_ASSERT_PREFIXES)


def _is_pytest_fail_call(call: ast.Call, aliases: _ImportAliases) -> bool:
    if isinstance(call.func, ast.Name):
        return call.func.id in aliases.pytest_fail_names
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
        return call.func.value.id in aliases.pytest_modules and call.func.attr == "fail"
    return False


def _is_self_method_call(call: ast.Call, name: str) -> bool:
    return (
        isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id in ("self", "cls")
        and call.func.attr == name
    )


def _is_trivial_unittest_assert(call: ast.Call) -> bool:
    """Return True for constant assertTrue/assertFalse or identical-arg assertEqual."""
    if not (
        isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id in ("self", "cls")
    ):
        return False
    attr = call.func.attr
    if attr in ("assertTrue", "assertFalse"):
        arg: ast.expr | None = call.args[0] if call.args else None
        if arg is None:
            for kw in call.keywords:
                if kw.arg == "expr":
                    arg = kw.value
                    break
        return arg is not None and _const_bool(arg) is not None
    if attr == "assertEqual":
        first: ast.expr | None = call.args[0] if len(call.args) >= 1 else None
        second: ast.expr | None = call.args[1] if len(call.args) >= 2 else None
        for kw in call.keywords:
            if kw.arg == "first" and first is None:
                first = kw.value
            elif kw.arg == "second" and second is None:
                second = kw.value
        return (
            first is not None
            and second is not None
            and _is_identical_pure_expr(first, second)
        )
    return False


def _is_unittest_assert_call(call: ast.Call) -> bool:
    return (
        isinstance(call.func, ast.Attribute)
        and isinstance(call.func.value, ast.Name)
        and call.func.value.id in ("self", "cls")
        and call.func.attr.startswith("assert")
        and not call.func.attr.startswith("assert_")
        and len(call.func.attr) > len("assert")
    )


def _is_assertion_call(call: ast.Call, aliases: _ImportAliases) -> bool:
    return (
        _is_pytest_assert_call(call, aliases)
        or _is_unittest_assert_call(call)
        or _is_mock_assert_call(call)
    )


def _classify_skip_call(call: ast.Call, aliases: _ImportAliases) -> SkipXfailSite | None:
    """Classify a call inside a test body as a skip or xfail call, if applicable."""
    if isinstance(call.func, ast.Name):
        if call.func.id in aliases.pytest_skip_names:
            return SkipXfailSite(kind="skip", line=call.lineno, label=call.func.id)
        if call.func.id in aliases.pytest_xfail_names:
            return SkipXfailSite(kind="xfail", line=call.lineno, label=call.func.id)
        return None
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
        root, attr = call.func.value.id, call.func.attr
        if root in aliases.pytest_modules:
            if attr in _PYTEST_SKIP_CALLS:
                return SkipXfailSite(kind="skip", line=call.lineno, label=f"pytest.{attr}")
            if attr in _PYTEST_XFAIL_CALLS:
                return SkipXfailSite(kind="xfail", line=call.lineno, label=f"pytest.{attr}")
        if _is_self_method_call(call, "skipTest"):
            return SkipXfailSite(kind="skip", line=call.lineno, label="self.skipTest")
    return None


def _is_unconditional_skip_call(call: ast.Call, aliases: _ImportAliases) -> bool:
    """Return True if call unconditionally skips the current test (excludes importorskip)."""
    if isinstance(call.func, ast.Name):
        return call.func.id in aliases.pytest_unconditional_skip_names
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
        root, attr = call.func.value.id, call.func.attr
        if root in aliases.pytest_modules and attr in _PYTEST_UNCONDITIONAL_SKIP_CALLS:
            return True
        if _is_self_method_call(call, "skipTest"):
            return True
    return False


def _is_contextlib_suppress_call(call: ast.Call, aliases: _ImportAliases) -> bool:
    if isinstance(call.func, ast.Name):
        return call.func.id in aliases.suppress_names
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name):
        return (
            call.func.value.id in aliases.contextlib_modules
            and call.func.attr == "suppress"
        )
    return False


def _classify_broad_suppress(call: ast.Call, aliases: _ImportAliases) -> SwallowHandlerSite | None:
    if not _is_contextlib_suppress_call(call, aliases) or not call.args:
        return None
    names: list[str] = []
    for arg in call.args:
        dotted = _dotted_name(arg)
        names.append(dotted if dotted is not None else "<expr>")
    if any(name in _ALWAYS_SWALLOW_EXC_NAMES for name in names):
        joined = ", ".join(names)
        return SwallowHandlerSite(
            line=call.lineno,
            label=f"contextlib.suppress({joined})",
        )
    return None


def _classify_broad_raises(call: ast.Call, aliases: _ImportAliases) -> BroadRaisesSite | None:
    if not _is_pytest_raises_call(call, aliases):
        return None
    expected: ast.expr | None = call.args[0] if call.args else None
    if expected is None:
        for kw in call.keywords:
            if kw.arg == "expected_exception":
                expected = kw.value
                break
    if expected is None:
        return None
    names = _caught_type_names(expected)
    if any(name in _BROAD_EXC_NAMES for name in names):
        joined = ", ".join(names)
        label = f"pytest.raises(({joined}))" if len(names) > 1 else f"pytest.raises({joined})"
        return BroadRaisesSite(line=call.lineno, label=label)
    return None


def _extract_dunder_test_false(stmts: list[ast.stmt]) -> list[SkipXfailSite]:
    sites: list[SkipXfailSite] = []
    for stmt in stmts:
        targets: list[ast.expr] = []
        value: ast.expr | None = None
        if isinstance(stmt, ast.Assign):
            targets = list(stmt.targets)
            value = stmt.value
        elif isinstance(stmt, ast.AnnAssign) and stmt.value is not None:
            targets = [stmt.target]
            value = stmt.value
        if value is None or _const_bool(value) is not False:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and target.id == "__test__":
                sites.append(
                    SkipXfailSite(kind="skip", line=stmt.lineno, label="__test__ = False")
                )
            elif isinstance(target, ast.Attribute) and target.attr == "__test__":
                dotted = _dotted_name(target) or "__test__"
                sites.append(
                    SkipXfailSite(kind="skip", line=stmt.lineno, label=f"{dotted} = False")
                )
    return sites


def _extract_module_pytestmark(
    module: ast.Module,
    aliases: _ImportAliases,
) -> tuple[SkipXfailSite, ...]:
    sites: list[SkipXfailSite] = []
    for stmt in module.body:
        value: ast.expr | None = None
        if isinstance(stmt, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets):
                value = stmt.value
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id == "pytestmark":
                value = stmt.value
        if value is None:
            continue

        items: list[ast.expr]
        if isinstance(value, (ast.List, ast.Tuple)):
            items = list(value.elts)
        else:
            items = [value]
        for item in items:
            site = _classify_marker_expr(item, aliases)
            if site is not None:
                sites.append(site)
    return tuple(sites)


def _caught_type_names(exc_type: ast.expr | None) -> tuple[str, ...]:
    """Return dotted names listed in an ExceptHandler's type expression."""
    if exc_type is None:
        return ()
    if isinstance(exc_type, ast.Tuple):
        names: list[str] = []
        for elt in exc_type.elts:
            dotted = _dotted_name(elt)
            names.append(dotted if dotted is not None else "<expr>")
        return tuple(names)
    dotted = _dotted_name(exc_type)
    return (dotted,) if dotted is not None else ("<expr>",)


def _is_bare_or_broad_or_assertion(handler: ast.ExceptHandler) -> tuple[bool, str]:
    """Return `(always_swallow, label)` for bare, Exception, BaseException, or AssertionError."""
    if handler.type is None:
        return True, "bare except"
    names = _caught_type_names(handler.type)
    joined = ", ".join(names)
    if any(name in _ALWAYS_SWALLOW_EXC_NAMES for name in names):
        return True, f"except ({joined})" if len(names) > 1 else f"except {joined}"
    return False, f"except ({joined})" if len(names) > 1 else f"except {joined}"


def _handler_reraises_or_asserts(
    handler_body: list[ast.stmt],
    aliases: _ImportAliases,
) -> bool:
    """Return True if a handler body raises, asserts, or calls pytest.fail/self.fail."""
    stack: list[ast.AST] = list(handler_body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, (ast.Raise, ast.Assert)):
            return True
        if isinstance(node, ast.Call):
            if (
                _is_assertion_call(node, aliases)
                or _is_pytest_fail_call(node, aliases)
                or _is_self_method_call(node, "fail")
            ):
                return True
        stack.extend(ast.iter_child_nodes(node))
    return False


def _is_noop_or_bare_return_body(handler_body: list[ast.stmt]) -> bool:
    """Return True if handler body contains only pass, ..., continue, or bare return."""
    effective = _strip_docstring(handler_body)
    if not effective:
        return True
    for stmt in effective:
        if isinstance(stmt, (ast.Pass, ast.Continue)):
            continue
        if isinstance(stmt, ast.Expr) and (
            isinstance(stmt.value, ast.Constant) and stmt.value.value is Ellipsis
        ):
            continue
        if isinstance(stmt, ast.Return) and stmt.value is None:
            continue
        return False
    return True


def _is_unconditional_fail_stmt(stmt: ast.stmt, aliases: _ImportAliases) -> bool:
    """Return True if `stmt` unconditionally fails a test."""
    if isinstance(stmt, ast.Assert):
        if isinstance(stmt.test, ast.Constant) and stmt.test.value is False:
            return True
        return False
    if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
        return _is_pytest_fail_call(stmt.value, aliases) or _is_self_method_call(
            stmt.value, "fail"
        )
    if isinstance(stmt, ast.Raise) and stmt.exc is not None:
        if isinstance(stmt.exc, ast.Name) and stmt.exc.id in (
            "AssertionError",
            "builtins.AssertionError",
        ):
            return True
        if isinstance(stmt.exc, ast.Call):
            dotted = _dotted_name(stmt.exc.func)
            if dotted in ("AssertionError", "builtins.AssertionError"):
                return True
    return False


def _try_ends_with_unconditional_fail(
    try_body: list[ast.stmt],
    aliases: _ImportAliases,
) -> bool:
    return bool(try_body) and _is_unconditional_fail_stmt(try_body[-1], aliases)


def _find_finally_jumps(finalbody: list[ast.stmt]) -> list[SwallowHandlerSite]:
    """Find return statements and escaping break/continue inside a finally block."""
    sites: list[SwallowHandlerSite] = []

    def _visit(node: ast.AST, in_nested_loop: bool) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        if isinstance(node, ast.Return):
            sites.append(SwallowHandlerSite(line=node.lineno, label="return in finally"))
            return
        if isinstance(node, ast.Break):
            if not in_nested_loop:
                sites.append(SwallowHandlerSite(line=node.lineno, label="break in finally"))
            return
        if isinstance(node, ast.Continue):
            if not in_nested_loop:
                sites.append(SwallowHandlerSite(line=node.lineno, label="continue in finally"))
            return
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            for stmt in node.body:
                _visit(stmt, True)
            for stmt in node.orelse:
                _visit(stmt, in_nested_loop)
            return
        for child in ast.iter_child_nodes(node):
            _visit(child, in_nested_loop)

    for stmt in finalbody:
        _visit(stmt, False)
    return sites


def _analyze_function_body(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: _ImportAliases,
) -> tuple[int, list[SkipXfailSite], list[SwallowHandlerSite], list[BroadRaisesSite]]:
    """Count reachable non-trivial assertions and collect skip/swallow/broad-raises facts."""
    assertion_count = 0
    skip_xfail: list[SkipXfailSite] = []
    swallows: list[SwallowHandlerSite] = []
    broad_raises: list[BroadRaisesSite] = []

    def _scan_expr(expr: ast.expr, cur_aliases: _ImportAliases) -> None:
        nonlocal assertion_count
        stack: list[ast.AST] = [expr]
        while stack:
            node = stack.pop()
            if isinstance(node, ast.Call):
                if _is_assertion_call(node, cur_aliases) and not _is_trivial_unittest_assert(
                    node
                ):
                    assertion_count += 1
                skip_site = _classify_skip_call(node, cur_aliases)
                if skip_site is not None:
                    skip_xfail.append(skip_site)
                suppress_site = _classify_broad_suppress(node, cur_aliases)
                if suppress_site is not None:
                    swallows.append(suppress_site)
                broad_site = _classify_broad_raises(node, cur_aliases)
                if broad_site is not None:
                    broad_raises.append(broad_site)
            stack.extend(ast.iter_child_nodes(node))

    def _walk_stmts(stmts: list[ast.stmt], cur_aliases: _ImportAliases) -> bool:
        """Walk a statement list; return True if execution unconditionally terminates."""
        nonlocal assertion_count
        scope_aliases = _extend_aliases_from_stmts(stmts, cur_aliases)
        terminated = False

        for stmt in stmts:
            if terminated:
                break

            if isinstance(stmt, ast.Assert):
                if not _is_trivial_assert_expr(stmt.test):
                    assertion_count += 1
                _scan_expr(stmt.test, scope_aliases)
                if stmt.msg is not None:
                    _scan_expr(stmt.msg, scope_aliases)
                continue

            if isinstance(stmt, (ast.Return, ast.Raise)):
                if isinstance(stmt, ast.Return) and stmt.value is not None:
                    _scan_expr(stmt.value, scope_aliases)
                elif isinstance(stmt, ast.Raise):
                    if stmt.exc is not None:
                        _scan_expr(stmt.exc, scope_aliases)
                    if stmt.cause is not None:
                        _scan_expr(stmt.cause, scope_aliases)
                terminated = True
                continue

            if isinstance(stmt, (ast.Break, ast.Continue)):
                terminated = True
                continue

            if isinstance(stmt, ast.If):
                _scan_expr(stmt.test, scope_aliases)
                cond = _const_bool(stmt.test)
                if cond is True:
                    terminated = _walk_stmts(stmt.body, scope_aliases)
                elif cond is False:
                    terminated = _walk_stmts(stmt.orelse, scope_aliases)
                else:
                    body_term = _walk_stmts(stmt.body, scope_aliases)
                    else_term = _walk_stmts(stmt.orelse, scope_aliases) if stmt.orelse else False
                    terminated = body_term and else_term
                continue

            if isinstance(stmt, ast.While):
                _scan_expr(stmt.test, scope_aliases)
                cond = _const_bool(stmt.test)
                if cond is False:
                    terminated = _walk_stmts(stmt.orelse, scope_aliases)
                else:
                    _walk_stmts(stmt.body, scope_aliases)
                    if cond is not True and stmt.orelse:
                        _walk_stmts(stmt.orelse, scope_aliases)
                continue

            if isinstance(stmt, (ast.For, ast.AsyncFor)):
                _scan_expr(stmt.target, scope_aliases)
                _scan_expr(stmt.iter, scope_aliases)
                _walk_stmts(stmt.body, scope_aliases)
                if stmt.orelse:
                    _walk_stmts(stmt.orelse, scope_aliases)
                continue

            if isinstance(stmt, (ast.With, ast.AsyncWith)):
                for item in stmt.items:
                    _scan_expr(item.context_expr, scope_aliases)
                terminated = _walk_stmts(stmt.body, scope_aliases)
                continue

            if isinstance(stmt, (ast.Try, getattr(ast, "TryStar", ast.Try))):
                try_fails = _try_ends_with_unconditional_fail(stmt.body, scope_aliases)
                body_term = _walk_stmts(stmt.body, scope_aliases)
                handler_terms: list[bool] = []
                for handler in stmt.handlers:
                    always_swallow, exc_label = _is_bare_or_broad_or_assertion(handler)
                    if not _handler_reraises_or_asserts(handler.body, scope_aliases):
                        if always_swallow:
                            swallows.append(
                                SwallowHandlerSite(line=handler.lineno, label=exc_label)
                            )
                        elif _is_noop_or_bare_return_body(handler.body) and not try_fails:
                            swallows.append(
                                SwallowHandlerSite(line=handler.lineno, label=exc_label)
                            )
                    handler_terms.append(_walk_stmts(handler.body, scope_aliases))
                else_term = (
                    _walk_stmts(stmt.orelse, scope_aliases)
                    if (stmt.orelse and not body_term)
                    else False
                )
                fin_term = False
                if stmt.finalbody:
                    swallows.extend(_find_finally_jumps(stmt.finalbody))
                    fin_term = _walk_stmts(stmt.finalbody, scope_aliases)
                normal_term = body_term or (bool(stmt.orelse) and else_term)
                terminated = fin_term or (
                    normal_term and (not handler_terms or all(handler_terms))
                )
                continue

            if isinstance(stmt, ast.Match):
                _scan_expr(stmt.subject, scope_aliases)
                for case in stmt.cases:
                    if case.guard is not None:
                        _scan_expr(case.guard, scope_aliases)
                    _walk_stmts(case.body, scope_aliases)
                continue

            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                _walk_stmts(stmt.body, scope_aliases)
                continue

            if isinstance(stmt, ast.ClassDef):
                _walk_stmts(stmt.body, scope_aliases)
                continue

            if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
                _scan_expr(stmt.value, scope_aliases)
                if _is_unconditional_skip_call(stmt.value, scope_aliases):
                    terminated = True
                continue

            for child in ast.iter_child_nodes(stmt):
                if isinstance(child, ast.expr):
                    _scan_expr(child, scope_aliases)

        return terminated

    _walk_stmts(func_node.body, aliases)
    skip_xfail.sort(key=lambda item: (item.line, item.kind, item.label))
    swallows.sort(key=lambda item: (item.line, item.label))
    broad_raises.sort(key=lambda item: (item.line, item.label))
    return assertion_count, skip_xfail, swallows, broad_raises


def _extract_function_facts(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_path: str,
    qualname: str,
    aliases: _ImportAliases,
) -> SuiteFunctionFacts | None:
    try:
        body_fp = _fingerprint_body(func_node.body)
        assertion_count, body_skips, swallows, broad_raises = _analyze_function_body(
            func_node, aliases
        )
    except RecursionError:
        return None

    dec_skips: list[SkipXfailSite] = []
    for dec in func_node.decorator_list:
        site = _classify_marker_expr(dec, aliases)
        if site is not None:
            dec_skips.append(site)

    all_skips = tuple(
        sorted(
            [*dec_skips, *body_skips],
            key=lambda item: (item.line, item.kind, item.label),
        )
    )
    return SuiteFunctionFacts(
        path=rel_path,
        qualname=qualname,
        name=func_node.name,
        def_line=func_node.lineno,
        body_fingerprint=body_fp,
        assertion_count=assertion_count,
        skip_xfail_sites=all_skips,
        swallow_handlers=tuple(swallows),
        broad_raises_sites=tuple(broad_raises),
    )


def extract_suite_facts(
    source: bytes,
    rel_path: str,
    *,
    force_parse_failed: bool = False,
) -> SuiteFileFacts:
    """Extract test integrity facts from a test file's raw bytes using stdlib `ast`."""
    if force_parse_failed:
        return SuiteFileFacts(path=rel_path, parse_failed=True)

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return SuiteFileFacts(path=rel_path, parse_failed=True)

    aliases = _collect_aliases(module)
    module_skips = tuple(
        sorted(
            [*_extract_module_pytestmark(module, aliases), *_extract_dunder_test_false(module.body)],
            key=lambda item: (item.line, item.kind, item.label),
        )
    )

    def _collect_scope(
        stmts: list[ast.stmt],
        prefix: str,
        scope_aliases: _ImportAliases,
    ) -> tuple[list[SuiteFunctionFacts], list[SuiteClassFacts]]:
        funcs_by_name: dict[str, SuiteFunctionFacts | None] = {}
        classes_by_name: dict[
            str,
            tuple[SuiteClassFacts | None, list[SuiteFunctionFacts], list[SuiteClassFacts]],
        ] = {}

        for stmt in stmts:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if stmt.name.startswith("test_"):
                    qualname = f"{prefix}.{stmt.name}" if prefix else stmt.name
                    funcs_by_name[stmt.name] = _extract_function_facts(
                        stmt,
                        rel_path,
                        qualname,
                        scope_aliases,
                    )
            elif isinstance(stmt, ast.ClassDef):
                if not _is_test_class(stmt):
                    continue
                qualname = f"{prefix}.{stmt.name}" if prefix else stmt.name
                cls_aliases = _extend_aliases_from_stmts(stmt.body, scope_aliases)
                cls_skips: list[SkipXfailSite] = []
                for dec in stmt.decorator_list:
                    site = _classify_marker_expr(dec, scope_aliases)
                    if site is not None:
                        cls_skips.append(site)
                cls_skips.extend(_extract_dunder_test_false(stmt.body))
                cls_skips.sort(key=lambda item: (item.line, item.kind, item.label))
                cls_fact = (
                    SuiteClassFacts(
                        path=rel_path,
                        qualname=qualname,
                        def_line=stmt.lineno,
                        skip_xfail_sites=tuple(cls_skips),
                    )
                    if cls_skips
                    else None
                )
                sub_funcs, sub_classes = _collect_scope(stmt.body, qualname, cls_aliases)
                # Last class definition with the same name in a scope overwrites earlier ones.
                classes_by_name[stmt.name] = (cls_fact, sub_funcs, sub_classes)

        out_funcs = [f for f in funcs_by_name.values() if f is not None]
        out_classes: list[SuiteClassFacts] = []
        for cls_fact, sub_funcs, sub_classes in classes_by_name.values():
            if cls_fact is not None:
                out_classes.append(cls_fact)
            out_funcs.extend(sub_funcs)
            out_classes.extend(sub_classes)
        return out_funcs, out_classes

    functions, classes = _collect_scope(module.body, "", aliases)
    functions.sort(key=lambda item: (item.def_line, item.qualname))
    classes.sort(key=lambda item: (item.def_line, item.qualname))
    return SuiteFileFacts(
        path=rel_path,
        parse_failed=False,
        functions=tuple(functions),
        classes=tuple(classes),
        module_skip_xfail=module_skips,
    )


def _dump_normalized_stmt(stmt: ast.stmt) -> str:
    if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
        body = _strip_docstring(stmt.body)
        cls = ast.AsyncFunctionDef if isinstance(stmt, ast.AsyncFunctionDef) else ast.FunctionDef
        clone = cls(
            name=stmt.name,
            args=stmt.args,
            body=body,
            decorator_list=stmt.decorator_list,
            returns=stmt.returns,
            type_comment=stmt.type_comment,
            type_params=getattr(stmt, "type_params", []),
        )
        return ast.dump(clone, annotate_fields=True, include_attributes=False)
    return ast.dump(stmt, annotate_fields=True, include_attributes=False)


def _extract_conftest_facts(source: bytes, rel_path: str) -> PytestConfigFacts:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            module = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return PytestConfigFacts(path=rel_path, kind="conftest", parse_failed=True)

    aliases = _collect_aliases(module)
    entries: dict[str, list[str]] = {}
    line_by_key: dict[str, int] = {}

    for stmt in module.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name in _COLLECTION_HOOK_NAMES:
                entries[stmt.name] = [_dump_normalized_stmt(stmt)]
                line_by_key[stmt.name] = stmt.lineno
        elif isinstance(stmt, ast.Assign):
            for target in stmt.targets:
                if isinstance(target, ast.Name) and target.id in _COLLECTION_CONFTEST_VARS:
                    entries.setdefault(target.id, []).append(_dump_normalized_stmt(stmt))
                    line_by_key.setdefault(target.id, stmt.lineno)
        elif isinstance(stmt, ast.AnnAssign):
            if isinstance(stmt.target, ast.Name) and stmt.target.id in _COLLECTION_CONFTEST_VARS:
                entries.setdefault(stmt.target.id, []).append(_dump_normalized_stmt(stmt))
                line_by_key.setdefault(stmt.target.id, stmt.lineno)
        elif isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            skip_site = _classify_skip_call(stmt.value, aliases)
            if skip_site is not None and skip_site.kind == "skip":
                key = skip_site.label
                entries.setdefault(key, []).append(_dump_normalized_stmt(stmt))
                line_by_key.setdefault(key, stmt.lineno)

    sorted_entries = tuple((k, "\n".join(entries[k])) for k in sorted(entries))
    sorted_lines = tuple((k, line_by_key[k]) for k in sorted(line_by_key))
    return PytestConfigFacts(
        path=rel_path,
        kind="conftest",
        parse_failed=False,
        entries=sorted_entries,
        line_by_key=sorted_lines,
    )


def _normalize_ini_value(value: str) -> str:
    return " ".join(value.split())


def _extract_ini_facts(source: bytes, rel_path: str, sections: tuple[str, ...]) -> PytestConfigFacts:
    try:
        text = source.decode("utf-8")
        parser = configparser.ConfigParser(interpolation=None)
        parser.read_string(text)
    except (UnicodeDecodeError, configparser.Error):
        return PytestConfigFacts(path=rel_path, kind="ini", parse_failed=True)

    entries: dict[str, str] = {}
    for section in sections:
        if parser.has_section(section):
            for key, value in parser.items(section):
                low = key.lower()
                if low in _COLLECTION_INI_KEYS:
                    entries[low] = _normalize_ini_value(value)

    return PytestConfigFacts(
        path=rel_path,
        kind="ini",
        parse_failed=False,
        entries=tuple(sorted(entries.items())),
        line_by_key=tuple((k, 1) for k in sorted(entries)),
    )


def _extract_pyproject_facts(source: bytes, rel_path: str) -> PytestConfigFacts:
    try:
        data = tomllib.loads(source.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        return PytestConfigFacts(path=rel_path, kind="pyproject", parse_failed=True)

    entries: dict[str, str] = {}
    tool = data.get("tool")
    if isinstance(tool, dict):
        pytest_tbl = tool.get("pytest")
        if isinstance(pytest_tbl, dict):
            ini_opts = pytest_tbl.get("ini_options")
            if isinstance(ini_opts, dict):
                for key, value in ini_opts.items():
                    low = key.lower()
                    if low in _COLLECTION_INI_KEYS:
                        entries[low] = json.dumps(value, sort_keys=True, default=str)
            for key, value in pytest_tbl.items():
                if key == "ini_options":
                    continue
                low = key.lower()
                if low in _COLLECTION_INI_KEYS:
                    entries[low] = json.dumps(value, sort_keys=True, default=str)

    return PytestConfigFacts(
        path=rel_path,
        kind="pyproject",
        parse_failed=False,
        entries=tuple(sorted(entries.items())),
        line_by_key=tuple((k, 1) for k in sorted(entries)),
    )


def extract_pytest_config_facts(
    source: bytes,
    rel_path: str,
    *,
    force_parse_failed: bool = False,
) -> PytestConfigFacts:
    """Extract collection-affecting facts from conftest.py or pytest config files."""
    name = PurePosixPath(rel_path).name
    if force_parse_failed:
        kind: Literal["conftest", "ini", "pyproject"] = (
            "conftest"
            if name == "conftest.py"
            else ("pyproject" if name == "pyproject.toml" else "ini")
        )
        return PytestConfigFacts(path=rel_path, kind=kind, parse_failed=True)

    if name == "conftest.py":
        return _extract_conftest_facts(source, rel_path)
    if name == "pyproject.toml":
        return _extract_pyproject_facts(source, rel_path)
    if name == "setup.cfg":
        return _extract_ini_facts(source, rel_path, ("tool:pytest", "pytest"))
    return _extract_ini_facts(source, rel_path, ("pytest",))
