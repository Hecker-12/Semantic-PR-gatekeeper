"""Deterministic stdlib `ast` normalizer and fingerprinter for Python functions."""

from __future__ import annotations

import ast
import copy
import hashlib
from dataclasses import dataclass, field

from gatekeeper.parsers.models import FunctionFingerprint

_FUNC_MARKER = "<FUNC>"
_COMPREHENSION_NODES = (
    ast.ListComp,
    ast.SetComp,
    ast.DictComp,
    ast.GeneratorExp,
)


@dataclass
class _Counter:
    value: int = 0

    def next_var(self) -> str:
        slot = f"$v{self.value}"
        self.value += 1
        return slot


@dataclass
class _Scope:
    counter: _Counter
    locals_set: set[str] = field(default_factory=set)
    parent: _Scope | None = None
    bindings: dict[str, str] = field(default_factory=dict)

    def bind(self, name: str) -> str:
        if name not in self.bindings:
            self.bindings[name] = self.counter.next_var()
        return self.bindings[name]

    def resolve(self, name: str) -> str | None:
        if name in self.bindings:
            return self.bindings[name]
        if name in self.locals_set:
            self.bindings[name] = self.counter.next_var()
            return self.bindings[name]
        if self.parent is not None:
            return self.parent.resolve(name)
        return None

    def child(self, locals_set: set[str]) -> _Scope:
        return _Scope(counter=self.counter, locals_set=locals_set, parent=self)


def _is_docstring_stmt(stmt: ast.stmt) -> bool:
    """Return True if `stmt` is a leading static string expression statement."""
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    )


def _count_body_metrics(stmts: list[ast.stmt]) -> tuple[int, int]:
    """Return `(statement_count, body_node_count)` for a docstring-stripped body."""
    stmt_count = 0
    node_count = 0
    stack: list[ast.AST] = list(stmts)
    while stack:
        node = stack.pop()
        if isinstance(node, ast.expr_context):
            continue
        node_count += 1
        if isinstance(node, ast.stmt):
            stmt_count += 1
        stack.extend(ast.iter_child_nodes(node))
    return stmt_count, node_count


def _collect_target_names(node: ast.AST, out: set[str]) -> None:
    """Collect variable names bound by an assignment, loop, or unpacking target."""
    if isinstance(node, ast.Name):
        out.add(node.id)
    elif isinstance(node, (ast.Tuple, ast.List)):
        for elt in node.elts:
            _collect_target_names(elt, out)
    elif isinstance(node, ast.Starred):
        _collect_target_names(node.value, out)


def _ordered_args(args_node: ast.arguments) -> list[ast.arg]:
    """Return parameter `ast.arg` objects in deterministic declaration order."""
    ordered: list[ast.arg] = []
    ordered.extend(args_node.posonlyargs)
    ordered.extend(args_node.args)
    if args_node.vararg is not None:
        ordered.append(args_node.vararg)
    ordered.extend(args_node.kwonlyargs)
    if args_node.kwarg is not None:
        ordered.append(args_node.kwarg)
    return ordered


def _collect_direct_globals(body: list[ast.stmt]) -> set[str]:
    """Return identifiers declared `global` directly inside a function's own scope."""
    globals_set: set[str] = set()
    stack: list[ast.AST] = list(body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, ast.Global):
            globals_set.update(node.names)
            continue
        stack.extend(ast.iter_child_nodes(node))
    return globals_set


