"""Tests for the pure, case-sensitive TypeScript/JavaScript import resolver."""

from __future__ import annotations

import json
from pathlib import PurePosixPath

from gatekeeper.core.graph import (
    ImportResolver,
    TsJsImportResolver,
    get_resolver,
    registered_resolver_languages,
    resolve_ts_js_imports,
)
from gatekeeper.parsers import load_tsconfigs, parse_ts_js_source


def _json_bytes(obj: object) -> bytes:
    return json.dumps(obj).encode("utf-8")


def test_ts_js_resolver_registered_and_matches_protocol() -> None:
    langs = registered_resolver_languages()
    assert "typescript" in langs
    assert "javascript" in langs
    for lang in ("typescript", "javascript"):
        resolver = get_resolver(lang)
        assert isinstance(resolver, TsJsImportResolver)
        assert isinstance(resolver, ImportResolver)
        assert resolver.language == lang


def test_relative_index_extensionless_and_esm_js_to_ts_resolution() -> None:
    files = (
        parse_ts_js_source(
            b"""\
import a from "./a";
import b from "./dir";
import c from "./mod.js";
import d from "./comp.jsx";
import type { T } from "./types";
import "./self";
export * from "./reexport";
const r = require("./cjs");
const dyn = import("./lazy");
import fs from "node:fs";
import React from "react";
""",
            PurePosixPath("src/self.ts"),
        ),
        parse_ts_js_source(b"export default 1;\n", PurePosixPath("src/a.ts")),
        parse_ts_js_source(b"export default 2;\n", PurePosixPath("src/dir/index.tsx")),
        parse_ts_js_source(b"export default 3;\n", PurePosixPath("src/mod.ts")),
        parse_ts_js_source(b"export default 4;\n", PurePosixPath("src/comp.tsx")),
        parse_ts_js_source(b"export type T = string;\n", PurePosixPath("src/types.ts")),
        parse_ts_js_source(b"export const x = 1;\n", PurePosixPath("src/reexport.ts")),
        parse_ts_js_source(b"module.exports = {};\n", PurePosixPath("src/cjs.js")),
        parse_ts_js_source(b"export const lazy = 1;\n", PurePosixPath("src/lazy.ts")),
    )

    result = resolve_ts_js_imports(
        files,
        package_dependencies={".": frozenset({"react"})},
    )
    assert result.unresolved == ()
    assert result.asset_imports == 0

    targets = {e.target: e for e in result.edges}
    assert set(targets) == {
        "src/a.ts",
        "src/dir/index.tsx",
        "src/mod.ts",
        "src/comp.tsx",
        "src/types.ts",
        "src/reexport.ts",
        "src/cjs.js",
        "src/lazy.ts",
    }
    # Self-edge dropped.
    assert "src/self.ts" not in targets
    # Type-only and dynamic import flags propagated.
    assert targets["src/types.ts"].type_checking_only is True
    assert targets["src/lazy.ts"].function_local is True
    assert targets["src/cjs.js"].function_local is False


def test_case_sensitive_matching_even_on_windows() -> None:
    files = (
        parse_ts_js_source(
            b'import Btn from "./Button";\nimport ok from "./button";\n',
            PurePosixPath("src/App.tsx"),
        ),
        parse_ts_js_source(b"export default function button() {}\n", PurePosixPath("src/button.tsx")),
    )

    result = resolve_ts_js_imports(files)
    assert [(e.source, e.target) for e in result.edges] == [("src/App.tsx", "src/button.tsx")]
    assert len(result.unresolved) == 1
    assert result.unresolved[0].requested == "./Button"
    assert result.unresolved[0].reason == "missing_module"


def test_import_query_suffixes_and_existing_vs_missing_assets() -> None:
    files = (
        parse_ts_js_source(
            b"""\
import logoUrl from "./logo.svg?url";
import rawText from "./notes.txt?raw";
import "./styles.css";
import "./theme.scss?inline";
import data from "./data.json";
import worker from "./worker.ts?worker";
import missingImg from "./missing.png?url";
import missingCss from "./missing.css";
""",
            PurePosixPath("src/App.tsx"),
        ),
        parse_ts_js_source(b"export default 1;\n", PurePosixPath("src/worker.ts")),
    )
    unchecked = (
        "src/logo.svg",
        "src/notes.txt",
        "src/styles.css",
        "src/theme.scss",
        "src/data.json",
    )

    result = resolve_ts_js_imports(files, unchecked_paths=unchecked)
    assert [(e.source, e.target) for e in result.edges] == [("src/App.tsx", "src/worker.ts")]
    assert result.asset_imports == 5
    # Missing assets are STILL reported as unresolved.
    assert [(u.requested, u.reason) for u in result.unresolved] == [
        ("./missing.png?url", "missing_module"),
        ("./missing.css", "missing_module"),
    ]


def test_vite_tsconfig_references_paths_and_config_selection() -> None:
    tsconfigs = load_tsconfigs(
        {
            "tsconfig.json": _json_bytes(
                {
                    "files": [],
                    "references": [
                        {"path": "./tsconfig.app.json"},
                        {"path": "./tsconfig.node.json"},
                    ],
                }
            ),
            "tsconfig.app.json": _json_bytes(
                {
                    "compilerOptions": {
                        "paths": {"@/*": ["./src/*"]},
                    },
                    "include": ["src"],
                }
            ),
            "tsconfig.node.json": _json_bytes(
                {
                    "include": ["vite.config.ts"],
                }
            ),
        }
    )
    files = (
        parse_ts_js_source(b'import { hi } from "@/utils/hi";\n', PurePosixPath("src/App.tsx")),
        parse_ts_js_source(b"export const hi = 1;\n", PurePosixPath("src/utils/hi.ts")),
        # vite.config.ts is included by tsconfig.node.json (which has NO `@/*` alias).
        parse_ts_js_source(b'import { hi } from "@/utils/hi";\n', PurePosixPath("vite.config.ts")),
    )

    result = resolve_ts_js_imports(files, tsconfigs=tsconfigs)
    assert [(e.source, e.target) for e in result.edges] == [("src/App.tsx", "src/utils/hi.ts")]
    assert len(result.unresolved) == 1
    assert result.unresolved[0].source == "vite.config.ts"
    assert result.unresolved[0].requested == "@/utils/hi"
    assert result.unresolved[0].reason == "possible_missing_alias"
    assert result.unresolved[0].target_path == "src/utils/hi.ts"


