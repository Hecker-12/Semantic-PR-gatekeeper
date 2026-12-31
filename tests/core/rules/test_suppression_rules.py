"""Tests for reporting `gatekeeper-ignore` comments via the rules engine and CLI."""

from __future__ import annotations

import subprocess
from pathlib import Path, PurePosixPath

from typer.testing import CliRunner

from gatekeeper.cli.main import app
from gatekeeper.core.config import parse_config
from gatekeeper.core.graph import ResolutionResult
from gatekeeper.core.rules import diff_evaluations, evaluate
from gatekeeper.parsers import parse_source, parse_ts_js_source

_PY_CONFIG = parse_config(
    """
version: "1.0"
language: "python"
source_roots: ["src"]
layers:
  api:
    paths: ["src/api/**"]
  db:
    paths: ["src/db/**"]
rules:
  - id: "api-no-db"
    check: "forbidden_import"
    description: "API must not import DB"
    from_layer: "api"
    forbid_import: ["db"]
    severity: "blocking"
"""
)


def _empty_resolution() -> ResolutionResult:
    return ResolutionResult(edges=(), unresolved=(), asset_imports=0)


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", *args],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def _init_git_repo(repo: Path) -> None:
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")


def test_evaluate_reports_valid_and_invalid_without_suppressing() -> None:
    pf_api = parse_source(
        (
            b"# gatekeeper-ignore: api-no-db -- temporary bridge\n"
            b"# gatekeeper-ignore: missing-reason\n"
            b"import db.models\n"
        ),
        PurePosixPath("src/api/handler.py"),
    )
    pf_db = parse_source(b"x = 1\n", PurePosixPath("src/db/models.py"))
    result = evaluate(_PY_CONFIG, (pf_api, pf_db), _empty_resolution())

    assert result.passed is True
    by_rule = [(f.rule_id, f.severity, f.path, f.line, f.related) for f in result.findings]
    assert by_rule == [
        ("gatekeeper-ignore-added", "warning", "src/api/handler.py", 1, ("api-no-db",)),
        ("gatekeeper-ignore-invalid", "warning", "src/api/handler.py", 2, ()),
    ]
    assert "human approval" in result.findings[0].message.lower()
    assert "reporting only" in result.findings[0].message.lower()
    assert "temporary bridge" in result.findings[0].message


def test_evaluate_does_not_suppress_blocking_finding() -> None:
    from gatekeeper.core.graph import resolve_imports

    pf_api = parse_source(
        (
            b"# gatekeeper-ignore: api-no-db -- trying to suppress\n"
            b"import db.models\n"
        ),
        PurePosixPath("src/api/handler.py"),
    )
    pf_db = parse_source(b"x = 1\n", PurePosixPath("src/db/models.py"))
    resolution = resolve_imports((pf_api, pf_db), _PY_CONFIG.source_roots)
    result = evaluate(_PY_CONFIG, (pf_api, pf_db), resolution)

    assert result.passed is False
    rule_ids = [f.rule_id for f in result.findings]
    assert "api-no-db" in rule_ids
    assert "gatekeeper-ignore-added" in rule_ids


def test_diff_evaluations_uses_multiset_excess_and_ignores_moved_lines() -> None:
    base_pf = parse_source(
        (
            b"# gatekeeper-ignore: no-cycles -- existing move\n"
            b"# gatekeeper-ignore: rule-a -- reason v1\n"
            b"# gatekeeper-ignore: dup-rule -- same reason\n"
            b"# gatekeeper-ignore: broken\n"
        ),
        PurePosixPath("src/app.py"),
    )
    head_pf = parse_source(
        (
            b"\n"
            b"\n"
            b"# gatekeeper-ignore: no-cycles -- existing move\n"
            b"# gatekeeper-ignore: rule-a -- reason v2\n"
            b"# gatekeeper-ignore: dup-rule -- same reason\n"
            b"# gatekeeper-ignore: dup-rule -- same reason\n"
            b"# gatekeeper-ignore: brand-new -- fresh override\n"
            b"# gatekeeper-ignore: broken\n"
            b"# gatekeeper-ignore: broken-new\n"
        ),
        PurePosixPath("src/app.py"),
    )
    res = _empty_resolution()
    base_eval = evaluate(_PY_CONFIG, (base_pf,), res)
    head_eval = evaluate(_PY_CONFIG, (head_pf,), res)

    diffed, hidden = diff_evaluations(
        config=_PY_CONFIG,
        base_files=(base_pf,),
        base_resolution=res,
        base_evaluation=base_eval,
        head_files=(head_pf,),
        head_resolution=res,
        head_evaluation=head_eval,
    )

    assert diffed.passed is True
    # Hidden: moved no-cycles, 1 of 2 dup-rule, moved broken.
    assert hidden == 3
    actual = [(f.rule_id, f.line, f.related) for f in diffed.findings]
    assert actual == [
        ("gatekeeper-ignore-added", 4, ("rule-a",)),
        ("gatekeeper-ignore-added", 6, ("dup-rule",)),
        ("gatekeeper-ignore-added", 7, ("brand-new",)),
        ("gatekeeper-ignore-invalid", 9, ()),
    ]


