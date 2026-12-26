"""Deterministic Tree-sitter AST normalizer and fingerprinter for Python functions."""

from __future__ import annotations

import ast
import hashlib
import json
import unicodedata
from dataclasses import dataclass, field

from tree_sitter import Node

from gatekeeper.parsers.models import FunctionFingerprint

_IGNORED_PUNCTUATION = frozenset(
    {
        "(",
        ")",
        "[",
        "]",
        "{",
        "}",
        ",",
        ":",
        ";",
        ".",
        "->",
        "comment",
        "line_continuation",
    }
)

_STATEMENT_TYPES = frozenset(
    {
        "expression_statement",
        "return_statement",
        "raise_statement",
        "assert_statement",
        "delete_statement",
        "pass_statement",
        "break_statement",
        "continue_statement",
        "global_statement",
        "nonlocal_statement",
        "import_statement",
        "import_from_statement",
        "future_import_statement",
        "type_alias_statement",
        "if_statement",
        "for_statement",
        "while_statement",
        "with_statement",
        "try_statement",
        "match_statement",
        "function_definition",
        "class_definition",
    }
)

_COMPREHENSION_TYPES = frozenset(
    {
        "list_comprehension",
        "set_comprehension",
        "dictionary_comprehension",
        "generator_expression",
    }
)


def _node_text(node: Node, source: bytes) -> str:
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _ident_text(node: Node, source: bytes) -> str:
    return unicodedata.normalize("NFKC", _node_text(node, source))


def _is_static_string_node(node: Node) -> bool:
    """Return True if `node` is a string or concatenated_string with no interpolations."""
    if node.type == "string":
        return not any(child.type == "interpolation" for child in node.children)
    if node.type == "concatenated_string":
        return all(
            _is_static_string_node(child)
            for child in node.named_children
            if child.type != "comment"
        )
    return False


def _is_docstring_stmt(stmt: Node) -> bool:
    """Return True if `stmt` is an expression_statement holding only a static string literal."""
    if stmt.type != "expression_statement":
        return False
    named = [c for c in stmt.named_children if c.type != "comment"]
    return len(named) == 1 and _is_static_string_node(named[0])


def _unwrap_parens(node: Node) -> Node:
    """Unwrap redundant parenthesized_expression wrappers around a single inner expression."""
    curr = node
    while curr.type == "parenthesized_expression":
        named = [c for c in curr.named_children if c.type != "comment"]
        if len(named) != 1:
            break
        curr = named[0]
    return curr


def _string_prefix(node: Node, source: bytes) -> str:
    """Extract normalized prefix flags (e.g. 'f', 'b', 'r') from a string_start token."""
    for child in node.children:
        if child.type == "string_start":
            raw = _node_text(child, source)
            prefix = raw.rstrip("\"'")
            return "".join(sorted(prefix.lower()))
    return ""


def _safe_literal_token(node: Node, source: bytes) -> list[str] | None:
    """Return a canonical literal token for pure constants, or None to fall back."""
    raw = _node_text(node, source)
    try:
        value = ast.literal_eval(raw)
    except (SyntaxError, ValueError, TypeError, MemoryError, RecursionError):
        return None
    if isinstance(value, (str, bytes, int, float, complex, bool)) or value is None:
        return ["LIT", type(value).__name__, repr(value)]
    return None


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


def _collect_target_names(node: Node, source: bytes, out: set[str]) -> None:
    """Collect variable names bound by an assignment, loop, or pattern target."""
    if node.type == "identifier":
        out.add(_ident_text(node, source))
        return
    if node.type in ("attribute", "subscript"):
        return
    if node.type in (
        "pattern_list",
        "tuple_pattern",
        "list_pattern",
        "list_splat_pattern",
        "dictionary_splat_pattern",
        "parenthesized_expression",
        "expression_list",
        "as_pattern_target",
    ):
        for child in node.named_children:
            if child.type != "comment":
                _collect_target_names(child, source, out)
        return
    if node.type == "as_pattern":
        alias = node.child_by_field_name("alias")
        if alias is not None:
            _collect_target_names(alias, source, out)
        return