def test_unmatched_aliases_subpath_imports_and_workspace_packages_reported() -> None:
    files = (
        parse_ts_js_source(
            b"""\
import a from "@/foo";
import b from "~/bar";
import c from "#internal/baz";
import d from "@acme/ui";
import e from "@acme/ui/button";
import pkg from "@tanstack/react-router";
""",
            PurePosixPath("src/index.ts"),
        ),
    )

    result = resolve_ts_js_imports(
        files,
        workspace_packages=("@acme/ui",),
        package_dependencies={".": frozenset({"@tanstack/react-router"})},
    )
    assert result.edges == ()
    assert [(u.requested, u.reason) for u in result.unresolved] == [
        ("@/foo", "missing_module"),
        ("~/bar", "missing_module"),
        ("#internal/baz", "unresolved_subpath_import"),
        ("@acme/ui", "workspace_package_unresolved"),
        ("@acme/ui/button", "workspace_package_unresolved"),
    ]


def test_broken_or_unsupported_tsconfig_is_reported_and_blocks_alias() -> None:
    tsconfigs = load_tsconfigs(
        {
            "tsconfig.json": _json_bytes(
                {
                    "extends": "@tsconfig/vite-react/tsconfig.json",
                    "include": ["src"],
                }
            ),
        }
    )
    files = (
        parse_ts_js_source(
            b'import x from "@/missing";\n',
            PurePosixPath("src/App.tsx"),
        ),
        parse_ts_js_source(
            b"export const y = 1;\n",
            PurePosixPath("src/clean.ts"),
        ),
    )

    result = resolve_ts_js_imports(files, tsconfigs=tsconfigs)
    # Every file affected by the broken tsconfig reports tsconfig_error, even without alias imports.
    cfg_errs = [u for u in result.unresolved if u.reason == "tsconfig_error"]
    assert {u.source for u in cfg_errs} == {"src/App.tsx", "src/clean.ts"}
    assert all(u.detail and "package extends" in u.detail for u in cfg_errs)

    alias_errs = [u for u in result.unresolved if u.reason == "alias_config_error"]
    assert len(alias_errs) == 1
    assert alias_errs[0].source == "src/App.tsx"
    assert alias_errs[0].requested == "@/missing"


def test_excluded_unchecked_and_escaping_targets() -> None:
    files = (
        parse_ts_js_source(
            b"""\
import gen from "./generated/api";
import decl from "./types";
import mjs from "./script.mjs";
import esc from "../../outside";
import esmDecl from "./ambient.js";
""",
            PurePosixPath("src/app.ts"),
        ),
    )
    result = resolve_ts_js_imports(
        files,
        excluded_paths=("src/generated/api.ts",),
        unchecked_paths=("src/types.d.ts", "src/script.mjs", "src/ambient.d.ts"),
    )
    assert result.edges == ()
    assert [(u.requested, u.reason, u.target_path) for u in result.unresolved] == [
        ("./generated/api", "excluded_import", "src/generated/api.ts"),
        ("./types", "unchecked_extension", "src/types.d.ts"),
        ("./script.mjs", "unchecked_extension", "src/script.mjs"),
        ("../../outside", "relative_above_root", None),
        ("./ambient.js", "unchecked_extension", "src/ambient.d.ts"),
    ]


def test_leading_slash_asset_public_fallback_only_for_assets() -> None:
    files = (
        parse_ts_js_source(
            b"""\
import icon from "/assets/icon.svg";
import missing from "/assets/missing.svg";
import codeInPublic from "/helper.ts";
import extlessCodeInPublic from "/helper";
""",
            PurePosixPath("frontend/src/components/Logo.tsx"),
        ),
    )
    unchecked = (
        "frontend/public/assets/icon.svg",
        "frontend/public/helper.ts",
    )

    result = resolve_ts_js_imports(
        files,
        unchecked_paths=unchecked,
        app_roots=("frontend",),
    )
    assert result.edges == ()
    assert result.asset_imports == 1
    assert [(u.requested, u.reason) for u in result.unresolved] == [
        ("/assets/missing.svg", "missing_module"),
        ("/helper.ts", "missing_module"),
        ("/helper", "missing_module"),
    ]


def test_leading_slash_asset_uses_nearest_app_root_and_ignores_repo_root_public_if_closer() -> None:
    files = (
        parse_ts_js_source(
            b'import logo from "/logo.png";\n',
            PurePosixPath("apps/web/src/Header.tsx"),
        ),
        parse_ts_js_source(
            b'import logo from "/logo.png";\n',
            PurePosixPath("apps/docs/src/Header.tsx"),
        ),
    )
    result = resolve_ts_js_imports(
        files,
        unchecked_paths=("apps/web/public/logo.png",),
        app_roots=("apps/web", "apps/docs"),
    )
    assert result.asset_imports == 1
    assert [(u.source, u.requested, u.reason) for u in result.unresolved] == [
        ("apps/docs/src/Header.tsx", "/logo.png", "missing_module"),
    ]
