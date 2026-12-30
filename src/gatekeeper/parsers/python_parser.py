"""Deterministic Tree-sitter Python AST parser for Gatekeeper."""

from __future__ import annotations

import ast
import codecs
import hashlib
import io
import os
import tokenize
import unicodedata
import warnings
from pathlib import Path, PurePath

import tree_sitter_python as tsp
from tree_sitter import Language, Node, Parser, Query, QueryCursor

from gatekeeper.parsers.base import register_parser
from gatekeeper.parsers.fingerprint import fingerprint_module
from gatekeeper.parsers.models import (
    Definition,
    DynamicImport,
    FunctionFingerprint,
    ImportedName,
    ImportStatement,
    ParsedFile,
)

LANGUAGE = Language(tsp.language())
parser = Parser(LANGUAGE)

_PARSE_QUERY = Query(
    LANGUAGE,
    """
    (import_statement) @import_stmt
    (import_from_statement) @import_from_stmt
    (future_import_statement) @future_import_stmt
    (call) @call_expr
    (class_definition) @class_def
    (function_definition) @func_def
    (ERROR) @syntax_error
    (MISSING) @missing_node
    """,
)

_UTF8_BOM = b"\xef\xbb\xbf"


def module_name_from_path(rel_path: PurePath) -> str | None:
    """Convert a relative repository path into a dotted Python module name."""
    if rel_path.is_absolute():
        raise ValueError(f"Expected a relative path, got {rel_path!r}")

    parts = rel_path.parts
    if not parts or rel_path.suffix != ".py":
        return None

    if parts[-1] == "__init__.py":
        if len(parts) == 1:
            return None
        segments = parts[:-1]
    else:
        segments = (*parts[:-1], rel_path.stem)

    if not all(segment.isidentifier() for segment in segments):
        return None

    return ".".join(segments)


def parse_file(path: Path, root: Path) -> ParsedFile:
    """Read and parse a Python file relative to a repository root."""
    resolved_root = root.resolve()
    resolved_path = path.resolve()
    resolved_path.relative_to(resolved_root)
    rel_path = Path(os.path.abspath(path)).relative_to(os.path.abspath(root))
    return parse_source(resolved_path.read_bytes(), rel_path)


def parse_source(source: bytes, rel_path: PurePath) -> ParsedFile:
    """Parse Python source bytes into a structured ParsedFile."""
    normalized = _normalize_source(source)
    content_hash = hashlib.sha256(normalized).hexdigest()
    tree = parser.parse(normalized)

    captures = QueryCursor(_PARSE_QUERY).captures(tree.root_node)

    import_nodes = sorted(
        [
            *captures.get("import_stmt", []),
            *captures.get("import_from_stmt", []),
            *captures.get("future_import_stmt", []),
        ],
        key=lambda node: node.start_byte,
    )
    call_nodes = sorted(
        captures.get("call_expr", []),
        key=lambda node: node.start_byte,
    )
    def_nodes = sorted(
        [
            *captures.get("class_def", []),
            *captures.get("func_def", []),
        ],
        key=lambda node: node.start_byte,
    )
    error_nodes = sorted(
        [
            *captures.get("syntax_error", []),
            *captures.get("missing_node", []),
        ],
        key=lambda node: node.start_byte,
    )

    typing_aliases, type_checking_aliases = _collect_type_checking_aliases(
        import_nodes, normalized
    )
    imports = tuple(
        parsed
        for node in import_nodes
        if (
            parsed := _parse_import_node(
                node,
                normalized,
                typing_aliases,
                type_checking_aliases,
            )
        )
        is not None
    )
    importlib_aliases, import_module_aliases = _collect_dynamic_import_aliases(imports)
    dynamic_imports = tuple(
        dyn
        for node in call_nodes
        if (
            dyn := _parse_dynamic_import(
                node,
                normalized,
                importlib_aliases,
                import_module_aliases,
                typing_aliases,
                type_checking_aliases,
            )
        )
        is not None
    )
    definitions = tuple(
        defn
        for node in def_nodes
        if (defn := _parse_definition(node, normalized)) is not None
    )

    disallowed_encoding = _has_disallowed_encoding(normalized)
    ast_failed, ast_error_line, parsed_ast = _check_ast_syntax(normalized)
    error_line_set = {node.start_point.row + 1 for node in error_nodes}
    if disallowed_encoding:
        error_line_set.add(1)
    if ast_error_line is not None:
        error_line_set.add(ast_error_line)
    error_lines = tuple(sorted(error_line_set))
    has_syntax_errors = (
        tree.root_node.has_error
        or bool(error_lines)
        or ast_failed
        or disallowed_encoding
    )

    function_fingerprints: tuple[FunctionFingerprint, ...] = ()
    if not has_syntax_errors and parsed_ast is not None:
        function_fingerprints = fingerprint_module(parsed_ast)

    module = module_name_from_path(rel_path)
    is_package = rel_path.name == "__init__.py"

    return ParsedFile(
        path=rel_path.as_posix(),
        module=module,
        is_package=is_package,
        content_hash=content_hash,
        imports=imports,
        dynamic_imports=dynamic_imports,
        definitions=definitions,
        has_syntax_errors=has_syntax_errors,
        error_lines=error_lines,
        function_fingerprints=function_fingerprints,
    )