def _collect_case_pattern_names(node: Node, source: bytes, out: set[str]) -> None:
    """Collect capture variable names bound by a match/case pattern."""
    if node.type == "case_pattern":
        for child in node.named_children:
            if child.type != "comment":
                _collect_case_pattern_names(child, source, out)
        return
    if node.type == "dotted_name":
        named = [c for c in node.named_children if c.type != "comment"]
        if len(named) == 1 and named[0].type == "identifier":
            ident = _ident_text(named[0], source)
            if ident != "_":
                out.add(ident)
        return
    if node.type == "identifier":
        ident = _ident_text(node, source)
        if ident != "_":
            out.add(ident)
        return
    if node.type == "as_pattern":
        named = [c for c in node.named_children if c.type != "comment"]
        if len(named) >= 2:
            _collect_case_pattern_names(named[0], source, out)
            _collect_case_pattern_names(named[-1], source, out)
        return
    if node.type == "class_pattern":
        # First dotted_name is the class being matched (significant), not a capture.
        skipped_cls = False
        for child in node.named_children:
            if child.type == "comment":
                continue
            if not skipped_cls and child.type == "dotted_name":
                skipped_cls = True
                continue
            _collect_case_pattern_names(child, source, out)
        return
    if node.type == "keyword_pattern":
        # First identifier is the keyword attribute name (significant).
        named = [c for c in node.named_children if c.type != "comment"]
        if len(named) >= 2:
            _collect_case_pattern_names(named[-1], source, out)
        return
    if node.type == "dict_pattern":
        # Key expressions are values; only value patterns after ':' can capture.
        for child in node.named_children:
            if child.type == "case_pattern":
                _collect_case_pattern_names(child, source, out)
        return
    if node.type in (
        "list_pattern",
        "tuple_pattern",
        "union_pattern",
        "splat_pattern",
        "complex_pattern",
    ):
        for child in node.named_children:
            if child.type != "comment":
                _collect_case_pattern_names(child, source, out)


def _collect_param_names(params_node: Node | None, source: bytes) -> list[str]:
    """Collect parameter names in declaration order."""
    if params_node is None:
        return []
    names: list[str] = []
    for child in params_node.named_children:
        if child.type in ("comment", "positional_separator", "keyword_separator"):
            continue
        if child.type == "identifier":
            names.append(_ident_text(child, source))
        elif child.type in ("typed_parameter", "default_parameter", "typed_default_parameter"):
            name_node = child.child_by_field_name("name")
            if name_node is None:
                for sub in child.named_children:
                    if sub.type in ("identifier", "list_splat_pattern", "dictionary_splat_pattern"):
                        name_node = sub
                        break
            if name_node is not None:
                target_set: set[str] = set()
                _collect_target_names(name_node, source, target_set)
                if name_node.type == "identifier":
                    names.append(_ident_text(name_node, source))
                else:
                    names.extend(sorted(target_set))
        elif child.type in ("list_splat_pattern", "dictionary_splat_pattern"):
            for sub in child.named_children:
                if sub.type == "identifier":
                    names.append(_ident_text(sub, source))
                    break
    return names