def _collect_function_locals(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[list[str], set[str]]:
    """Collect ordered parameter names and local variable names for one function scope.

    Names declared `global` or `nonlocal`, as well as local imports, are excluded
    so they stay verbatim and significant.
    """
    params = [arg.arg for arg in _ordered_args(func_node.args)]
    locals_set: set[str] = set(params)
    excluded: set[str] = set()

    stack: list[ast.AST] = list(func_node.body)
    while stack:
        node = stack.pop()

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            locals_set.add(node.name)
            continue

        if isinstance(node, ast.Lambda):
            stack.extend(node.args.defaults)
            stack.extend(d for d in node.args.kw_defaults if d is not None)
            continue

        if isinstance(node, _COMPREHENSION_NODES):
            if node.generators:
                stack.append(node.generators[0].iter)
            continue

        if isinstance(node, (ast.Global, ast.Nonlocal)):
            excluded.update(node.names)
            continue

        if isinstance(node, (ast.Import, ast.ImportFrom)):
            continue

        if isinstance(node, ast.Assign):
            for target in node.targets:
                _collect_target_names(target, locals_set)
                if isinstance(target, (ast.Attribute, ast.Subscript)):
                    stack.append(target)
            stack.append(node.value)
            continue

        if isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name):
                locals_set.add(node.target.id)
            else:
                stack.append(node.target)
            if node.value is not None:
                stack.append(node.value)
            continue

        if isinstance(node, ast.AugAssign):
            _collect_target_names(node.target, locals_set)
            if isinstance(node.target, (ast.Attribute, ast.Subscript)):
                stack.append(node.target)
            stack.append(node.value)
            continue

        if isinstance(node, ast.NamedExpr):
            if isinstance(node.target, ast.Name):
                locals_set.add(node.target.id)
            stack.append(node.value)
            continue

        if isinstance(node, (ast.For, ast.AsyncFor)):
            _collect_target_names(node.target, locals_set)
            stack.append(node.iter)
            stack.extend(node.body)
            stack.extend(node.orelse)
            continue

        if isinstance(node, ast.withitem):
            if node.optional_vars is not None:
                _collect_target_names(node.optional_vars, locals_set)
            stack.append(node.context_expr)
            continue

        if isinstance(node, ast.ExceptHandler):
            if node.name is not None:
                locals_set.add(node.name)
            if node.type is not None:
                stack.append(node.type)
            stack.extend(node.body)
            continue

        if isinstance(node, ast.MatchAs):
            if node.name is not None:
                locals_set.add(node.name)
            if node.pattern is not None:
                stack.append(node.pattern)
            continue

        if isinstance(node, ast.MatchStar):
            if node.name is not None:
                locals_set.add(node.name)
            continue

        if isinstance(node, ast.MatchMapping):
            if node.rest is not None:
                locals_set.add(node.rest)
            stack.extend(node.keys)
            stack.extend(node.patterns)
            continue

        stack.extend(ast.iter_child_nodes(node))

    locals_set -= excluded
    return params, locals_set


