"""Tests for pure JSONC `tsconfig.json` parsing, extends, and references."""

from __future__ import annotations

import json

import pytest

from gatekeeper.parsers.models import ImportedName, ImportStatement, ParsedFile
from gatekeeper.parsers.tsconfig import load_tsconfigs, strip_jsonc


def _json_bytes(obj: object) -> bytes:
    return json.dumps(obj).encode("utf-8")


def test_import_statement_side_effect_require_dynamic_and_export_models() -> None:
    side_effect = ImportStatement(
        kind="import",
        module="./polyfill",
        names=(),
        is_wildcard=False,
        is_side_effect=True,
        start_line=1,
        end_line=1,
        type_checking_only=False,
        function_local=False,
    )
    assert side_effect.is_side_effect is True

    reexport_star = ImportStatement(
        kind="export",
        module="./utils",
        names=(),
        is_wildcard=True,
        start_line=2,
        end_line=2,
        type_checking_only=False,
        function_local=False,
    )
    assert reexport_star.kind == "export"

    req = ImportStatement(
        kind="require",
        module="./db",
        names=(),
        is_wildcard=False,
        start_line=3,
        end_line=3,
        type_checking_only=False,
        function_local=False,
    )
    assert req.kind == "require"

    dyn = ImportStatement(
        kind="dynamic_import",
        module="./lazy",
        names=(),
        is_wildcard=False,
        start_line=4,
        end_line=4,
        type_checking_only=False,
        function_local=True,
    )
    assert dyn.kind == "dynamic_import"

    # Existing Python invariants still reject invalid combinations.
    with pytest.raises(ValueError, match="is_wildcard"):
        ImportStatement(
            kind="import",
            module="./x",
            names=(),
            is_wildcard=True,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        )
    with pytest.raises(ValueError, match="is_side_effect"):
        ImportStatement(
            kind="export",
            module="./x",
            names=(),
            is_wildcard=False,
            is_side_effect=True,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        )
    with pytest.raises(ValueError, match="names must be empty"):
        ImportStatement(
            kind="import",
            module="./x",
            names=(ImportedName(name="a"),),
            is_wildcard=False,
            is_side_effect=True,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        )

    # ParsedFile keeps language="python" as the backward-compatible default.
    pf = ParsedFile(
        path="a.py",
        module="a",
        is_package=False,
        content_hash="abc",
        imports=(),
        dynamic_imports=(),
        definitions=(),
        has_syntax_errors=False,
        error_lines=(),
    )
    assert pf.language == "python"


def test_strip_jsonc_preserves_strings_and_strips_comments_and_trailing_commas() -> None:
    raw = """\ufeff{
  // line comment with "quotes" and ,}
  "compilerOptions": {
    "paths": {
      "@/*": ["./src/*"], // inline comment
    },
    /* block
       comment */
    "url": "https://example.com/*not-a-comment*/,]",
    "escaped": "a\\"b//c",
  },
}
"""
    parsed = json.loads(strip_jsonc(raw))
    assert parsed["compilerOptions"]["paths"] == {"@/*": ["./src/*"]}
    assert parsed["compilerOptions"]["url"] == "https://example.com/*not-a-comment*/,]"
    assert parsed["compilerOptions"]["escaped"] == 'a"b//c'


def test_strip_jsonc_rejects_unterminated_block_comment() -> None:
    with pytest.raises(ValueError, match="Unterminated block comment"):
        strip_jsonc('{"a": 1 /* never closed')