def _collect_function_locals(func_node: Node, source: bytes) -> tuple[list[str], set[str]]:
    """Collect ordered parameter names and local variable names for a single function scope.

    Names declared `global` or `nonlocal`, as well as imported names, are excluded
    so they stay significant.
    """
    params = _collect_param_names(func_node.child_by_field_name("parameters"), source)
    locals_set: set[str] = set(params)
    excluded: set[str] = set()

    body = func_node.child_by_field_name("body")
    if body is None:
        return params, locals_set

    stack: list[Node] = list(body.children)
    while stack:
        node = stack.pop()
        ntype = node.type

        # Stop descending into nested scopes (but record nested def/class name).
        if ntype in ("function_definition", "class_definition"):
            name_node = node.child_by_field_name("name")
            if name_node is not None and name_node.type == "identifier":
                locals_set.add(_ident_text(name_node, source))
            continue
        if ntype == "lambda" or ntype in _COMPREHENSION_TYPES:
            # Comprehension iterables and lambda defaults execute in this scope.
            if ntype == "lambda":
                pnode = node.child_by_field_name("parameters")
                if pnode is not None:
                    for ch in pnode.named_children:
                        if ch.type == "default_parameter":
                            val = ch.child_by_field_name("value")
                            if val is not None:
                                stack.append(val)
            else:
                for ch in node.children:
                    if ch.type == "for_in_clause":
                        right = ch.child_by_field_name("right")
                        if right is not None:
                            stack.append(right)
                        break
            continue

        if ntype in ("global_statement", "nonlocal_statement"):
            for child in node.children:
                if child.type == "identifier" and not child.is_missing:
                    excluded.add(_ident_text(child, source))
            continue

        if ntype in ("import_statement", "import_from_statement", "future_import_statement"):
            # Keep imported names significant (never alpha-rename them).
            continue

        if ntype in ("assignment", "augmented_assignment"):
            left = node.child_by_field_name("left")
            if left is not None:
                _collect_target_names(left, source, locals_set)
            right = node.child_by_field_name("right")
            if right is not None:
                stack.append(right)
            # Also visit attribute/subscript sub-expressions on the LHS (e.g. a[k := 1] = 2).
            if left is not None and left.type in ("attribute", "subscript"):
                stack.append(left)
            continue

        if ntype == "named_expression":
            name_node = node.child_by_field_name("name")
            if name_node is not None and name_node.type == "identifier":
                locals_set.add(_ident_text(name_node, source))
            val = node.child_by_field_name("value")
            if val is not None:
                stack.append(val)
            continue

        if ntype == "for_statement":
            left = node.child_by_field_name("left")
            if left is not None:
                _collect_target_names(left, source, locals_set)
            for child in node.children:
                if child != left:
                    stack.append(child)
            continue

        if ntype in ("with_item", "except_clause"):
            val = node.child_by_field_name("value")
            if val is not None and val.type == "as_pattern":
                alias = val.child_by_field_name("alias")
                if alias is not None:
                    _collect_target_names(alias, source, locals_set)
            stack.extend(node.children)
            continue

        if ntype == "case_clause":
            for child in node.children:
                if child.type == "case_pattern":
                    _collect_case_pattern_names(child, source, locals_set)
                else:
                    stack.append(child)
            continue

        stack.extend(node.children)

    locals_set -= excluded
    return params, locals_set


def _collect_comp_locals(comp_node: Node, source: bytes) -> set[str]:
    """Collect target names bound across all `for_in_clause`s of a comprehension."""
    targets: set[str] = set()
    for child in comp_node.children:
        if child.type == "for_in_clause":
            left = child.child_by_field_name("left")
            if left is not None:
                _collect_target_names(left, source, targets)
    return targets


