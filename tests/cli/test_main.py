"""CLI tests for `gatekeeper check` (Phase 1E)."""

from __future__ import annotations

import io
import re
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

import gatekeeper.cli.main as cli_main
from gatekeeper.core.check import CheckResult
from gatekeeper.core.graph import FileBlastRadius
from gatekeeper.core.intent_verifier import (
    IntentVerificationReport,
    IntentVerificationResult,
    TestCheatingFlag,
    UndisclosedBehaviorChange,
)
from gatekeeper.core.rules import EvaluationResult, Finding

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = REPO_ROOT / "fixtures" / "sample_repo"

runner = CliRunner()

CLEAN_YAML = """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  api:
    paths: ["routes/**"]
  services:
    paths: ["services/**"]
rules:
  - id: "no-api-to-services"
    check: "forbidden_import"
    description: "No API -> services"
    from_layer: "api"
    forbid_import: ["services"]
    severity: "blocking"
"""


def test_cli_keeps_callback_and_named_check_subcommand() -> None:
    bare = runner.invoke(cli_main.app, [])
    assert bare.exit_code == 0
    assert "Gatekeeper ready" in bare.output

    help_res = runner.invoke(cli_main.app, ["check", "--help"])
    assert help_res.exit_code == 0
    help_text = re.sub(r"\x1b\[[0-9;]*m", "", help_res.output)
    assert "--path" in help_text
    assert "--config" in help_text


def test_cli_sample_repo_exits_1_and_renders_findings() -> None:
    res = runner.invoke(cli_main.app, ["check", "--path", str(FIXTURE_ROOT)])

    assert res.exit_code == 1
    assert "no-api-to-db" in res.output
    assert "routes/bad_checkout.py:3" in res.output
    assert "no-circular-imports" in res.output
    assert "services/a.py:3" in res.output
    assert "FAILED: 7 files checked, 2 blocking, 0 warning." in res.output


def test_cli_clean_and_warnings_only_exit_0(tmp_path: Path) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text(
        "import importlib\nimportlib.import_module('dyn')\n",
        encoding="utf-8",
    )
    (tmp_path / "architecture.yaml").write_text(CLEAN_YAML, encoding="utf-8")

    res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert res.exit_code == 0
    assert "dynamic-import" in res.output
    assert "PASSED: 2 files checked, 0 blocking, 1 warning." in res.output


def test_cli_missing_config_and_unexpected_errors_exit_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    missing_res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert missing_res.exit_code == 2
    assert "Error:" in missing_res.output

    def boom_check(root: Path, config_path: Path | None = None) -> CheckResult:
        raise RuntimeError("unexpected failure")

    monkeypatch.setattr(cli_main, "run_check", boom_check)
    err_res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert err_res.exit_code == 2


def test_cli_rendering_exception_exits_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "architecture.yaml").write_text(CLEAN_YAML, encoding="utf-8")

    def boom_render(result: CheckResult, output_format: object, *, encoding: str | None = None) -> str:
        raise OSError("broken pipe")

    monkeypatch.setattr(cli_main, "render_report", boom_render)
    res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert res.exit_code == 2
    assert "broken pipe" in res.output


def test_cli_escapes_rich_markup_in_bracketed_path(tmp_path: Path) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "[x].py").write_text(
        "from services import svc\n",
        encoding="utf-8",
    )
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "architecture.yaml").write_text(CLEAN_YAML, encoding="utf-8")

    res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert res.exit_code == 1
    assert "routes/[x].py:1" in res.output


