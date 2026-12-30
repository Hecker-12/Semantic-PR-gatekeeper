"""Tests for the Tree-sitter TypeScript/JavaScript parser."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from gatekeeper.parsers import (
    TS_JS_EXTENSIONS,
    ImportedName,
    SourceParser,
    TsJsParser,
    get_parser,
    parse_ts_js_file,
    parse_ts_js_source,
    registered_parser_languages,
)


def test_ts_js_parser_registered_and_matches_protocol() -> None:
    langs = registered_parser_languages()
    assert "typescript" in langs
    assert "javascript" in langs

    ts_parser = get_parser("typescript")
    js_parser = get_parser("javascript")
    assert isinstance(ts_parser, TsJsParser)
    assert isinstance(ts_parser, SourceParser)
    assert isinstance(js_parser, TsJsParser)
    assert ts_parser.extensions == TS_JS_EXTENSIONS == frozenset({".ts", ".tsx", ".js", ".jsx"})
    assert js_parser.extensions == TS_JS_EXTENSIONS


def test_ts_imports_and_type_only_detection() -> None:
    src = b"""\
import defA, { a, type T, b as c } from "./m1";
import type { OnlyType } from "./m2";
import type * as NS from "./m3";
import type DefOnly from "./m4";
import { type T1, type T2 } from "./m5";
import { type T3, val } from "./m6";
import * as All from "./m7";
import "./side-effect";
import {} from "./empty";
import eq = require("./eq");
import type eqT = require("./eqT");
"""
    parsed = parse_ts_js_source(src, PurePosixPath("src/app.ts"))
    assert parsed.language == "typescript"
    assert parsed.has_syntax_errors is False
    assert parsed.module is None
    assert parsed.is_package is False
    assert parsed.function_fingerprints == ()
    assert parsed.dynamic_imports == ()

    by_mod = {imp.module: imp for imp in parsed.imports}
    assert set(by_mod) == {
        "./m1",
        "./m2",
        "./m3",
        "./m4",
        "./m5",
        "./m6",
        "./m7",
        "./side-effect",
        "./empty",
        "./eq",
        "./eqT",
    }

    assert by_mod["./m1"].type_checking_only is False
    assert by_mod["./m1"].names == (
        ImportedName(name="default", alias="defA"),
        ImportedName(name="a"),
        ImportedName(name="T"),
        ImportedName(name="b", alias="c"),
    )
    assert by_mod["./m2"].type_checking_only is True
    assert by_mod["./m3"].type_checking_only is True
    assert by_mod["./m4"].type_checking_only is True
    assert by_mod["./m5"].type_checking_only is True
    assert by_mod["./m6"].type_checking_only is False
    assert by_mod["./m7"].type_checking_only is False
    assert by_mod["./m7"].names == (ImportedName(name="*", alias="All"),)
    assert by_mod["./side-effect"].is_side_effect is True
    assert by_mod["./side-effect"].names == ()
    assert by_mod["./side-effect"].type_checking_only is False
    assert by_mod["./empty"].is_side_effect is True
    assert by_mod["./eq"].kind == "require"
    assert by_mod["./eq"].type_checking_only is False
    assert by_mod["./eqT"].kind == "require"
    assert by_mod["./eqT"].type_checking_only is True


def test_export_from_statements_and_local_exports_ignored() -> None:
    src = b"""\
export { x, type Y, z as w } from "./e1";
export type { Z } from "./e2";
export { type A, type B } from "./e3";
export * from "./e4";
export * as E5 from "./e5";
export type * from "./e6";
export const localVal = 1;
export function localFn() { return localVal; }
export default class Local {}
"""
    parsed = parse_ts_js_source(src, PurePosixPath("src/index.ts"))
    assert parsed.is_package is True
    by_mod = {imp.module: imp for imp in parsed.imports}
    assert set(by_mod) == {"./e1", "./e2", "./e3", "./e4", "./e5", "./e6"}

    assert by_mod["./e1"].kind == "export"
    assert by_mod["./e1"].type_checking_only is False
    assert by_mod["./e2"].type_checking_only is True
    assert by_mod["./e3"].type_checking_only is True
    assert by_mod["./e4"].is_wildcard is True
    assert by_mod["./e4"].type_checking_only is False
    assert by_mod["./e5"].is_wildcard is False
    assert by_mod["./e5"].names == (ImportedName(name="*", alias="E5"),)
    assert by_mod["./e6"].is_wildcard is True
    assert by_mod["./e6"].type_checking_only is True


def test_require_and_dynamic_import_static_vs_dynamic() -> None:
    src = b"""\
