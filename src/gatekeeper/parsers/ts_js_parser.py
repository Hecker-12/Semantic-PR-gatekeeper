"""Deterministic Tree-sitter TypeScript/JavaScript AST parser for Gatekeeper."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path, PurePath

import tree_sitter_javascript as tsjs
import tree_sitter_typescript as tsts
from tree_sitter import Language, Node, Parser, Query, QueryCursor

from gatekeeper.parsers.base import (
    node_text,
    normalize_source,
    register_parser,
    resolve_rel_path,
)
from gatekeeper.parsers.models import (
    DynamicImport,
    ImportedName,
    ImportStatement,
    ParsedFile,
)

from gatekeeper.parsers.paths import TS_JS_CHECKED_EXTS
from gatekeeper.parsers.suppressions import extract_suppressions

TS_JS_EXTENSIONS: frozenset[str] = frozenset(TS_JS_CHECKED_EXTS)
_INDEX_FILENAMES: frozenset[str] = frozenset({"index.ts", "index.tsx", "index.js", "index.jsx"})

_FUNCTION_NODE_TYPES: frozenset[str] = frozenset(
    {
        "function_declaration",
        "function_expression",
        "generator_function_declaration",
        "generator_function",
        "arrow_function",
        "method_definition",
    }
)

_QUERY_SRC = """
    (import_statement) @import_stmt
    (export_statement) @export_stmt
    (call_expression) @call_expr
    (comment) @comment
    (ERROR) @syntax_error
    (MISSING) @missing_node