def test_cli_non_ascii_paths_do_not_crash_on_cp1252_console(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "\u65e5\u672c\u8a9e.py").write_text(
        "from services import svc\n",
        encoding="utf-8",
    )
    (tmp_path / "routes" / "caf\u00e9.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "architecture.yaml").write_text(CLEAN_YAML, encoding="utf-8")

    out_buf = io.BytesIO()
    err_buf = io.BytesIO()
    cp1252_out = io.TextIOWrapper(out_buf, encoding="cp1252", errors="strict")
    cp1252_err = io.TextIOWrapper(err_buf, encoding="cp1252", errors="strict")

    monkeypatch.setattr("sys.stdout", cp1252_out)
    monkeypatch.setattr("sys.stderr", cp1252_err)

    with pytest.raises(typer.Exit) as exc_info:
        cli_main.check(path=tmp_path, config=None)

    cp1252_out.flush()
    cp1252_err.flush()
    rendered = out_buf.getvalue().decode("cp1252")

    assert exc_info.value.exit_code == 1
    assert "\\u65e5\\u672c\\u8a9e.py:1" in rendered
    assert "FAILED: 3 files checked, 1 blocking, 0 warning." in rendered


def test_cli_renders_skipped_virtualenv_warning(tmp_path: Path) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "architecture.yaml").write_text(CLEAN_YAML, encoding="utf-8")

    venv = tmp_path / "venv"
    venv.mkdir()
    (venv / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    (venv / "skip.py").write_text("x = 1\n", encoding="utf-8")

    res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert res.exit_code == 0
    assert "Warning: Skipped virtualenv directory: venv" in res.output


def test_cli_two_line_format_and_long_path_at_width_80(tmp_path: Path) -> None:
    long_rel = (
        "routes/very_long_segment_alpha/very_long_segment_beta/"
        "very_long_segment_gamma/very_long_endpoint_handler.py"
    )
    target_file = tmp_path / Path(long_rel)
    target_file.parent.mkdir(parents=True)
    target_file.write_text("from services import svc\n", encoding="utf-8")
    (tmp_path / "services").mkdir()
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "architecture.yaml").write_text(CLEAN_YAML, encoding="utf-8")

    res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path)],
        env={"COLUMNS": "80"},
    )

    assert res.exit_code == 1
    lines = res.output.splitlines()
    expected_header = f"BLOCKING  no-api-to-services  {long_rel}:1"
    assert expected_header in lines
    header_idx = lines.index(expected_header)
    assert lines[header_idx + 1].startswith("    Forbidden direct import")
    assert "FAILED: 2 files checked, 1 blocking, 0 warning." in lines


def test_cli_format_markdown_escapes_and_limits_blast_radius(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    blast_items = tuple(
        FileBlastRadius(
            path=f"src/mod_{i:02d}_[x].py",
            change="modified",
            direct_dependents=i,
            transitive_dependents=20 - i,
        )
        for i in range(12)
    )
    fake_result = CheckResult(
        files_checked=15,
        evaluation=EvaluationResult(
            findings=(
                Finding(
                    rule_id="no-api-to-db",
                    severity="blocking",
                    message="Bad import `routes/[x]*|test.py` -> repositories/db.py",
                    path="routes/[x]_a*b|c.py",
                    line=4,
                    related=("repositories/db.py",),
                ),
            ),
            passed=False,
        ),
        warnings=("Skipped *dir* [weird]",),
        preexisting_hidden=3,
        blast_radius=blast_items,
    )

    monkeypatch.setattr(cli_main, "run_check", lambda *args, **kwargs: fake_result)

    md_res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--format", "markdown"],
    )
    assert md_res.exit_code == 1
    assert "## Gatekeeper Check: FAILED" in md_res.output
    assert "- Pre-existing findings hidden: 3" in md_res.output
    assert r"- Skipped \*dir\* \[weird\]" in md_res.output
    assert r"routes/\[x\]\_a\*b\|c.py:4" in md_res.output
    assert r"Bad import \`routes/\[x\]\*\|test.py\`" in md_res.output
    assert r"src/mod\_00\_\[x\].py" in md_res.output
    assert r"src/mod\_09\_\[x\].py" in md_res.output
    assert "mod\\_10" not in md_res.output
    assert "Showing top 10 of 12 changed Python files." in md_res.output

    bad_fmt = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--format", "invalid"],
    )
    assert bad_fmt.exit_code == 2


def test_cli_disables_emoji_shortcodes_in_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_result = CheckResult(
        files_checked=1,
        evaluation=EvaluationResult(
            findings=(
                Finding(
                    rule_id="no-api-to-db",
                    severity="blocking",
                    message="Bad import in a:smile:b.py",
                    path="a:smile:b.py",
                    line=1,
                    related=(),
                ),
            ),
            passed=False,
        ),
        warnings=(),
        preexisting_hidden=None,
        blast_radius=None,
    )

    monkeypatch.setattr(cli_main, "run_check", lambda *args, **kwargs: fake_result)

    text_res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path)],
    )
    assert text_res.exit_code == 1
    assert "a:smile:b.py:1" in text_res.output
    assert "Bad import in a:smile:b.py" in text_res.output

    md_res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--format", "markdown"],
    )
    assert md_res.exit_code == 1
    assert "a:smile:b.py:1" in md_res.output
    assert "Bad import in a:smile:b.py" in md_res.output