def test_vite_style_tsconfig_references_selects_config_including_file() -> None:
    """Vite layout: root tsconfig.json has only files: [] and references; aliases live in tsconfig.app.json."""
    configs = load_tsconfigs(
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
                        "baseUrl": ".",
                        "paths": {
                            "@/*": ["./src/*"],
                            "@components/*": ["./src/components/*"],
                        },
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

    assert not configs.has_errors

    root_cfg = configs.configs["tsconfig.json"]
    assert root_cfg.files == ()
    assert root_cfg.references == ("tsconfig.app.json", "tsconfig.node.json")
    assert root_cfg.includes_file("src/App.tsx") is False

    app_cfg = configs.config_for_file("src/App.tsx")
    assert app_cfg is not None
    assert app_cfg.path == "tsconfig.app.json"
    match = app_cfg.match_path_alias("@/components/Button")
    assert match is not None
    alias, wildcard = match
    assert alias.pattern == "@/*"
    assert alias.targets == ("./src/*",)
    assert alias.base_dir == "."
    assert wildcard == "components/Button"

    # Longest wildcard prefix wins over "@/*".
    specific = app_cfg.match_path_alias("@components/Button")
    assert specific is not None
    assert specific[0].pattern == "@components/*"
    assert specific[1] == "Button"

    # vite.config.ts belongs to tsconfig.node.json, which has NO path aliases.
    node_cfg = configs.config_for_file("vite.config.ts")
    assert node_cfg is not None
    assert node_cfg.path == "tsconfig.node.json"
    assert node_cfg.match_path_alias("@/components/Button") is None

    # Unmatched file outside both include lists returns None.
    assert configs.config_for_file("scripts/build.ts") is None


def test_tsconfig_nested_vite_subdir_and_no_baseurl() -> None:
    configs = load_tsconfigs(
        {
            "frontend/tsconfig.json": _json_bytes(
                {
                    "files": [],
                    "references": [{"path": "./tsconfig.app.json"}],
                }
            ),
            "frontend/tsconfig.app.json": _json_bytes(
                {
                    "compilerOptions": {
                        "paths": {"@/*": ["./src/*"]},
                    },
                    "include": ["src"],
                }
            ),
        }
    )

    assert not configs.has_errors
    cfg = configs.config_for_file("frontend/src/main.tsx")
    assert cfg is not None
    assert cfg.path == "frontend/tsconfig.app.json"
    assert cfg.paths[0].base_dir == "frontend"
    assert configs.config_for_file("backend/src/main.ts") is None


def test_tsconfig_extends_single_and_array_and_path_override() -> None:
    configs = load_tsconfigs(
        {
            "tsconfig.base.json": _json_bytes(
                {
                    "compilerOptions": {
                        "baseUrl": ".",
                        "paths": {"@base/*": ["./shared/*"]},
                    },
                }
            ),
            "packages/web/tsconfig.extra.json": _json_bytes(
                {
                    "compilerOptions": {
                        "paths": {"@web/*": ["./src/*"]},
                    },
                }
            ),
            "packages/web/tsconfig.app.json": _json_bytes(
                {
                    "extends": ["../../tsconfig.base.json", "./tsconfig.extra.json"],
                    "include": ["src"],
                }
            ),
        }
    )

    assert not configs.has_errors
    cfg = configs.config_for_file("packages/web/src/index.ts")
    assert cfg is not None
    assert cfg.path == "packages/web/tsconfig.app.json"
    # In TS, child/later `paths` replaces earlier `paths` completely.
    assert [a.pattern for a in cfg.paths] == ["@web/*"]
    # Inherited `baseUrl: "."` from repo-root tsconfig.base.json resolves to ".".
    assert cfg.base_url == "."
    assert cfg.paths[0].base_dir == "."


def test_tsconfig_missing_reference_and_package_extends_mark_ununderstood() -> None:
    configs = load_tsconfigs(
        {
            "tsconfig.json": _json_bytes(
                {
                    "files": [],
                    "references": [{"path": "./tsconfig.missing.json"}],
                }
            ),
            "tsconfig.app.json": _json_bytes(
                {
                    "extends": "@tsconfig/vite-react/tsconfig.json",
                    "compilerOptions": {"paths": {"@/*": ["./src/*"]}},
                    "include": ["src"],
                }
            ),
        }
    )

    assert configs.has_errors is True
    assert configs.configs["tsconfig.json"].understood is False
    assert configs.configs["tsconfig.app.json"].understood is False

    file_errors = configs.config_errors_for_file("src/App.tsx")
    assert any("package extends" in e for e in file_errors)
    assert any("tsconfig.missing.json" in e for e in file_errors)


def test_tsconfig_detects_extends_and_references_cycles() -> None:
    configs = load_tsconfigs(
        {
            "a.json": _json_bytes({"extends": "./b.json"}),
            "b.json": _json_bytes({"extends": "./a.json"}),
            "ref_a.json": _json_bytes({"files": [], "references": [{"path": "./ref_b.json"}]}),
            "ref_b.json": _json_bytes({"files": [], "references": [{"path": "./ref_a.json"}]}),
        }
    )

    assert configs.has_errors is True
    assert any("circular tsconfig extends" in e for e in configs.configs["a.json"].errors)
    assert any("Circular tsconfig references" in e for e in configs.configs["ref_a.json"].errors)


def test_tsconfig_invalid_jsonc_and_exclude_precedence() -> None:
    configs = load_tsconfigs(
        {
            "tsconfig.json": b"{ invalid jsonc",
            "tsconfig.valid.json": _json_bytes(
                {
                    "files": ["src/keep.ts"],
                    "include": ["src"],
                    "exclude": ["src/keep.ts", "src/gen"],
                }
            ),
        }
    )

    assert configs.has_errors is True
    assert configs.configs["tsconfig.json"].understood is False

    valid = configs.configs["tsconfig.valid.json"]
    # Explicit `files` takes precedence over `exclude` in TypeScript.
    assert valid.includes_file("src/keep.ts") is True
    assert valid.includes_file("src/gen/out.ts") is False
    assert valid.includes_file("src/app.ts") is True