def _normalize_source(source: bytes) -> bytes:
    """Strip a leading UTF-8 BOM and normalize CRLF and lone CR line endings to LF."""
    if source.startswith(_UTF8_BOM):
        source = source[len(_UTF8_BOM) :]
    return source.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _node_text(node: Node, source: bytes) -> str:
    """Decode the exact source slice for a Tree-sitter node."""
    return source[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def _ident_text(node: Node, source: bytes) -> str:
    """Decode an identifier node and normalize it with NFKC per PEP 3131."""
    return unicodedata.normalize("NFKC", _node_text(node, source))


def _collect_type_checking_aliases(
    import_nodes: list[Node],
    source: bytes,
) -> tuple[set[str], set[str]]:
    """Collect module aliases for `typing` and symbol aliases for `TYPE_CHECKING`."""
    typing_aliases: set[str] = {"typing"}
    type_checking_aliases: set[str] = {"TYPE_CHECKING"}

    for node in import_nodes:
        if node.type == "import_statement":
            for item in _parse_imported_items(node, source):
                if item.name == "typing" and item.alias is not None:
                    typing_aliases.add(item.alias)
        elif node.type == "import_from_statement":
            module, level = _extract_from_module(
                node.child_by_field_name("module_name"), source
            )
            if level == 0 and module == "typing":
                for item in _parse_imported_items(node, source):
                    if item.name == "TYPE_CHECKING":
                        type_checking_aliases.add(item.alias or item.name)

    return typing_aliases, type_checking_aliases


def _is_type_checking_guard(
    condition: Node | None,
    source: bytes,
    typing_aliases: set[str] | None = None,
    type_checking_aliases: set[str] | None = None,
) -> bool:
    """Return True if an `if` condition checks TYPE_CHECKING or (aliased) typing.TYPE_CHECKING."""
    if condition is None:
        return False
    tc_names = type_checking_aliases if type_checking_aliases is not None else {"TYPE_CHECKING"}
    mod_names = typing_aliases if typing_aliases is not None else {"typing"}
    if condition.type == "identifier":
        return _ident_text(condition, source) in tc_names
    if condition.type == "attribute":
        obj = condition.child_by_field_name("object")
        attr = condition.child_by_field_name("attribute")
        return (
            obj is not None
            and obj.type == "identifier"
            and _ident_text(obj, source) in mod_names
            and attr is not None
            and attr.type == "identifier"
            and _ident_text(attr, source) == "TYPE_CHECKING"
        )
    return False


def _is_type_checking_only(
    node: Node,
    source: bytes,
    typing_aliases: set[str] | None = None,
    type_checking_aliases: set[str] | None = None,
) -> bool:
    """Return True when nested inside the consequence of an `if TYPE_CHECKING` guard."""
    child = node
    parent = child.parent
    while parent is not None:
        if parent.type == "if_statement":
            consequence = parent.child_by_field_name("consequence")
            condition = parent.child_by_field_name("condition")
            if child == consequence and _is_type_checking_guard(
                condition, source, typing_aliases, type_checking_aliases
            ):
                return True
        child = parent
        parent = child.parent
    return False


def _is_function_local(node: Node) -> bool:
    """Return True when strictly enclosed within a function or lambda body."""
    child = node
    parent = child.parent
    while parent is not None:
        if parent.type in ("function_definition", "lambda"):
            body = parent.child_by_field_name("body")
            if body is not None and child == body:
                return True
        child = parent
        parent = child.parent
    return False


def _has_disallowed_encoding(normalized: bytes) -> bool:
    """Return True if encoding detection fails or reports a codec other than UTF-8 or ASCII."""
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(normalized).readline)
        canonical = codecs.lookup(encoding).name
    except Exception:
        return True
    return canonical not in ("utf-8", "ascii")


