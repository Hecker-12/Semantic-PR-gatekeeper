"""Tests for jsconfig.json, package.json bare-import rules, and trailing-path blocking."""

from __future__ import annotations

import json
from pathlib import Path

from gatekeeper.core.check import run_check


def _write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")


def _base_arch_yaml(language: str = "typescript", roots: str = '["src"]') -> str:
    return (
        'version: "1.0"\n'
        f'language: "{language}"\n'
        f"source_roots: {roots}\n"
        "layers:\n"
        "  app:\n"
        '    paths: ["**/*.ts", "**/*.tsx", "**/*.js", "**/*.jsx"]\n'
        "rules:\n"
        '  - id: "no-cycles"\n'
        '    check: "circular_dependency"\n'
        '    description: "No runtime cycles"\n'
        '    severity: "blocking"\n'
    )


def test_jsconfig_alias_resolves_and_enforces_forbidden_import(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": (
                'version: "1.0"\n'
                'language: "javascript"\n'
                'source_roots: ["src"]\n'
                "layers:\n"
                '  ui:\n    paths: ["src/ui/**"]\n'
                '  db:\n    paths: ["src/db/**"]\n'
                "rules:\n"
                '  - id: "ui-no-db"\n'
                '    check: "forbidden_import"\n'
                '    description: "UI cannot import db"\n'
                '    from_layer: "ui"\n'
                '    forbid_import: ["db"]\n'
                '    severity: "blocking"\n'
            ),
            "jsconfig.json": (
                "{\n"
                "  // JSONC comment supported in jsconfig too\n"
                '  "compilerOptions": {\n'
                '    "paths": { "@/*": ["./src/*"] }\n'
                "  },\n"
                '  "include": ["src"]\n'
                "}\n"
            ),
            "src/db/client.js": "export const q = () => 1;\n",
            "src/ui/Page.jsx": 'import { q } from "@/db/client";\nexport const Page = () => q();\n',
        },
    )

    result = run_check(tmp_path)
    assert result.evaluation.passed is False
    assert [f.rule_id for f in result.evaluation.findings] == ["ui-no-db"]
    assert "src/db/client.js" in result.evaluation.findings[0].message


def test_node_builtins_and_all_package_json_dep_sections_are_external(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": _base_arch_yaml(roots='["apps/web/src"]'),
            "package.json": json.dumps(
                {
                    "name": "root",
                    "private": True,
                    "devDependencies": {"vitest": "^2.0.0"},
                    "optionalDependencies": {"fsevents": "^2.3.0"},
                }
            ),
            "apps/web/package.json": json.dumps(
                {
                    "name": "web",
                    "dependencies": {"react": "^19.0.0"},
                    "peerDependencies": {"zod": "^3.23.0"},
                }
            ),
            "apps/other/package.json": json.dumps(
                {
                    "name": "other",
                    "dependencies": {"sibling-only": "^1.0.0"},
                }
            ),
            "apps/web/src/index.ts": (
                'import fs from "node:fs";\n'
                'import path from "path";\n'
                'import fsp from "fs/promises";\n'
                'import React from "react";\n'
                'import { z } from "zod";\n'
                'import { test } from "vitest";\n'
                'import fe from "fsevents";\n'
                'import sib from "sibling-only";\n'
                'import miss from "not-installed-pkg";\n'
                "export default [fs, path, fsp, React, z, test, fe, sib, miss];\n"
            ),
        },
    )

    result = run_check(tmp_path)
    assert result.evaluation.passed is True
    unresolved = [f for f in result.evaluation.findings if f.rule_id == "unresolved-import"]
    assert len(unresolved) == 2
    assert all(f.severity == "warning" for f in unresolved)
    msgs = " ".join(f.message for f in unresolved)
    assert "sibling-only" in msgs
    assert "not-installed-pkg" in msgs
    for ok_dep in ("node:fs", "path", "fs/promises", "react", "zod", "vitest", "fsevents"):
        assert ok_dep not in msgs


def test_declared_dependency_never_flagged_even_when_folder_has_same_name(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": _base_arch_yaml(),
            "package.json": json.dumps({"name": "app", "dependencies": {"utils": "^1.0.0"}}),
            "tsconfig.json": json.dumps({"compilerOptions": {"baseUrl": "."}, "include": ["src"]}),
            "src/utils/index.ts": "export const localUtil = 1;\n",
            "src/app.ts": 'import { helper } from "utils";\nexport default helper;\n',
        },
    )

    result = run_check(tmp_path)
    assert result.evaluation.passed is True
    assert result.evaluation.findings == ()


def test_vite_only_alias_is_blocking_when_matching_repo_code(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": _base_arch_yaml(),
            "package.json": json.dumps({"name": "app", "dependencies": {"react": "^19.0.0"}}),
            "vite.config.ts": (
                'export default { resolve: { alias: { "@db": "/src/db" } } };\n'
            ),
            "src/db/c.ts": "export const c = 1;\n",
            "src/app.ts": (
                'import { c } from "@db/c";\n'
                'import { c as c2 } from "db/c";\n'
                "export default [c, c2];\n"
            ),
        },
    )

    result = run_check(tmp_path)
    assert result.evaluation.passed is False
    blocking = [f for f in result.evaluation.findings if f.severity == "blocking"]
    assert len(blocking) == 2
    assert all(f.rule_id == "possible-missing-alias" for f in blocking)
    msgs = " ".join(f.message for f in blocking)
    assert "@db/c" in msgs
    assert "db/c" in msgs


def test_file_outside_tsconfig_include_is_blocking_for_alias_matching_repo_code(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": _base_arch_yaml(roots='["src", "scripts"]'),
            "package.json": json.dumps({"name": "app"}),
            "tsconfig.json": json.dumps(
                {
                    "compilerOptions": {"paths": {"@/*": ["./src/*"]}},
                    "include": ["src"],
                }
            ),
            "src/db/c.ts": "export const c = 1;\n",
            "src/ok.ts": 'import { c } from "@/db/c";\nexport default c;\n',
            "scripts/tool.ts": 'import { c } from "@/db/c";\nexport default c;\n',
        },
    )

    result = run_check(tmp_path)
    assert result.evaluation.passed is False
    blocking = [f for f in result.evaluation.findings if f.severity == "blocking"]
    assert len(blocking) == 1
    assert blocking[0].path == "scripts/tool.ts"
    assert blocking[0].rule_id == "possible-missing-alias"
    assert "@/db/c" in blocking[0].message