def test_cli_reports_excluded_count_and_exit_codes(tmp_path: Path) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "fixtures").mkdir()
    (tmp_path / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "fixtures" / "bad.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "architecture.yaml").write_text(
        CLEAN_YAML + 'exclude: ["fixtures/**"]\n',
        encoding="utf-8",
    )

    text_res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert text_res.exit_code == 0
    assert "PASSED: 2 files checked, 0 blocking, 0 warning." in text_res.output
    assert "Files excluded: 1" in text_res.output

    md_res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--format", "markdown"],
    )
    assert md_res.exit_code == 0
    assert "- Files checked: 2" in md_res.output
    assert "- Files excluded: 1" in md_res.output

    # Importing an excluded file exits 1 with excluded-import finding.
    (tmp_path / "routes" / "ok.py").write_text("import fixtures.bad\n", encoding="utf-8")
    block_res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert block_res.exit_code == 1
    assert "BLOCKING  excluded-import  routes/ok.py:1" in block_res.output
    assert "Files excluded: 1" in block_res.output

    # File matching both a layer and an exclude glob exits 2.
    (tmp_path / "architecture.yaml").write_text(
        CLEAN_YAML + 'exclude: ["routes/ok.py"]\n',
        encoding="utf-8",
    )
    overlap_res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert overlap_res.exit_code == 2
    assert "Error:" in overlap_res.output


def test_cli_llm_help_and_flag_validation(tmp_path: Path) -> None:
    help_res = runner.invoke(cli_main.app, ["check", "--help"])
    assert help_res.exit_code == 0
    help_text = re.sub(r"\x1b\[[0-9;]*m", "", help_res.output)
    assert "--llm" in help_text
    assert "--intent-file" in help_text
    assert "--llm-model" in help_text
    assert "--llm-timeout" in help_text
    assert "pattern-based" in help_text.lower()
    assert "miss secrets" in help_text.lower()

    intent = tmp_path / "intent.txt"
    intent.write_text("Fix bug.\n", encoding="utf-8")

    # --llm without --base
    r1 = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--llm", "--intent-file", str(intent)],
    )
    assert r1.exit_code == 2
    assert "--base" in r1.output

    # --llm without --intent-file
    r2 = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--base", "main", "--llm"],
    )
    assert r2.exit_code == 2
    assert "--intent-file" in r2.output

    # --intent-file without --llm
    r3 = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--intent-file", str(intent)],
    )
    assert r3.exit_code == 2
    assert "--llm" in r3.output

    # --llm-model without --llm
    r4 = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--llm-model", "gemini-2.5-flash"],
    )
    assert r4.exit_code == 2
    assert "--llm" in r4.output

    # --llm-timeout <= 0
    r5 = runner.invoke(
        cli_main.app,
        [
            "check",
            "--path",
            str(tmp_path),
            "--base",
            "main",
            "--llm",
            "--intent-file",
            str(intent),
            "--llm-timeout",
            "0",
        ],
    )
    assert r5.exit_code == 2
    assert "--llm-timeout" in r5.output