def _check_ast_syntax(normalized: bytes) -> tuple[bool, int | None, ast.Module | None]:
    """Run ast.parse as a secondary syntax check while suppressing SyntaxWarning."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            parsed = ast.parse(normalized)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        lineno = getattr(exc, "lineno", None)
        if isinstance(lineno, int) and lineno >= 1:
            return True, lineno, None
        return True, None, None
    return False, None, parsed


def _dotted_name_text(node: Node, source: bytes) -> str:
    """Join NFKC-normalized identifier children with '.' for dotted names."""
    if node.type == "dotted_name":
        parts = [
            _ident_text(child, source)
            for child in node.children
            if child.type == "identifier" and not child.is_missing
        ]
        return ".".join(parts)
    return _ident_text(node, source)


def _parse_imported_items(node: Node, source: bytes) -> tuple[ImportedName, ...]:
    """Extract ImportedName entries from a statement node's `name` fields."""
    items: list[ImportedName] = []
    for item_node in node.children_by_field_name("name"):
        if item_node.type == "aliased_import":
            name_node = item_node.child_by_field_name("name")
            alias_node = item_node.child_by_field_name("alias")
            if name_node is None or name_node.is_missing:
                continue
            name_text = _dotted_name_text(name_node, source)
            if not name_text:
                continue
            alias_text = (
                _ident_text(alias_node, source)
                if alias_node is not None and not alias_node.is_missing
                else None
            )
            items.append(ImportedName(name=name_text, alias=alias_text or None))
        elif not item_node.is_missing:
            name_text = _dotted_name_text(item_node, source)
            if name_text:
                items.append(ImportedName(name=name_text, alias=None))
    return tuple(items)


def _parse_import_node(
    node: Node,
    source: bytes,
    typing_aliases: set[str] | None = None,
    type_checking_aliases: set[str] | None = None,
) -> ImportStatement | None:
    """Convert an import, from-import, or __future__ import node to ImportStatement."""
    start_line = node.start_point.row + 1
    end_line = node.end_point.row + 1
    type_checking_only = _is_type_checking_only(
        node, source, typing_aliases, type_checking_aliases
    )
    function_local = _is_function_local(node)

    if node.type == "import_statement":
        names = _parse_imported_items(node, source)
        if not names:
            return None
        return ImportStatement(
            kind="import",
            module="",
            level=0,
            names=names,
            is_wildcard=False,
            start_line=start_line,
            end_line=end_line,
            type_checking_only=type_checking_only,
            function_local=function_local,
        )

    if node.type == "future_import_statement":
        names = _parse_imported_items(node, source)
        if not names:
            return None
        return ImportStatement(
            kind="from",
            module="__future__",
            level=0,
            names=names,
            is_wildcard=False,
            start_line=start_line,
            end_line=end_line,
            type_checking_only=type_checking_only,
            function_local=function_local,
        )

    # import_from_statement
    module, level = _extract_from_module(node.child_by_field_name("module_name"), source)
    is_wildcard = any(child.type == "wildcard_import" for child in node.children)
    names = () if is_wildcard else _parse_imported_items(node, source)

    if not is_wildcard and not names:
        return None

    return ImportStatement(
        kind="from",
        module=module,
        level=level,
        names=names,
        is_wildcard=is_wildcard,
        start_line=start_line,
        end_line=end_line,
        type_checking_only=type_checking_only,
        function_local=function_local,
    )