const r1 = require("./r1");
const r2 = require(`./r2`);
const r3 = require(modName);
const r4 = require(`./dyn/${name}`);
const d1 = import("./d1");
const d2 = import(`./d2`, { with: { type: "json" } });
const d3 = import(target);
const d4 = obj.require("./ignored");

function load() {
  return require("./lazy-req");
}
const arrowLoad = () => require("./arrow-req");
"""
    parsed = parse_ts_js_source(src, PurePosixPath("src/loader.js"))
    assert parsed.language == "javascript"
    assert parsed.has_syntax_errors is False

    by_mod = {imp.module: imp for imp in parsed.imports}
    assert set(by_mod) == {"./r1", "./r2", "./d1", "./d2", "./lazy-req", "./arrow-req"}
    assert by_mod["./r1"].kind == "require"
    assert by_mod["./r1"].function_local is False
    assert by_mod["./r2"].kind == "require"
    assert by_mod["./lazy-req"].function_local is True
    assert by_mod["./arrow-req"].function_local is True
    assert by_mod["./d1"].kind == "dynamic_import"
    assert by_mod["./d1"].function_local is True
    assert by_mod["./d2"].kind == "dynamic_import"
    assert by_mod["./d2"].function_local is True

    dyn_callees = [(d.callee, d.target, d.line) for d in parsed.dynamic_imports]
    assert dyn_callees == [
        ("require", None, 3),
        ("require", None, 4),
        ("import", None, 7),
    ]


def test_tsx_and_jsx_parse_without_errors() -> None:
    tsx = b"""\
import React from "react";
import type { Props } from "./types";
export const App = (props: Props) => <div className="x">{props.label}</div>;
"""
    jsx = b"""\
import Button from "./Button";
export default function Page() { return <Button />; }
"""
    parsed_tsx = parse_ts_js_source(tsx, PurePosixPath("src/App.tsx"))
    parsed_jsx = parse_ts_js_source(jsx, PurePosixPath("src/Page.jsx"))
    assert parsed_tsx.language == "typescript"
    assert parsed_tsx.has_syntax_errors is False
    assert len(parsed_tsx.imports) == 2
    assert parsed_jsx.language == "javascript"
    assert parsed_jsx.has_syntax_errors is False
    assert len(parsed_jsx.imports) == 1


def test_normalization_syntax_errors_and_file_containment(tmp_path: Path) -> None:
    lf = b'import { a } from "./a";\n'
    crlf = b'\xef\xbb\xbfimport { a } from "./a";\r\n'
    cr = b'import { a } from "./a";\r'
    p_lf = parse_ts_js_source(lf, PurePosixPath("a.ts"))
    p_crlf = parse_ts_js_source(crlf, PurePosixPath("a.ts"))
    p_cr = parse_ts_js_source(cr, PurePosixPath("a.ts"))
    assert p_lf.content_hash == p_crlf.content_hash == p_cr.content_hash

    bad = parse_ts_js_source(b"import { from './a';\n", PurePosixPath("bad.ts"))
    assert bad.has_syntax_errors is True
    assert bad.error_lines

    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.ts"
    outside.write_bytes(lf)
    with pytest.raises(ValueError):
        parse_ts_js_file(outside, repo)

    unsupported = PurePosixPath("file.mjs")
    with pytest.raises(ValueError, match="Unsupported TS/JS extension"):
        parse_ts_js_source(lf, unsupported)