def test_cli_renders_partial_review_and_escapes_llm_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    intent = tmp_path / "intent.txt"
    intent.write_text("Small update.", encoding="utf-8")

    fake_result = CheckResult(
        files_checked=1,
        files_excluded=0,
        evaluation=EvaluationResult(findings=(), passed=True),
        preexisting_hidden=0,
        blast_radius=(),
        intent_verification=IntentVerificationReport(
            model="gemini-3.5-flash-lite",
            result=IntentVerificationResult(
                intent_alignment="mismatched",
                intent_summary="[red]Injected[/red] *summary* with | pipe",
                scope_creep_files=("services/a.py",),
                test_cheating_flags=(
                    TestCheatingFlag(file="tests/test_a.py", reason="Deleted assert in [test_a]"),
                ),
                undisclosed_behavior_changes=(
                    UndisclosedBehaviorChange(
                        file="app/login.py",
                        reason="Changed *400* to | `404` for [unknown] <user>",
                    ),
                ),
                semantic_risk_score=95,
                reviewer_focus_points=("Check `auth` & <script> tags",),
            ),
            warnings=(
                "PARTIAL REVIEW: Some PR content was omitted or truncated and was not reviewed by the LLM.",
                "Dropped 1 path(s) from scope_creep_files not present in the diff.",
                "Dropped 1 item(s) from undisclosed_behavior_changes not present in the diff.",
            ),
            truncated=("omitted 3 diff hunk(s) due to size limit (20000 -> 12000 chars)",),
            is_partial=True,
            payload_chars=15000,
            sensitive_files_skipped=1,
            secrets_redacted=2,
            dropped_scope_creep_files=1,
            dropped_undisclosed_behavior_files=1,
        ),
    )
    monkeypatch.setattr(cli_main, "run_check", lambda *args, **kwargs: fake_result)

    text_res = runner.invoke(
        cli_main.app,
        [
            "check",
            "--path",
            str(tmp_path),
            "--base",
            "main",
            "--llm",
            "--intent-file",
            str(intent),
        ],
    )
    assert text_res.exit_code == 0
    assert "Intent vs. Diff (Advisory) - PARTIAL REVIEW" in text_res.output
    assert "PARTIAL REVIEW: Some PR content was omitted or truncated" in text_res.output
    assert "omitted 3 diff hunk(s) due to size limit" in text_res.output
    assert "Secrets redacted: 2" in text_res.output
    assert "[red]Injected[/red]" in text_res.output
    assert "Semantic risk score: 95/100" in text_res.output
    assert "Dropped 1 path(s) from scope_creep_files" in text_res.output
    assert "Undisclosed behavior change: app/login.py: Changed *400* to | `404` for [unknown] <user>" in text_res.output
    assert "Out-of-diff undisclosed behavior changes dropped: 1" in text_res.output

    md_res = runner.invoke(
        cli_main.app,
        [
            "check",
            "--path",
            str(tmp_path),
            "--base",
            "main",
            "--llm",
            "--intent-file",
            str(intent),
            "--format",
            "markdown",
        ],
    )
    assert md_res.exit_code == 0
    assert "### Intent vs. Diff (Advisory) - PARTIAL REVIEW" in md_res.output
    assert "**PARTIAL REVIEW**:" in md_res.output
    assert r"omitted 3 diff hunk\(s\) due to size limit" in md_res.output
    assert r"\[red\]Injected\[/red\]" in md_res.output
    assert r"\<script\>" in md_res.output
    assert "- Undisclosed behavior changes:" in md_res.output
    assert (
        r"app/login.py: Changed \*400\* to \| \`404\` for \[unknown\] \<user\>"
        in md_res.output
    )
    assert "- Out-of-diff undisclosed behavior changes dropped: 1" in md_res.output
    assert "PASSED" in md_res.output or "Files checked: 1" in md_res.output


def test_cli_renders_no_undisclosed_behavior_changes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    intent = tmp_path / "intent.txt"
    intent.write_text("Small update.", encoding="utf-8")

    fake_result = CheckResult(
        files_checked=1,
        files_excluded=0,
        evaluation=EvaluationResult(findings=(), passed=True),
        preexisting_hidden=0,
        blast_radius=(),
        intent_verification=IntentVerificationReport(
            model="gemini-3.5-flash-lite",
            result=IntentVerificationResult(
                intent_alignment="aligned",
                intent_summary="Clean refactor.",
                semantic_risk_score=5,
            ),
            payload_chars=400,
        ),
    )
    monkeypatch.setattr(cli_main, "run_check", lambda *args, **kwargs: fake_result)

    text_res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(tmp_path), "--base", "main", "--llm", "--intent-file", str(intent)],
    )
    assert text_res.exit_code == 0
    assert "Undisclosed behavior changes: none" in text_res.output

    md_res = runner.invoke(
        cli_main.app,
        [
            "check",
            "--path",
            str(tmp_path),
            "--base",
            "main",
            "--llm",
            "--intent-file",
            str(intent),
            "--format",
            "markdown",
        ],
    )
    assert md_res.exit_code == 0
    assert "- Undisclosed behavior changes: none" in md_res.output


def test_cli_llm_warning_does_not_change_exit_code(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    intent = tmp_path / "intent.txt"
    intent.write_text("Small update.", encoding="utf-8")

    fake_result = CheckResult(
        files_checked=1,
        files_excluded=0,
        evaluation=EvaluationResult(findings=(), passed=True),
        preexisting_hidden=0,
        blast_radius=(),
        intent_verification=IntentVerificationReport(
            model="gemini-3.5-flash-lite",
            result=None,
            warnings=("LLM verification timed out after 30s: deadline exceeded",),
            is_partial=False,
            payload_chars=400,
        ),
    )
    monkeypatch.setattr(cli_main, "run_check", lambda *args, **kwargs: fake_result)

    res = runner.invoke(
        cli_main.app,
        [
            "check",
            "--path",
            str(tmp_path),
            "--base",
            "main",
            "--llm",
            "--intent-file",
            str(intent),
        ],
    )
    assert res.exit_code == 0
    assert "PARTIAL REVIEW" not in res.output
    assert "LLM verification timed out after 30s" in res.output