def _extract_from_module(module_node: Node | None, source: bytes) -> tuple[str, int]:
    """Extract (module_name, relative_level) from an import_from_statement's module_name."""
    if module_node is None or module_node.is_missing:
        return "", 0

    if module_node.type != "relative_import":
        return _dotted_name_text(module_node, source), 0

    level = 0
    module = ""
    for child in module_node.children:
        if child.type == "import_prefix":
            level += _node_text(child, source).count(".")
        elif child.type == "dotted_name" and not child.is_missing:
            module = _dotted_name_text(child, source)
    return module, level


def _collect_dynamic_import_aliases(
    imports: tuple[ImportStatement, ...],
) -> tuple[set[str], set[str]]:
    """Collect module aliases for `importlib` and symbol aliases for `import_module`."""
    importlib_aliases: set[str] = {"importlib"}
    import_module_aliases: set[str] = set()

    for stmt in imports:
        if stmt.kind == "import":
            for item in stmt.names:
                if item.name == "importlib" and item.alias is not None:
                    importlib_aliases.add(item.alias)
        elif stmt.kind == "from" and stmt.level == 0 and stmt.module == "importlib":
            for item in stmt.names:
                if item.name == "import_module":
                    import_module_aliases.add(item.alias or item.name)

    return importlib_aliases, import_module_aliases


def _extract_plain_string(node: Node, source: bytes) -> str | None:
    """Return the decoded string if `node` is a plain string literal (no f/b/t prefix)."""
    if node.type != "string":
        return None

    for child in node.children:
        if child.type == "interpolation":
            return None
        if child.type == "string_start":
            prefix = _node_text(child, source).lower()
            if any(flag in prefix for flag in ("b", "f", "t")):
                return None

    try:
        value = ast.literal_eval(_node_text(node, source))
    except (SyntaxError, ValueError):
        return None

    return value if isinstance(value, str) else None


def _extract_first_arg_string(call_node: Node, source: bytes) -> str | None:
    """Extract the first positional argument if it is a plain string literal."""
    args_node = call_node.child_by_field_name("arguments")
    if args_node is None:
        return None

    for child in args_node.named_children:
        if child.type == "comment":
            continue
        return _extract_plain_string(child, source)
    return None


def _parse_dynamic_import(
    call_node: Node,
    source: bytes,
    importlib_aliases: set[str],
    import_module_aliases: set[str],
    typing_aliases: set[str] | None = None,
    type_checking_aliases: set[str] | None = None,
) -> DynamicImport | None:
    """Match `__import__` and `importlib.import_module` calls (including aliases)."""
    func_node = call_node.child_by_field_name("function")
    if func_node is None or func_node.is_missing:
        return None

    callee: str | None = None
    if func_node.type == "identifier":
        ident = _ident_text(func_node, source)
        if ident == "__import__" or ident in import_module_aliases:
            callee = ident
    elif func_node.type == "attribute":
        obj = func_node.child_by_field_name("object")
        attr = func_node.child_by_field_name("attribute")
        if (
            obj is not None
            and obj.type == "identifier"
            and attr is not None
            and attr.type == "identifier"
        ):
            obj_text = _ident_text(obj, source)
            attr_text = _ident_text(attr, source)
            if obj_text in importlib_aliases and attr_text == "import_module":
                callee = f"{obj_text}.{attr_text}"

    if callee is None:
        return None

    return DynamicImport(
        callee=callee,
        target=_extract_first_arg_string(call_node, source),
        line=call_node.start_point.row + 1,
        type_checking_only=_is_type_checking_only(
            call_node, source, typing_aliases, type_checking_aliases
        ),
        function_local=_is_function_local(call_node),
    )