class _Normalizer:
    """Normalize identifier names in-place on a deep-copied function AST subtree."""

    def __init__(self, root_func_name: str) -> None:
        self._root_func_name = root_func_name
        self._counter = _Counter()

    def normalize(self, func_copy: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, int]:
        """Strip leading docstring, normalize names, and return `(stmt_count, body_node_count)`."""
        if func_copy.body and _is_docstring_stmt(func_copy.body[0]):
            func_copy.body = func_copy.body[1:]
        stmt_count, body_node_count = _count_body_metrics(func_copy.body)
        self._normalize_func(func_copy, parent_scope=None, is_root=True)
        return stmt_count, body_node_count

    def _normalize_func(
        self,
        func_node: ast.FunctionDef | ast.AsyncFunctionDef,
        parent_scope: _Scope | None,
        *,
        is_root: bool,
    ) -> None:
        params_order, locals_set = _collect_function_locals(func_node)
        scope = (
            _Scope(counter=self._counter, locals_set=locals_set)
            if parent_scope is None
            else parent_scope.child(locals_set)
        )
        for pname in params_order:
            if pname in locals_set:
                scope.bind(pname)

        if is_root:
            func_node.name = _FUNC_MARKER
        elif parent_scope is not None:
            resolved = parent_scope.resolve(func_node.name)
            if resolved is not None:
                func_node.name = resolved

        outer_scope = parent_scope if parent_scope is not None else _Scope(counter=self._counter)
        for dec in func_node.decorator_list:
            self._visit(dec, outer_scope)

        for tp in getattr(func_node, "type_params", ()):
            self._visit(tp, outer_scope)

        self._normalize_arguments(func_node.args, scope, outer_scope)

        if func_node.returns is not None:
            self._visit(func_node.returns, outer_scope)

        for stmt in func_node.body:
            self._visit(stmt, scope)

    def _normalize_arguments(
        self,
        args_node: ast.arguments,
        func_scope: _Scope,
        default_scope: _Scope,
    ) -> None:
        for arg in _ordered_args(args_node):
            resolved = func_scope.resolve(arg.arg)
            if resolved is not None:
                arg.arg = resolved
            if arg.annotation is not None:
                self._visit(arg.annotation, default_scope)
        for default in args_node.defaults:
            self._visit(default, default_scope)
        for default in args_node.kw_defaults:
            if default is not None:
                self._visit(default, default_scope)

    def _visit(self, node: ast.AST, scope: _Scope) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._normalize_func(node, parent_scope=scope, is_root=False)
            return

        if isinstance(node, ast.ClassDef):
            self._normalize_class(node, scope)
            return

        if isinstance(node, ast.Name):
            resolved = scope.resolve(node.id)
            if resolved is not None:
                node.id = resolved
            return

        if isinstance(node, ast.Call):
            if (
                isinstance(node.func, ast.Name)
                and node.func.id == self._root_func_name
                and scope.resolve(node.func.id) is None
            ):
                node.func.id = _FUNC_MARKER
            else:
                self._visit(node.func, scope)
            for arg in node.args:
                self._visit(arg, scope)
            for kw in node.keywords:
                self._visit(kw.value, scope)
            return

        if isinstance(node, ast.Attribute):
            # Keep attribute name (`node.attr`) significant.
            self._visit(node.value, scope)
            return

        if isinstance(node, ast.keyword):
            # Keep keyword argument name (`node.arg`) significant.
            self._visit(node.value, scope)
            return

        if isinstance(node, (ast.Global, ast.Nonlocal, ast.Import, ast.ImportFrom)):
            return

        if isinstance(node, ast.ExceptHandler):
            if node.type is not None:
                self._visit(node.type, scope)
            if node.name is not None:
                resolved = scope.resolve(node.name)
                if resolved is not None:
                    node.name = resolved
            for stmt in node.body:
                self._visit(stmt, scope)
            return

        if isinstance(node, ast.Lambda):
            params = [arg.arg for arg in _ordered_args(node.args)]
            child_scope = scope.child(set(params))
            for pname in params:
                child_scope.bind(pname)
            self._normalize_arguments(node.args, child_scope, scope)
            self._visit(node.body, child_scope)
            return

        if isinstance(node, _COMPREHENSION_NODES):
            current_scope = scope
            for gen in node.generators:
                self._visit(gen.iter, current_scope)
                targets: set[str] = set()
                _collect_target_names(gen.target, targets)
                current_scope = current_scope.child(targets)
                self._visit(gen.target, current_scope)
                for if_expr in gen.ifs:
                    self._visit(if_expr, current_scope)
            if isinstance(node, ast.DictComp):
                self._visit(node.key, current_scope)
                self._visit(node.value, current_scope)
            else:
                self._visit(node.elt, current_scope)
            return

        if isinstance(node, ast.MatchAs):
            if node.pattern is not None:
                self._visit(node.pattern, scope)
            if node.name is not None:
                resolved = scope.resolve(node.name)
                if resolved is not None:
                    node.name = resolved
            return

        if isinstance(node, ast.MatchStar):
            if node.name is not None:
                resolved = scope.resolve(node.name)
                if resolved is not None:
                    node.name = resolved
            return

        if isinstance(node, ast.MatchMapping):
            for key in node.keys:
                self._visit(key, scope)
            for pattern in node.patterns:
                self._visit(pattern, scope)
            if node.rest is not None:
                resolved = scope.resolve(node.rest)
                if resolved is not None:
                    node.rest = resolved
            return

        if isinstance(node, ast.MatchClass):
            self._visit(node.cls, scope)
            for pattern in node.patterns:
                self._visit(pattern, scope)
            # Keep `node.kwd_attrs` significant.
            for pattern in node.kwd_patterns:
                self._visit(pattern, scope)
            return

        if isinstance(node, ast.AnnAssign):
            # Keep annotation type names verbatim against outer scope only if not bound locally.
            self._visit(node.target, scope)
            self._visit(node.annotation, _Scope(counter=self._counter))
            if node.value is not None:
                self._visit(node.value, scope)
            return

        for child in ast.iter_child_nodes(node):
            self._visit(child, scope)

    def _normalize_class(self, cls_node: ast.ClassDef, scope: _Scope) -> None:
        resolved = scope.resolve(cls_node.name)
        if resolved is not None:
            cls_node.name = resolved
        for dec in cls_node.decorator_list:
            self._visit(dec, scope)
        for tp in getattr(cls_node, "type_params", ()):
            self._visit(tp, scope)
        for base in cls_node.bases:
            self._visit(base, scope)
        for kw in cls_node.keywords:
            self._visit(kw.value, scope)
        # Keep class attribute target names verbatim while allowing methods/expressions
        # inside the class body to resolve enclosing function locals.
        for stmt in cls_node.body:
            if isinstance(stmt, ast.Assign):
                self._visit(stmt.value, scope)
            elif isinstance(stmt, ast.AnnAssign):
                self._visit(stmt.annotation, scope)
                if stmt.value is not None:
                    self._visit(stmt.value, scope)
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Method names belong to the class namespace, not enclosing locals.
                params_order, locals_set = _collect_function_locals(stmt)
                method_scope = scope.child(locals_set)
                for pname in params_order:
                    if pname in locals_set:
                        method_scope.bind(pname)
                for dec in stmt.decorator_list:
                    self._visit(dec, scope)
                for tp in getattr(stmt, "type_params", ()):
                    self._visit(tp, scope)
                self._normalize_arguments(stmt.args, method_scope, scope)
                if stmt.returns is not None:
                    self._visit(stmt.returns, scope)
                for inner_stmt in stmt.body:
                    self._visit(inner_stmt, method_scope)
            elif isinstance(stmt, ast.ClassDef):
                self._visit(stmt, _Scope(counter=self._counter))
            else:
                self._visit(stmt, scope)


