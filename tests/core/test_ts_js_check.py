"""End-to-end tests for TypeScript/JavaScript checking, `--base`, blast radius, and CLI output."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

import gatekeeper.cli.main as cli_main
from gatekeeper.core.check import CheckError, run_check

runner = CliRunner()


def _write_files(root: Path, files: dict[str, str]) -> None:
    for rel, content in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8", newline="\n")


def _init_git_repo(root: Path) -> None:
    subprocess.run(["git", "init", "-b", "main"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=root, check=True, capture_output=True)


def _commit_all(root: Path, message: str) -> None:
    subprocess.run(["git", "add", "."], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", message], cwd=root, check=True, capture_output=True)


TS_ARCH_YAML = """\
version: "1.0"
language: "typescript"
source_roots: ["src"]
exclude: ["src/generated/**"]

layers:
  ui:
    paths: ["src/ui/**"]
  services:
    paths: ["src/services/**"]
  data:
    paths: ["src/data/**"]

rules:
  - id: "ui-no-data"
    check: "forbidden_import"
    description: "UI must not import data layer directly."
    from_layer: "ui"
    forbid_import: ["data"]
    severity: "blocking"

  - id: "no-cycles"
    check: "circular_dependency"
    description: "No runtime circular imports."
    severity: "blocking"

  - id: "no-dupes"
    check: "duplicate_helper"
    description: "Python-only in v1; should warn and skip for TS."
    similarity_threshold: 0.85
    severity: "warning"