"""

_TS_LANGUAGE = Language(tsts.language_typescript())
_TSX_LANGUAGE = Language(tsts.language_tsx())
_JS_LANGUAGE = Language(tsjs.language())

_TS_PARSER = Parser(_TS_LANGUAGE)
_TSX_PARSER = Parser(_TSX_LANGUAGE)
_JS_PARSER = Parser(_JS_LANGUAGE)

_TS_QUERY = Query(_TS_LANGUAGE, _QUERY_SRC)
_TSX_QUERY = Query(_TSX_LANGUAGE, _QUERY_SRC)
_JS_QUERY = Query(_JS_LANGUAGE, _QUERY_SRC)

_ESCAPE_RE = re.compile(
    r"\\(?:u\{([0-9a-fA-F]+)\}|u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|(\r?\n)|(.))"
)
_SIMPLE_ESCAPES: dict[str, str] = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    "b": "\b",
    "f": "\f",
    "v": "\v",
    "0": "\0",
    "\\": "\\",
    "'": "'",
    '"': '"',
    "`": "`",
}


def _select_grammar(rel_path: PurePath) -> tuple[str, Parser, Query]:
    """Return `(dialect_language, parser, query)` for a `.ts`, `.tsx`, `.js`, or `.jsx` path."""
    suffix = rel_path.suffix.lower()
    if suffix == ".ts":
        return "typescript", _TS_PARSER, _TS_QUERY
    if suffix == ".tsx":
        return "typescript", _TSX_PARSER, _TSX_QUERY
    if suffix in (".js", ".jsx"):
        return "javascript", _JS_PARSER, _JS_QUERY
    raise ValueError(f"Unsupported TS/JS extension for path: {rel_path!r}")


def parse_ts_js_file(path: Path, root: Path) -> ParsedFile:
    """Read and parse a `.ts`, `.tsx`, `.js`, or `.jsx` file relative to `root`."""
    resolved_path, rel_path = resolve_rel_path(path, root)
    return parse_ts_js_source(resolved_path.read_bytes(), rel_path)


def parse_ts_js_source(source: bytes, rel_path: PurePath) -> ParsedFile:
    """Parse TypeScript/JavaScript source bytes into a structured `ParsedFile`."""
    dialect, parser, query = _select_grammar(rel_path)
    normalized = normalize_source(source)
    content_hash = hashlib.sha256(normalized).hexdigest()
    tree = parser.parse(normalized)
    captures = QueryCursor(query).captures(tree.root_node)

    stmt_nodes = sorted(
        [*captures.get("import_stmt", []), *captures.get("export_stmt", [])],
        key=lambda node: node.start_byte,
    )
    call_nodes = sorted(captures.get("call_expr", []), key=lambda node: node.start_byte)
    error_nodes = sorted(
        [*captures.get("syntax_error", []), *captures.get("missing_node", [])],
        key=lambda node: node.start_byte,
    )
    comment_nodes = sorted(
        captures.get("comment", []),
        key=lambda node: node.start_byte,
    )
    suppressions = extract_suppressions(comment_nodes, normalized)

    imports: list[ImportStatement] = []
    for node in stmt_nodes:
        if node.type == "import_statement":
            parsed = _parse_import_statement(node, normalized)
        else:
            parsed = _parse_export_statement(node, normalized)
        if parsed is not None:
            imports.append(parsed)

    dynamic_imports: list[DynamicImport] = []
    for call_node in call_nodes:
        static_imp, dyn_imp = _parse_call_expression(call_node, normalized)
        if static_imp is not None:
            imports.append(static_imp)
        if dyn_imp is not None:
            dynamic_imports.append(dyn_imp)

    imports.sort(key=lambda item: (item.start_line, item.end_line, item.kind, item.module))
    error_lines = tuple(sorted({node.start_point.row + 1 for node in error_nodes}))
    has_syntax_errors = tree.root_node.has_error or bool(error_lines)

    return ParsedFile(
        path=rel_path.as_posix(),
        module=None,
        is_package=rel_path.name in _INDEX_FILENAMES,
        content_hash=content_hash,
        imports=tuple(imports),
        dynamic_imports=tuple(dynamic_imports),
        definitions=(),
        has_syntax_errors=has_syntax_errors,
        error_lines=error_lines,
        function_fingerprints=(),
        suppressions=suppressions,
        language=dialect,
    )


def _has_direct_token(node: Node, token_type: str) -> bool:
    """Return True if `node` has a direct anonymous child matching `token_type`."""
    return any(not child.is_named and child.type == token_type for child in node.children)


def _is_function_local(node: Node) -> bool:
    """Return True when enclosed inside a JS/TS function, generator, arrow, or method body."""
    child = node
    parent = child.parent
    while parent is not None:
        if parent.type in _FUNCTION_NODE_TYPES:
            body = parent.child_by_field_name("body")
            if body is not None and child == body:
                return True
        child = parent
        parent = child.parent
    return False


def _replace_escape(match: re.Match[str]) -> str:
    unicode_braced, unicode_4, hex_2, line_cont, simple = match.groups()
    if line_cont is not None:
        return ""
    if unicode_braced is not None:
        codepoint = int(unicode_braced, 16)
        return chr(codepoint) if 0 <= codepoint <= 0x10FFFF else match.group(0)
    if unicode_4 is not None:
        return chr(int(unicode_4, 16))
    if hex_2 is not None:
        return chr(int(hex_2, 16))
    if simple is not None:
        return _SIMPLE_ESCAPES.get(simple, simple)
    return match.group(0)


def _extract_static_string(node: Node | None, source: bytes) -> str | None:
    """Decode a plain JS/TS string literal or interpolation-free template literal."""
    if node is None or node.is_missing:
        return None
    if node.type == "string":
        raw = node_text(node, source)
        if len(raw) >= 2 and raw[0] == raw[-1] and raw[0] in ("'", '"'):
            return _ESCAPE_RE.sub(_replace_escape, raw[1:-1])
        return None
    if node.type == "template_string":
        if any(child.type == "template_substitution" for child in node.children):
            return None
        raw = node_text(node, source)
        if len(raw) >= 2 and raw[0] == "`" and raw[-1] == "`":
            return _ESCAPE_RE.sub(_replace_escape, raw[1:-1])
        return None
    return None


def _specifier_name(node: Node | None, source: bytes) -> str:
    """Decode an import/export specifier name (identifier or string literal)."""
    if node is None or node.is_missing:
        return ""
    if node.type == "string":
        decoded = _extract_static_string(node, source)
        return decoded if decoded is not None else node_text(node, source)
    return node_text(node, source)


def _parse_import_statement(node: Node, source: bytes) -> ImportStatement | None:
    """Parse an ES `import` or TS `import x = require(...)` statement."""
    start_line = node.start_point.row + 1
    end_line = node.end_point.row + 1
    stmt_is_type = _has_direct_token(node, "type")
    function_local = _is_function_local(node)

    # TypeScript `import x = require("./mod")`
    req_clause = next(
        (child for child in node.named_children if child.type == "import_require_clause"),
        None,
    )
    if req_clause is not None:
        module = _extract_static_string(req_clause.child_by_field_name("source"), source)
        if module is None:
            return None
        ident = next(
            (c for c in req_clause.named_children if c.type == "identifier"),
            None,
        )
        names = (ImportedName(name=node_text(ident, source)),) if ident is not None else ()
        return ImportStatement(
            kind="require",
            module=module,
            names=names,
            is_wildcard=False,
            is_side_effect=False,
            start_line=start_line,
            end_line=end_line,
            type_checking_only=stmt_is_type,
            function_local=function_local,
        )

    module = _extract_static_string(node.child_by_field_name("source"), source)
    if module is None:
        return None

    import_clause = next(
        (child for child in node.named_children if child.type == "import_clause"),
        None,
    )
    if import_clause is None:
        return ImportStatement(
            kind="import",
            module=module,
            names=(),
            is_wildcard=False,
            is_side_effect=True,
            start_line=start_line,
            end_line=end_line,
            type_checking_only=stmt_is_type,
            function_local=function_local,
        )

    names: list[ImportedName] = []
    has_default = False
    has_namespace = False
    specifier_count = 0
    type_specifier_count = 0

    for child in import_clause.named_children:
        if child.type == "identifier":
            has_default = True
            names.append(ImportedName(name="default", alias=node_text(child, source)))
        elif child.type == "namespace_import":
            has_namespace = True
            ns_ident = next((c for c in child.named_children if c.type == "identifier"), None)
            alias = node_text(ns_ident, source) if ns_ident is not None else None
            names.append(ImportedName(name="*", alias=alias))
        elif child.type == "named_imports":
            for spec in child.named_children:
                if spec.type != "import_specifier":
                    continue
                name_text = _specifier_name(spec.child_by_field_name("name"), source)
                if not name_text:
                    continue
                alias_node = spec.child_by_field_name("alias")
                alias_text = (
                    node_text(alias_node, source)
                    if alias_node is not None and not alias_node.is_missing
                    else None
                )
                specifier_count += 1
                if _has_direct_token(spec, "type"):
                    type_specifier_count += 1
                names.append(ImportedName(name=name_text, alias=alias_text))

    if not names:
        return ImportStatement(
            kind="import",
            module=module,
            names=(),
            is_wildcard=False,
            is_side_effect=True,
            start_line=start_line,
            end_line=end_line,
            type_checking_only=stmt_is_type,
            function_local=function_local,
        )

    all_inline_type = (
        not has_default
        and not has_namespace
        and specifier_count > 0
        and type_specifier_count == specifier_count
    )
    return ImportStatement(
        kind="import",
        module=module,
        names=tuple(names),
        is_wildcard=False,
        is_side_effect=False,
        start_line=start_line,
        end_line=end_line,
        type_checking_only=stmt_is_type or all_inline_type,
        function_local=function_local,
    )


def _parse_export_statement(node: Node, source: bytes) -> ImportStatement | None:
    """Parse an `export ... from` re-export statement (ignoring local declarations)."""
    source_node = node.child_by_field_name("source")
    module = _extract_static_string(source_node, source)
    if module is None:
        return None

    start_line = node.start_point.row + 1
    end_line = node.end_point.row + 1
    stmt_is_type = _has_direct_token(node, "type")
    function_local = _is_function_local(node)

    # `export type * from "./mod"` emits an ERROR('type') child in tree-sitter-typescript 0.23.2.
    err_child = next((c for c in node.children if c.type == "ERROR"), None)
    err_text = " ".join(node_text(err_child, source).split()) if err_child is not None else ""
    if _has_direct_token(node, "*") or err_text == "type *":
        is_type_wildcard = stmt_is_type or err_text in ("type", "type *")
        return ImportStatement(
            kind="export",
            module=module,
            names=(),
            is_wildcard=True,
            start_line=start_line,
            end_line=end_line,
            type_checking_only=is_type_wildcard,
            function_local=function_local,
        )

    # `export * as ns from "./mod"`
    ns_export = next(
        (child for child in node.named_children if child.type == "namespace_export"),
        None,
    )
    if ns_export is not None:
        ns_ident = next((c for c in ns_export.named_children if c.type == "identifier"), None)
        alias = node_text(ns_ident, source) if ns_ident is not None else None
        return ImportStatement(
            kind="export",
            module=module,
            names=(ImportedName(name="*", alias=alias),),
            is_wildcard=False,
            start_line=start_line,
            end_line=end_line,
            type_checking_only=stmt_is_type,
            function_local=function_local,
        )

    # `export { a, type B, c as d } from "./mod"`
    export_clause = next(
        (child for child in node.named_children if child.type == "export_clause"),
        None,
    )
    if export_clause is None:
        return None

    names: list[ImportedName] = []
    type_specifier_count = 0
    for spec in export_clause.named_children:
        if spec.type != "export_specifier":
            continue
        name_text = _specifier_name(spec.child_by_field_name("name"), source)
        if not name_text:
            continue
        alias_node = spec.child_by_field_name("alias")
        alias_text = (
            node_text(alias_node, source)
            if alias_node is not None and not alias_node.is_missing
            else None
        )
        if _has_direct_token(spec, "type"):
            type_specifier_count += 1
        names.append(ImportedName(name=name_text, alias=alias_text))

    if not names:
        return None

    all_inline_type = type_specifier_count == len(names)
    return ImportStatement(
        kind="export",
        module=module,
        names=tuple(names),
        is_wildcard=False,
        start_line=start_line,
        end_line=end_line,
        type_checking_only=stmt_is_type or all_inline_type,
        function_local=function_local,
    )


def _extract_first_call_arg(call_node: Node) -> Node | None:
    """Return the first non-comment argument node in a `call_expression`."""
    args_node = call_node.child_by_field_name("arguments")
    if args_node is None:
        return None
    for child in args_node.named_children:
        if child.type == "comment":
            continue
        return child
    return None


def _parse_call_expression(
    call_node: Node,
    source: bytes,
) -> tuple[ImportStatement | None, DynamicImport | None]:
    """Match bare `require(...)` and dynamic `import(...)` call expressions."""
    func_node = call_node.child_by_field_name("function")
    if func_node is None or func_node.is_missing:
        return None, None

    if func_node.type == "import":
        callee = "import"
        kind = "dynamic_import"
        is_lazy = True
    elif func_node.type == "identifier" and node_text(func_node, source) == "require":
        callee = "require"
        kind = "require"
        is_lazy = _is_function_local(call_node)
    else:
        return None, None

    start_line = call_node.start_point.row + 1
    end_line = call_node.end_point.row + 1
    first_arg = _extract_first_call_arg(call_node)
    target = _extract_static_string(first_arg, source)

    if target is not None:
        return (
            ImportStatement(
                kind=kind,
                module=target,
                names=(),
                is_wildcard=False,
                is_side_effect=False,
                start_line=start_line,
                end_line=end_line,
                type_checking_only=False,
                function_local=is_lazy,
            ),
            None,
        )

    return (
        None,
        DynamicImport(
            callee=callee,
            target=None,
            line=start_line,
            type_checking_only=False,
            function_local=_is_function_local(call_node),
        ),
    )


class TsJsParser:
    """`SourceParser` adapter for TypeScript and JavaScript (`.ts`, `.tsx`, `.js`, `.jsx`)."""

    extensions: frozenset[str] = TS_JS_EXTENSIONS

    def __init__(self, language: str = "typescript") -> None:
        self._language = language

    @property
    def language(self) -> str:
        return self._language

    def parse_source(self, source: bytes, rel_path: PurePath) -> ParsedFile:
        """Parse TS/JS source bytes into a structured `ParsedFile`."""
        return parse_ts_js_source(source, rel_path)

    def parse_file(self, path: Path, root: Path) -> ParsedFile:
        """Read and parse a TS/JS file relative to a repository root."""
        return parse_ts_js_file(path, root)


register_parser(TsJsParser("typescript"))
register_parser(TsJsParser("javascript"))