def _collect_global_names(func_node: Node, source: bytes) -> set[str]:
    """Return identifiers declared `global` directly within `func_node`'s own scope."""
    body = func_node.child_by_field_name("body")
    if body is None:
        return set()

    globals_set: set[str] = set()
    stack: list[Node] = list(body.children)
    while stack:
        node = stack.pop()
        if node.type in ("function_definition", "class_definition"):
            continue
        if node.type == "global_statement":
            for child in node.children:
                if child.type == "identifier" and not child.is_missing:
                    globals_set.add(_ident_text(child, source))
            continue
        stack.extend(node.children)
    return globals_set


def _compute_qualname(def_node: Node, name: str, source: bytes) -> str:
    """Compute Python __qualname__ including `<locals>` and `global` declarations."""
    enclosing: list[Node] = []
    curr = def_node.parent
    while curr is not None:
        if curr.type in ("class_definition", "function_definition"):
            enclosing.append(curr)
        curr = curr.parent

    chain = [*reversed(enclosing), def_node]
    parts: list[str] = []
    prev: Node | None = None

    for idx, node in enumerate(chain):
        is_target = idx == len(chain) - 1
        if is_target:
            node_name = name
        else:
            node_name_node = node.child_by_field_name("name")
            if node_name_node is None or node_name_node.is_missing:
                prev = node
                continue
            node_name = _ident_text(node_name_node, source)
            if not node_name:
                prev = node
                continue

        if (
            prev is not None
            and prev.type == "function_definition"
            and node_name in _collect_global_names(prev, source)
        ):
            parts.clear()

        parts.append(node_name)
        if not is_target and node.type == "function_definition":
            parts.append("<locals>")
        prev = node

    return ".".join(parts)


def _extract_decorators(def_node: Node, source: bytes) -> tuple[int, tuple[str, ...]]:
    """Extract (start_line, decorators) accounting for any enclosing decorated_definition."""
    def_line = def_node.start_point.row + 1
    parent = def_node.parent
    if parent is None or parent.type != "decorated_definition":
        return def_line, ()

    decorators: list[str] = []
    for child in parent.children:
        if child.type == "decorator":
            expr_children = [
                c for c in child.named_children if c.type != "comment" and not c.is_missing
            ]
            if expr_children:
                decorators.append(_node_text(expr_children[0], source))

    return parent.start_point.row + 1, tuple(decorators)


def _extract_bases(def_node: Node, source: bytes) -> tuple[str, ...]:
    """Extract base class expressions for a class_definition node."""
    superclasses = def_node.child_by_field_name("superclasses")
    if superclasses is None:
        return ()

    bases: list[str] = []
    for child in superclasses.named_children:
        if child.type in ("comment", "keyword_argument") or child.is_missing:
            continue
        bases.append(_node_text(child, source))
    return tuple(bases)


def _parse_definition(def_node: Node, source: bytes) -> Definition | None:
    """Convert a class_definition or function_definition node to Definition."""
    name_node = def_node.child_by_field_name("name")
    if name_node is None or name_node.is_missing:
        return None
    name = _ident_text(name_node, source)
    if not name:
        return None

    kind = "class" if def_node.type == "class_definition" else "function"
    def_line = def_node.start_point.row + 1
    end_line = def_node.end_point.row + 1
    start_line, decorators = _extract_decorators(def_node, source)
    is_async = kind == "function" and any(c.type == "async" for c in def_node.children)
    bases = _extract_bases(def_node, source) if kind == "class" else ()

    return Definition(
        kind=kind,
        name=name,
        qualname=_compute_qualname(def_node, name, source),
        start_line=start_line,
        def_line=def_line,
        end_line=end_line,
        is_async=is_async,
        decorators=decorators,
        bases=bases,
    )


class PythonParser:
    """`SourceParser` adapter wrapping the deterministic Python parser."""

    language: str = "python"
    extensions: frozenset[str] = frozenset({".py"})

    def parse_source(self, source: bytes, rel_path: PurePath) -> ParsedFile:
        """Parse Python source bytes into a structured ParsedFile."""
        return parse_source(source, rel_path)

    def parse_file(self, path: Path, root: Path) -> ParsedFile:
        """Read and parse a Python file relative to a repository root."""
        return parse_file(path, root)


register_parser(PythonParser())