"""


def test_ts_local_check_rules_assets_unchecked_and_cli_output(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": TS_ARCH_YAML,
            "package.json": json.dumps({"name": "demo-app", "private": True}),
            "tsconfig.json": json.dumps(
                {
                    "files": [],
                    "references": [{"path": "./tsconfig.app.json"}],
                }
            ),
            "tsconfig.app.json": json.dumps(
                {
                    "compilerOptions": {"paths": {"@/*": ["./src/*"]}},
                    "include": ["src"],
                }
            ),
            "public/logo.svg": "<svg/>",
            "src/vite-env.d.ts": "/// <reference types='vite/client' />\n",
            "src/legacy.mjs": "export const x = 1;\n",
            "src/generated/api.ts": "export const api = 1;\n",
            "src/data/db.ts": "export const query = () => 1;\n",
            "src/services/a.ts": 'import type { B } from "./b";\nexport type A = string;\nexport const a: B = "ok";\n',
            "src/services/b.ts": 'import type { A } from "./a";\nexport type B = A;\n',
            "src/ui/App.tsx": (
                'import { query } from "@/data/db";\n'
                'import logo from "/logo.svg";\n'
                'import missing from "/missing.svg";\n'
                'import style from "./style.css?raw";\n'
                'import bad from "~/nope";\n'
                'import sub from "#internal/x";\n'
                "export const App = () => <div>{query()}{logo}{missing}{style}{bad}{sub}</div>;\n"
            ),
            "src/ui/style.css": ".x {}\n",
        },
    )

    result = run_check(tmp_path)
    assert result.language == "typescript"
    assert result.files_checked == 4
    assert result.files_excluded == 1
    assert result.asset_imports == 2  # /logo.svg via public/ + ./style.css?raw
    assert result.evaluation.passed is False

    # Type-only cycle between a.ts and b.ts must NOT fail.
    rule_ids = [f.rule_id for f in result.evaluation.findings]
    assert "ui-no-data" in rule_ids
    assert "no-cycles" not in rule_ids
    assert "no-dupes" not in rule_ids
    assert any("duplicate_helper" in w for w in result.warnings)

    # Verify unchecked files list exact .d.ts, .mjs, excluded paths.
    unchecked_map = {item.path: item.reason for item in result.unchecked_files}
    assert unchecked_map["src/vite-env.d.ts"] == "declaration file (.d.ts)"
    assert "unsupported extension" in unchecked_map["src/legacy.mjs"]
    assert unchecked_map["src/generated/api.ts"] == "excluded by architecture.yaml"

    # Unresolved local/alias/subpath/missing asset all reported.
    unresolved_msgs = [f.message for f in result.evaluation.findings if f.rule_id == "unresolved-import"]
    assert any("/missing.svg" in m for m in unresolved_msgs)
    assert any("~/nope" in m for m in unresolved_msgs)
    assert any("#internal/x" in m for m in unresolved_msgs)

    # Verify CLI text and Markdown outputs both report unchecked files and asset imports.
    text_res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert text_res.exit_code == 1
    assert "Asset imports: 2" in text_res.output
    assert "Files not checked:" in text_res.output
    assert "src/vite-env.d.ts" in text_res.output
    assert "src/legacy.mjs" in text_res.output
    assert "src/generated/api.ts" in text_res.output

    md_res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path), "--format", "markdown"])
    assert md_res.exit_code == 1
    assert "- Asset imports: 2" in md_res.output
    assert "### Files Not Checked" in md_res.output
    assert "src/vite-env.d.ts" in md_res.output


def test_ts_base_diff_forbidden_alias_cycle_type_cycle_and_blast_radius(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    _write_files(
        tmp_path,
        {
            "architecture.yaml": TS_ARCH_YAML,
            "tsconfig.json": json.dumps(
                {
                    "compilerOptions": {"paths": {"@/*": ["./src/*"]}},
                    "include": ["src"],
                }
            ),
            "src/data/db.ts": "export const db = 1;\n",
            "src/services/svc.ts": 'import { db } from "@/data/db";\nexport const svc = db;\n',
            "src/services/t1.ts": "export type T1 = string;\n",
            "src/services/t2.ts": "export type T2 = number;\n",
            "src/ui/Page.tsx": 'import { svc } from "@/services/svc";\nexport const Page = () => svc;\n',
        },
    )
    _commit_all(tmp_path, "base")

    # Branch off and plant:
    # 1. forbidden import via @/ alias (ui -> data)
    # 2. runtime two-file cycle (c1 <-> c2)
    # 3. type-only cycle (t1 <-> t2) -> must NOT fail
    subprocess.run(["git", "checkout", "-b", "pr"], cwd=tmp_path, check=True, capture_output=True)
    _write_files(
        tmp_path,
        {
            "src/ui/Page.tsx": (
                'import { svc } from "@/services/svc";\n'
                'import { db } from "@/data/db";\n'
                "export const Page = () => svc + db;\n"
            ),
            "src/services/c1.ts": 'import { c2 } from "./c2";\nexport const c1 = () => c2;\n',
            "src/services/c2.ts": 'import { c1 } from "./c1";\nexport const c2 = () => c1;\n',
            "src/services/t1.ts": 'import type { T2 } from "./t2";\nexport type T1 = T2;\n',
            "src/services/t2.ts": 'import type { T1 } from "./t1";\nexport type T2 = T1;\n',
            "src/data/db.ts": "export const db = 2;\n",
        },
    )
    _commit_all(tmp_path, "plant violations")

    result = run_check(tmp_path, base="main")
    assert result.evaluation.passed is False
    blocking = [f for f in result.evaluation.findings if f.severity == "blocking"]
    blocking_rules = sorted(f.rule_id for f in blocking)
    assert blocking_rules == ["no-cycles", "ui-no-data"]

    # Type-only cycle must not appear.
    cycle_findings = [f for f in blocking if f.rule_id == "no-cycles"]
    assert len(cycle_findings) == 1
    assert "c1.ts" in cycle_findings[0].message and "c2.ts" in cycle_findings[0].message
    assert "t1.ts" not in cycle_findings[0].message

    # Blast radius computed for changed TS/TSX files.
    assert result.blast_radius is not None
    br = {item.path: item for item in result.blast_radius}
    assert br["src/data/db.ts"].direct_dependents == 2  # svc.ts and Page.tsx
    assert br["src/data/db.ts"].transitive_dependents == 2


def test_ts_broken_tsconfig_blocks_check(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": TS_ARCH_YAML,
            "tsconfig.json": '{ "compilerOptions": { "paths": "broken" }, "include": ["src"] }',
            "src/data/db.ts": "export const db = 1;\n",
            "src/ui/Page.tsx": 'import { db } from "@/data/db";\nexport const Page = () => db;\n',
        },
    )

    result = run_check(tmp_path)
    assert result.evaluation.passed is False
    blocking_rules = {f.rule_id for f in result.evaluation.findings if f.severity == "blocking"}
    assert "tsconfig-error" in blocking_rules
    assert "alias-config-error" in blocking_rules


def test_ts_workspace_package_name_reported_unresolved(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": (
                'version: "1.0"\n'
                'language: "typescript"\n'
                'source_roots: ["apps/web/src"]\n'
                "layers:\n"
                '  ui:\n    paths: ["apps/web/src/**"]\n'
                "rules: []\n"
            ),
            "package.json": json.dumps({"name": "monorepo", "private": True, "workspaces": ["packages/*", "apps/*"]}),
            "packages/ui/package.json": json.dumps({"name": "@acme/ui"}),
            "apps/web/package.json": json.dumps({"name": "@acme/web"}),
            "apps/web/src/App.tsx": 'import { Button } from "@acme/ui";\nexport const App = () => Button;\n',
        },
    )

    result = run_check(tmp_path)
    assert result.evaluation.passed is True
    assert any(
        f.rule_id == "unresolved-import" and "@acme/ui" in f.message
        for f in result.evaluation.findings
    )


def test_ts_forbidden_via_export_require_and_dynamic_import(tmp_path: Path) -> None:
    _write_files(
        tmp_path,
        {
            "architecture.yaml": (
                'version: "1.0"\n'
                'language: "javascript"\n'
                'source_roots: ["src"]\n'
                "layers:\n"
                '  ui:\n    paths: ["src/ui/**"]\n'
                '  data:\n    paths: ["src/data/**"]\n'
                "rules:\n"
                '  - id: "ui-no-data"\n'
                '    check: "forbidden_import"\n'
                '    description: "No UI to data"\n'
                '    from_layer: "ui"\n'
                '    forbid_import: ["data"]\n'
                '    severity: "blocking"\n'
                '  - id: "no-cycles"\n'
                '    check: "circular_dependency"\n'
                '    description: "No cycles"\n'
                '    severity: "blocking"\n'
            ),
            "src/data/db.js": "module.exports = { q: 1 };\n",
            "src/ui/via_export.js": 'export { q } from "../data/db";\n',
            "src/ui/via_require.js": 'const db = require("../data/db");\n',
            "src/ui/via_dynamic.js": 'export const load = () => import("../data/db");\n',
            # Dynamic import() cycle does NOT trigger circular_dependency.
            "src/ui/d1.js": 'export const load = () => import("./d2");\n',
            "src/ui/d2.js": 'export const load = () => import("./d1");\n',
        },
    )

    result = run_check(tmp_path)
    assert result.evaluation.passed is False
    forbidden_paths = sorted(
        f.path for f in result.evaluation.findings if f.rule_id == "ui-no-data"
    )
    assert forbidden_paths == [
        "src/ui/via_dynamic.js",
        "src/ui/via_export.js",
        "src/ui/via_require.js",
    ]
    assert not any(f.rule_id == "no-cycles" for f in result.evaluation.findings)


def test_ts_base_diff_rejects_llm_in_v1(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    _init_git_repo(repo)
    _write_files(
        repo,
        {
            "architecture.yaml": TS_ARCH_YAML,
            "src/data/db.ts": "export const db = 1;\n",
            "src/ui/App.tsx": "export const App = () => null;\n",
        },
    )
    _commit_all(repo, "base")

    intent_file = tmp_path / "intent.txt"
    intent_file.write_text("Refactor index export.\n", encoding="utf-8")

    with pytest.raises(CheckError, match="--llm is not supported"):
        run_check(repo, base="main", llm=True, intent_file=intent_file)