def test_diff_evaluations_hides_deleted_suppression() -> None:
    base_pf = parse_source(
        b"# gatekeeper-ignore: no-cycles -- removed later\n",
        PurePosixPath("src/app.py"),
    )
    head_pf = parse_source(b"x = 1\n", PurePosixPath("src/app.py"))
    res = _empty_resolution()
    diffed, hidden = diff_evaluations(
        config=_PY_CONFIG,
        base_files=(base_pf,),
        base_resolution=res,
        base_evaluation=evaluate(_PY_CONFIG, (base_pf,), res),
        head_files=(head_pf,),
        head_resolution=res,
        head_evaluation=evaluate(_PY_CONFIG, (head_pf,), res),
    )
    assert diffed.findings == ()
    assert hidden == 0


def test_evaluate_reports_ts_js_suppressions() -> None:
    ts_cfg = parse_config(
        """
version: "1.0"
language: "typescript"
source_roots: ["src"]
layers: {}
rules: []
"""
    )
    pf_ts = parse_ts_js_source(
        b"// gatekeeper-ignore: ui-no-db -- temporary\nexport const x = 1;\n",
        PurePosixPath("src/ui/widget.ts"),
    )
    result = evaluate(ts_cfg, (pf_ts,), _empty_resolution())
    assert result.passed is True
    assert [(f.rule_id, f.severity, f.path, f.line) for f in result.findings] == [
        ("gatekeeper-ignore-added", "warning", "src/ui/widget.ts", 1),
    ]


def test_cli_base_diff_reports_new_suppression_in_text_and_markdown(tmp_path: Path) -> None:
    _init_git_repo(tmp_path)
    (tmp_path / "architecture.yaml").write_text(
        (
            'version: "1.0"\n'
            'language: "python"\n'
            'source_roots: ["src"]\n'
            "layers: {}\n"
            "rules: []\n"
        ),
        encoding="utf-8",
    )
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    target = src_dir / "mod.py"
    target.write_text(
        "# gatekeeper-ignore: old-rule -- preexisting\nx = 1\n",
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "base")

    _git(tmp_path, "checkout", "-b", "feature")
    target.write_text(
        (
            "\n"
            "# gatekeeper-ignore: old-rule -- preexisting\n"
            "# gatekeeper-ignore: new-rule -- added in pr\n"
            "x = 1\n"
        ),
        encoding="utf-8",
    )
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-m", "add ignore")

    runner = CliRunner()
    text_res = runner.invoke(app, ["check", "--path", str(tmp_path), "--base", "main"])
    assert text_res.exit_code == 0, text_res.output
    assert "gatekeeper-ignore-added" in text_res.output
    assert "new-rule" in text_res.output
    assert "old-rule" not in text_res.output
    assert "(1 pre-existing findings hidden)" in text_res.output

    md_res = runner.invoke(
        app,
        ["check", "--path", str(tmp_path), "--base", "main", "--format", "markdown"],
    )
    assert md_res.exit_code == 0, md_res.output
    assert "gatekeeper-ignore-added" in md_res.output
    assert "new-rule" in md_res.output
    assert "old-rule" not in md_res.output


def test_cli_local_mode_and_invalid_directive_messages(tmp_path: Path) -> None:
    (tmp_path / "architecture.yaml").write_text(
        (
            'version: "1.0"\n'
            'language: "python"\n'
            'source_roots: ["src"]\n'
            "layers: {}\n"
            "rules: []\n"
        ),
        encoding="utf-8",
    )
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "mod.py").write_text(
        (
            "# gatekeeper-ignore: local-rule -- kept for audit\n"
            "# gatekeeper-ignore\n"
            "x = 1\n"
        ),
        encoding="utf-8",
    )

    runner = CliRunner()
    text_res = runner.invoke(app, ["check", "--path", str(tmp_path)])
    assert text_res.exit_code == 0, text_res.output
    assert "gatekeeper-ignore-added" in text_res.output
    assert "gatekeeper-ignore-invalid" in text_res.output
    assert "requires human review" in text_res.output
    assert text_res.output.count("expected 'gatekeeper-ignore:") == 1

    md_res = runner.invoke(app, ["check", "--path", str(tmp_path), "--format", "markdown"])
    assert md_res.exit_code == 0, md_res.output
    assert "gatekeeper-ignore-added" in md_res.output
    assert "gatekeeper-ignore-invalid" in md_res.output


def test_diff_evaluations_normalizes_invalid_whitespace() -> None:
    base_pf = parse_source(b"# gatekeeper-ignore: bad\n", PurePosixPath("src/app.py"))
    head_pf = parse_source(b"# gatekeeper-ignore:   bad\n", PurePosixPath("src/app.py"))
    res = _empty_resolution()
    diffed, hidden = diff_evaluations(
        config=_PY_CONFIG,
        base_files=(base_pf,),
        base_resolution=res,
        base_evaluation=evaluate(_PY_CONFIG, (base_pf,), res),
        head_files=(head_pf,),
        head_resolution=res,
        head_evaluation=evaluate(_PY_CONFIG, (head_pf,), res),
    )
    assert diffed.findings == ()
    assert hidden == 1
