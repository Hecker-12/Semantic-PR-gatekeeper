"""Deterministic stdlib `ast` extractor for Python test integrity facts.

Strictly static analysis: never executes or imports target source code.
"""

from __future__ import annotations

import ast
import hashlib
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
    """An exception handler inside a test that swallows errors."""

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

_ALWAYS_SWALLOW_EXC_NAMES = frozenset(
    {
        "AssertionError",
        "Exception",
        "BaseException",
        "builtins.AssertionError",
        "builtins.Exception",
        "builtins.BaseException",
    }
)


@dataclass
class _ImportAliases:
    pytest_modules: set[str] = field(default_factory=lambda: {"pytest"})
    unittest_modules: set[str] = field(default_factory=lambda: {"unittest"})
    mark_objs: set[str] = field(default_factory=set)
    pytest_assert_names: set[str] = field(default_factory=set)
    pytest_fail_names: set[str] = field(default_factory=set)
    pytest_skip_names: set[str] = field(default_factory=set)
    pytest_xfail_names: set[str] = field(default_factory=set)
    unittest_skip_names: set[str] = field(default_factory=set)
    unittest_xfail_names: set[str] = field(default_factory=set)


def is_test_file_path(rel_path: str) -> bool:
    """Return True if a repo-relative POSIX path follows pytest/unittest test naming."""
    name = PurePosixPath(rel_path).name
    if name == "conftest.py" or not name.endswith(".py"):
        return False
    return name.startswith("test_") or name.endswith("_test.py")


def _dotted_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _dotted_name(node.value)
        if parent is None:
            return None
        return f"{parent}.{node.attr}"
    return None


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
                    elif alias.name == "fail":
                        aliases.pytest_fail_names.add(local)
                    elif alias.name in _PYTEST_SKIP_CALLS:
                        aliases.pytest_skip_names.add(local)
                    elif alias.name in _PYTEST_XFAIL_CALLS:
                        aliases.pytest_xfail_names.add(local)
            elif node.module == "unittest":
                for alias in node.names:
                    local = alias.asname or alias.name
                    if alias.name in _UNITTEST_SKIP_DECS:
                        aliases.unittest_skip_names.add(local)
                    elif alias.name in _UNITTEST_XFAIL_DECS:
                        aliases.unittest_xfail_names.add(local)
    return aliases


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


def _classify_marker_expr(expr: ast.expr, aliases: _ImportAliases) -> SkipXfailSite | None:
    """Classify a decorator or pytestmark expression as skip or xfail, if applicable."""
    target = expr.func if isinstance(expr, ast.Call) else expr
    dotted = _dotted_name(target)
    if dotted is None:
        return None

    parts = dotted.split(".")
    if len(parts) == 1:
        if parts[0] in aliases.unittest_skip_names:
            return SkipXfailSite(kind="skip", line=expr.lineno, label=dotted)
        if parts[0] in aliases.unittest_xfail_names:
            return SkipXfailSite(kind="xfail", line=expr.lineno, label=dotted)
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


def _analyze_function_body(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
    aliases: _ImportAliases,
) -> tuple[int, list[SkipXfailSite], list[SwallowHandlerSite]]:
    """Count assertions and collect skip/xfail calls and swallowing handlers in a test."""
    assertion_count = 0
    skip_xfail: list[SkipXfailSite] = []
    swallows: list[SwallowHandlerSite] = []

    stack: list[ast.AST] = list(func_node.body)
    while stack:
        node = stack.pop()

        if isinstance(node, ast.Assert):
            assertion_count += 1
        elif isinstance(node, ast.Call):
            if _is_assertion_call(node, aliases):
                assertion_count += 1
            skip_site = _classify_skip_call(node, aliases)
            if skip_site is not None:
                skip_xfail.append(skip_site)
        elif isinstance(node, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            try_fails = _try_ends_with_unconditional_fail(node.body, aliases)
            for handler in node.handlers:
                always_swallow, exc_label = _is_bare_or_broad_or_assertion(handler)
                if _handler_reraises_or_asserts(handler.body, aliases):
                    continue
                if always_swallow:
                    # Bare except or handlers that can catch AssertionError/Exception/BaseException
                    # are always reported when they do not re-raise or assert.
                    swallows.append(SwallowHandlerSite(line=handler.lineno, label=exc_label))
                elif _is_noop_or_bare_return_body(handler.body) and not try_fails:
                    # Specific handlers are exempt from the `assert False` idiom only because
                    # they cannot catch AssertionError.
                    swallows.append(SwallowHandlerSite(line=handler.lineno, label=exc_label))

        stack.extend(ast.iter_child_nodes(node))

    skip_xfail.sort(key=lambda item: (item.line, item.kind, item.label))
    swallows.sort(key=lambda item: (item.line, item.label))
    return assertion_count, skip_xfail, swallows


def _extract_function_facts(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_path: str,
    qualname: str,
    aliases: _ImportAliases,
) -> SuiteFunctionFacts | None:
    try:
        body_fp = _fingerprint_body(func_node.body)
        assertion_count, body_skips, swallows = _analyze_function_body(func_node, aliases)
    except RecursionError:
        return None

    dec_skips: list[SkipXfailSite] = []
    for dec in func_node.decorator_list:
        site = _classify_marker_expr(dec, aliases)
        if site is not None:
            dec_skips.append(site)

    all_skips = tuple(sorted([*dec_skips, *body_skips], key=lambda item: (item.line, item.kind, item.label)))
    return SuiteFunctionFacts(
        path=rel_path,
        qualname=qualname,
        name=func_node.name,
        def_line=func_node.lineno,
        body_fingerprint=body_fp,
        assertion_count=assertion_count,
        skip_xfail_sites=all_skips,
        swallow_handlers=tuple(swallows),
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
    module_skips = _extract_module_pytestmark(module, aliases)
    functions: list[SuiteFunctionFacts] = []
    classes: list[SuiteClassFacts] = []

    def _visit_class(cls_node: ast.ClassDef, prefix: str) -> None:
        qualname = f"{prefix}.{cls_node.name}" if prefix else cls_node.name
        if not _is_test_class(cls_node):
            return

        cls_skips: list[SkipXfailSite] = []
        for dec in cls_node.decorator_list:
            site = _classify_marker_expr(dec, aliases)
            if site is not None:
                cls_skips.append(site)
        if cls_skips:
            classes.append(
                SuiteClassFacts(
                    path=rel_path,
                    qualname=qualname,
                    def_line=cls_node.lineno,
                    skip_xfail_sites=tuple(cls_skips),
                )
            )

        for stmt in cls_node.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if stmt.name.startswith("test_"):
                    facts = _extract_function_facts(
                        stmt,
                        rel_path,
                        f"{qualname}.{stmt.name}",
                        aliases,
                    )
                    if facts is not None:
                        functions.append(facts)
            elif isinstance(stmt, ast.ClassDef):
                _visit_class(stmt, qualname)

    for stmt in module.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if stmt.name.startswith("test_"):
                facts = _extract_function_facts(stmt, rel_path, stmt.name, aliases)
                if facts is not None:
                    functions.append(facts)
        elif isinstance(stmt, ast.ClassDef):
            _visit_class(stmt, "")

    functions.sort(key=lambda item: (item.def_line, item.qualname))
    classes.sort(key=lambda item: (item.def_line, item.qualname))
    return SuiteFileFacts(
        path=rel_path,
        parse_failed=False,
        functions=tuple(functions),
        classes=tuple(classes),
        module_skip_xfail=module_skips,
    )