class _Normalizer:
    """Serialize a function AST subtree into a canonical normalized form."""

    def __init__(self, source: bytes, root_func_name: str) -> None:
        self._source = source
        self._root_func_name = root_func_name
        self._counter = _Counter()
        self.statement_count = 0
        self.body_node_count = 0

    def normalize_function(self, func_node: Node) -> tuple[object, int, int]:
        """Return (canonical_tree, statement_count, body_node_count) for `func_node`."""
        parent = func_node.parent
        decorators: list[object] = []
        if parent is not None and parent.type == "decorated_definition":
            empty_scope = _Scope(counter=self._counter)
            for child in parent.children:
                if child.type == "decorator":
                    decorators.append(
                        self._walk(child, empty_scope, in_body=False, is_root_def=False)
                    )

        tree = self._walk_func_def(
            func_node,
            parent_scope=None,
            is_root_def=True,
            in_body=False,
        )
        if decorators:
            return ["decorated", decorators, tree], self.statement_count, self.body_node_count
        return tree, self.statement_count, self.body_node_count

    def _walk_func_def(
        self,
        func_node: Node,
        parent_scope: _Scope | None,
        *,
        is_root_def: bool,
        in_body: bool,
    ) -> list[object]:
        if in_body:
            self.statement_count += 1
            self.body_node_count += 1

        params_order, locals_set = _collect_function_locals(func_node, self._source)
        scope = (
            _Scope(counter=self._counter, locals_set=locals_set)
            if parent_scope is None
            else parent_scope.child(locals_set)
        )

        # Bind parameters in deterministic declaration order first.
        for pname in params_order:
            if pname in locals_set:
                scope.bind(pname)

        is_async = any(c.type == "async" for c in func_node.children)
        parts: list[object] = ["function_definition", "async" if is_async else "sync"]

        # Function name: always normalized away for the root function; resolved
        # as a local if it is a nested function.
        if is_root_def:
            parts.append(["name", "<FUNC>"])
        else:
            name_node = func_node.child_by_field_name("name")
            if name_node is not None and parent_scope is not None:
                raw_name = _ident_text(name_node, self._source)
                resolved = parent_scope.resolve(raw_name)
                parts.append(["name", resolved if resolved is not None else raw_name])

        # Parameters: defaults execute in parent_scope (or empty scope for root).
        default_scope = parent_scope if parent_scope is not None else _Scope(counter=self._counter)
        params_node = func_node.child_by_field_name("parameters")
        if params_node is not None:
            parts.append(
                [
                    "parameters",
                    self._walk_parameters(params_node, scope, default_scope),
                ]
            )

        # Return annotation (kept significant; not rewritten by local names).
        return_type = func_node.child_by_field_name("return_type")
        if return_type is not None:
            parts.append(
                [
                    "return_type",
                    self._walk(return_type, default_scope, in_body=False, is_root_def=False),
                ]
            )

        # Body (stripping leading static docstring).
        body_node = func_node.child_by_field_name("body")
        if body_node is not None:
            parts.append(
                [
                    "body",
                    self._walk_block(body_node, scope, strip_docstring=True),
                ]
            )

        return parts

    def _walk_parameters(
        self,
        params_node: Node,
        func_scope: _Scope,
        default_scope: _Scope,
    ) -> list[object]:
        items: list[object] = []
        for child in params_node.children:
            if child.type in _IGNORED_PUNCTUATION:
                continue
            if child.type == "identifier":
                items.append(self._resolve_ident(child, func_scope))
            elif child.type in (
                "typed_parameter",
                "default_parameter",
                "typed_default_parameter",
            ):
                entry: list[object] = [child.type]
                for i in range(child.child_count):
                    sub = child.child(i)
                    if sub is None or sub.type in _IGNORED_PUNCTUATION:
                        continue
                    fname = child.field_name_for_child(i)
                    if fname == "type":
                        entry.append(
                            [
                                "type",
                                self._walk(sub, default_scope, in_body=False, is_root_def=False),
                            ]
                        )
                    elif fname == "value":
                        entry.append(
                            [
                                "value",
                                self._walk(sub, default_scope, in_body=False, is_root_def=False),
                            ]
                        )
                    elif fname == "name" or sub.type in (
                        "identifier",
                        "list_splat_pattern",
                        "dictionary_splat_pattern",
                    ):
                        entry.append(self._walk(sub, func_scope, in_body=False, is_root_def=False))
                    elif sub.type == "=":
                        entry.append("=")
                    else:
                        entry.append(
                            self._walk(sub, default_scope, in_body=False, is_root_def=False)
                        )
                items.append(entry)
            else:
                items.append(self._walk(child, func_scope, in_body=False, is_root_def=False))
        return items

    def _walk_block(
        self,
        block_node: Node,
        scope: _Scope,
        *,
        strip_docstring: bool,
    ) -> list[object]:
        stmts: list[object] = []
        first_seen = False
        for child in block_node.children:
            if child.type in _IGNORED_PUNCTUATION:
                continue
            if strip_docstring and not first_seen:
                first_seen = True
                if _is_docstring_stmt(child):
                    continue
            else:
                first_seen = True
            stmts.append(self._walk(child, scope, in_body=True, is_root_def=False))
        return ["block", stmts]

    def _resolve_ident(self, node: Node, scope: _Scope) -> list[str]:
        raw = _ident_text(node, self._source)
        resolved = scope.resolve(raw)
        if resolved is not None:
            return ["VAR", resolved]
        return ["NAME", raw]

    def _is_direct_self_call(self, call_func_node: Node, scope: _Scope) -> bool:
        """Return True if a call target is an unshadowed bare identifier matching root func name."""
        target = _unwrap_parens(call_func_node)
        if target.type != "identifier":
            return False
        raw = _ident_text(target, self._source)
        if raw != self._root_func_name:
            return False
        return scope.resolve(raw) is None

    def _walk(
        self,
        node: Node,
        scope: _Scope,
        *,
        in_body: bool,
        is_root_def: bool,
    ) -> object:
        node = _unwrap_parens(node)
        ntype = node.type

        if ntype == "function_definition":
            return self._walk_func_def(
                node,
                parent_scope=scope,
                is_root_def=is_root_def,
                in_body=in_body,
            )

        if in_body:
            if ntype in _STATEMENT_TYPES:
                self.statement_count += 1
            self.body_node_count += 1

        if ntype == "identifier":
            return self._resolve_ident(node, scope)

        if ntype == "true":
            return ["LIT", "bool", "True"]
        if ntype == "false":
            return ["LIT", "bool", "False"]
        if ntype == "none":
            return ["LIT", "NoneType", "None"]
        if ntype == "ellipsis":
            return ["LIT", "ellipsis", "Ellipsis"]

        if ntype in ("integer", "float"):
            tok = _safe_literal_token(node, self._source)
            if tok is not None:
                return tok
            return [ntype, _node_text(node, self._source)]

        if ntype in ("string", "concatenated_string"):
            if _is_static_string_node(node):
                tok = _safe_literal_token(node, self._source)
                if tok is not None:
                    return tok
            # Interpolated f-string or fallback: keep prefix & content, walk expressions.
            parts: list[object] = [ntype, _string_prefix(node, self._source)]
            for child in node.children:
                if child.type in ("string_start", "string_end", "comment"):
                    continue
                if child.type == "string_content":
                    parts.append(["content", _node_text(child, self._source)])
                elif child.type == "interpolation":
                    parts.append(self._walk(child, scope, in_body=in_body, is_root_def=False))
                else:
                    parts.append(self._walk(child, scope, in_body=in_body, is_root_def=False))
            return parts

        if ntype == "block":
            return self._walk_block(node, scope, strip_docstring=False)

        if ntype == "class_definition":
            return self._walk_class_def(node, scope, in_body=in_body)

        if ntype == "call":
            return self._walk_call(node, scope, in_body=in_body)

        if ntype == "attribute":
            obj = node.child_by_field_name("object")
            attr = node.child_by_field_name("attribute")
            return [
                "attribute",
                self._walk(obj, scope, in_body=in_body, is_root_def=False) if obj else None,
                ["ATTR", _ident_text(attr, self._source)] if attr else None,
            ]

        if ntype == "keyword_argument":
            kw_name = node.child_by_field_name("name")
            kw_val = node.child_by_field_name("value")
            return [
                "keyword_argument",
                ["KW", _ident_text(kw_name, self._source)] if kw_name else None,
                self._walk(kw_val, scope, in_body=in_body, is_root_def=False) if kw_val else None,
            ]

        if ntype == "lambda":
            return self._walk_lambda(node, scope, in_body=in_body)

        if ntype in _COMPREHENSION_TYPES:
            return self._walk_comprehension(node, scope, in_body=in_body)

        if ntype in ("global_statement", "nonlocal_statement"):
            names = [
                _ident_text(c, self._source)
                for c in node.children
                if c.type == "identifier" and not c.is_missing
            ]
            return [ntype, names]

        if ntype in ("import_statement", "import_from_statement", "future_import_statement"):
            return self._walk_verbatim_tokens(node)

        if ntype == "case_pattern":
            return self._walk_case_pattern(node, scope, in_body=in_body)

        if node.child_count == 0:
            return [ntype, _node_text(node, self._source)]

        children_out: list[object] = []
        for i in range(node.child_count):
            child = node.child(i)
            if child is None or child.type in _IGNORED_PUNCTUATION:
                continue
            fname = node.field_name_for_child(i)
            walked = self._walk(child, scope, in_body=in_body, is_root_def=False)
            children_out.append([fname, walked] if fname else walked)
        return [ntype, children_out]

    def _walk_verbatim_tokens(self, node: Node) -> list[object]:
        """Serialize a node's type/token structure without alpha-renaming or formatting."""
        if node.child_count == 0:
            return [node.type, _node_text(node, self._source)]
        children_out: list[object] = []
        for i in range(node.child_count):
            child = node.child(i)
            if child is None or child.type in _IGNORED_PUNCTUATION:
                continue
            children_out.append(self._walk_verbatim_tokens(child))
        return [node.type, children_out]

    def _walk_class_def(self, node: Node, scope: _Scope, *, in_body: bool) -> list[object]:
        parts: list[object] = ["class_definition"]
        name_node = node.child_by_field_name("name")
        if name_node is not None:
            raw_name = _ident_text(name_node, self._source)
            resolved = scope.resolve(raw_name)
            parts.append(["name", resolved if resolved is not None else raw_name])
        supers = node.child_by_field_name("superclasses")
        if supers is not None:
            parts.append(["superclasses", self._walk(supers, scope, in_body=in_body, is_root_def=False)])
        body = node.child_by_field_name("body")
        if body is not None:
            # Class bodies do not introduce function locals for their attributes.
            parts.append(["body", self._walk_block(body, scope, strip_docstring=True)])
        return parts

    def _walk_call(self, node: Node, scope: _Scope, *, in_body: bool) -> list[object]:
        func_node = node.child_by_field_name("function")
        args_node = node.child_by_field_name("arguments")
        if func_node is not None and self._is_direct_self_call(func_node, scope):
            if in_body:
                self.body_node_count += 1
            func_repr: object = ["FUNC", "<FUNC>"]
        elif func_node is not None:
            func_repr = self._walk(func_node, scope, in_body=in_body, is_root_def=False)
        else:
            func_repr = None
        args_repr = (
            self._walk(args_node, scope, in_body=in_body, is_root_def=False)
            if args_node is not None
            else None
        )
        return ["call", func_repr, args_repr]

    def _walk_lambda(self, node: Node, parent_scope: _Scope, *, in_body: bool) -> list[object]:
        params_node = node.child_by_field_name("parameters")
        params = _collect_param_names(params_node, self._source)
        child_scope = parent_scope.child(set(params))
        for pname in params:
            child_scope.bind(pname)
        params_repr = (
            self._walk_parameters(params_node, child_scope, parent_scope)
            if params_node is not None
            else []
        )
        body_node = node.child_by_field_name("body")
        body_repr = (
            self._walk(body_node, child_scope, in_body=in_body, is_root_def=False)
            if body_node is not None
            else None
        )
        return ["lambda", params_repr, body_repr]

    def _walk_comprehension(
        self,
        node: Node,
        parent_scope: _Scope,
        *,
        in_body: bool,
    ) -> list[object]:
        clauses: list[object] = []
        current_scope = parent_scope
        for child in node.children:
            if child.type == "for_in_clause":
                right = child.child_by_field_name("right")
                right_repr = (
                    self._walk(right, current_scope, in_body=in_body, is_root_def=False)
                    if right is not None
                    else None
                )
                target_names: set[str] = set()
                left = child.child_by_field_name("left")
                if left is not None:
                    _collect_target_names(left, self._source, target_names)
                current_scope = current_scope.child(target_names)
                left_repr = (
                    self._walk(left, current_scope, in_body=in_body, is_root_def=False)
                    if left is not None
                    else None
                )
                is_async = any(c.type == "async" for c in child.children)
                clauses.append(
                    ["for_in_clause", "async" if is_async else "sync", left_repr, right_repr]
                )
            elif child.type == "if_clause":
                clauses.append(self._walk(child, current_scope, in_body=in_body, is_root_def=False))

        body_node = node.child_by_field_name("body")
        body_repr = (
            self._walk(body_node, current_scope, in_body=in_body, is_root_def=False)
            if body_node is not None
            else None
        )
        return [node.type, body_repr, clauses]

    def _walk_case_pattern(self, node: Node, scope: _Scope, *, in_body: bool) -> list[object]:
        parts: list[object] = []
        for child in node.named_children:
            if child.type == "comment":
                continue
            parts.append(self._walk_pattern_inner(child, scope, in_body=in_body))
        return ["case_pattern", parts]

    def _walk_pattern_inner(self, node: Node, scope: _Scope, *, in_body: bool) -> object:
        ntype = node.type
        if ntype == "dotted_name":
            named = [c for c in node.named_children if c.type != "comment"]
            if len(named) == 1 and named[0].type == "identifier":
                ident = _ident_text(named[0], self._source)
                if ident == "_":
                    return ["WILDCARD"]
                return self._resolve_ident(named[0], scope)
            return ["DOTTED_NAME", _node_text(node, self._source)]
        if ntype == "class_pattern":
            items: list[object] = []
            skipped_cls = False
            for child in node.named_children:
                if child.type == "comment":
                    continue
                if not skipped_cls and child.type == "dotted_name":
                    skipped_cls = True
                    items.append(["CLASS", _node_text(child, self._source)])
                else:
                    items.append(self._walk_pattern_inner(child, scope, in_body=in_body))
            return ["class_pattern", items]
        if ntype == "keyword_pattern":
            named = [c for c in node.named_children if c.type != "comment"]
            if len(named) >= 2:
                return [
                    "keyword_pattern",
                    ["KW", _ident_text(named[0], self._source)],
                    self._walk_pattern_inner(named[-1], scope, in_body=in_body),
                ]
        if ntype == "case_pattern":
            return self._walk_case_pattern(node, scope, in_body=in_body)
        if ntype in ("as_pattern", "list_pattern", "tuple_pattern", "union_pattern", "splat_pattern"):
            return [
                ntype,
                [
                    self._walk_pattern_inner(c, scope, in_body=in_body)
                    for c in node.named_children
                    if c.type != "comment"
                ],
            ]
        return self._walk(node, scope, in_body=in_body, is_root_def=False)


def fingerprint_function(
    func_node: Node,
    source: bytes,
    *,
    name: str,
    qualname: str,
    def_line: int,
    is_async: bool,
) -> FunctionFingerprint | None:
    """Compute a deterministic normalized AST fingerprint for a `function_definition` node."""
    if func_node.has_error:
        return None
    parent = func_node.parent
    if parent is not None and parent.type == "decorated_definition" and parent.has_error:
        return None

    normalizer = _Normalizer(source, root_func_name=name)
    canonical_tree, statement_count, body_node_count = normalizer.normalize_function(func_node)
    serialized = json.dumps(canonical_tree, separators=(",", ":"), ensure_ascii=True)
    digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()

    return FunctionFingerprint(
        qualname=qualname,
        name=name,
        def_line=def_line,
        is_async=is_async,
        fingerprint=digest,
        statement_count=statement_count,
        body_node_count=body_node_count,
    )