def _compute_qualname(
    chain: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef],
) -> str:
    """Compute Python `__qualname__` including `<locals>` and `global` resets."""
    parts: list[str] = []
    prev: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | None = None
    for idx, node in enumerate(chain):
        is_target = idx == len(chain) - 1
        if (
            prev is not None
            and isinstance(prev, (ast.FunctionDef, ast.AsyncFunctionDef))
            and node.name in _collect_direct_globals(prev.body)
        ):
            parts.clear()
        parts.append(node.name)
        if not is_target and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            parts.append("<locals>")
        prev = node
    return ".".join(parts)


def _fingerprint_single(
    func_node: ast.FunctionDef | ast.AsyncFunctionDef,
    qualname: str,
) -> FunctionFingerprint:
    func_copy = copy.deepcopy(func_node)
    normalizer = _Normalizer(root_func_name=func_node.name)
    stmt_count, body_node_count = normalizer.normalize(func_copy)
    dumped = ast.dump(func_copy, annotate_fields=True, include_attributes=False)
    digest = hashlib.sha256(dumped.encode("utf-8")).hexdigest()
    return FunctionFingerprint(
        qualname=qualname,
        name=func_node.name,
        def_line=func_node.lineno,
        is_async=isinstance(func_node, ast.AsyncFunctionDef),
        fingerprint=digest,
        statement_count=stmt_count,
        body_node_count=body_node_count,
    )


def fingerprint_module(module: ast.Module) -> tuple[FunctionFingerprint, ...]:
    """Compute normalized stdlib `ast` fingerprints for all functions in `module`.

    If fingerprinting an individual function raises `RecursionError`, that function
    is skipped rather than failing the check.
    """
    results: list[FunctionFingerprint] = []

    def _walk(
        node: ast.AST,
        chain: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef],
    ) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            next_chain = [*chain, node]
            qualname = _compute_qualname(next_chain)
            try:
                results.append(_fingerprint_single(node, qualname))
            except RecursionError:
                pass
            for child in ast.iter_child_nodes(node):
                _walk(child, next_chain)
            return
        if isinstance(node, ast.ClassDef):
            next_chain = [*chain, node]
            for child in ast.iter_child_nodes(node):
                _walk(child, next_chain)
            return
        for child in ast.iter_child_nodes(node):
            _walk(child, chain)

    _walk(module, [])
    results.sort(key=lambda item: (item.def_line, item.qualname))
    return tuple(results)
