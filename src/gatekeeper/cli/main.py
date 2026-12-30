"""Typer CLI entrypoint for Gatekeeper."""

from __future__ import annotations

import re
import sys
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape

from gatekeeper.core.check import CheckResult, run_check
from gatekeeper.core.intent_verifier import DEFAULT_LLM_MODEL, DEFAULT_LLM_TIMEOUT_S

app = typer.Typer(help="Semantic PR Risk & Architecture Gatekeeper.")

_MD_SPECIAL_RE = re.compile(r"([\\`*\[\]()_<>|#!~])")


class OutputFormat(str, Enum):
    """Supported output formats for `gatekeeper check`."""

    TEXT = "text"
    MARKDOWN = "markdown"


def _console_safe(text: str, encoding: str | None) -> str:
    """Ensure `text` can be written to `encoding` without raising UnicodeEncodeError."""
    if not encoding:
        return text
    try:
        text.encode(encoding)
        return text
    except UnicodeEncodeError:
        return text.encode(encoding, errors="backslashreplace").decode(encoding)


def _format_cell(text: str, encoding: str | None) -> str:
    """Escape Rich markup and sanitize for the active console encoding."""
    return escape(_console_safe(text, encoding))


def _escape_markdown(text: str, encoding: str | None) -> str:
    """Escape Markdown metacharacters and normalize newlines for inline/table cells."""
    safe = _console_safe(text, encoding)
    single_line = safe.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")
    return _MD_SPECIAL_RE.sub(r"\\\1", single_line)


def _format_md_cell(text: str, encoding: str | None) -> str:
    """Apply Markdown and Rich markup escaping together for Console output."""
    return escape(_escape_markdown(text, encoding))


def _render_markdown(result: CheckResult, console: Console) -> None:
    """Render check results as GitHub-flavored Markdown with escaped file text."""
    encoding = console.encoding or sys.stdout.encoding
    findings = result.evaluation.findings
    blocking_count = sum(1 for f in findings if f.severity == "blocking")
    warning_count = sum(1 for f in findings if f.severity == "warning")
    status = "PASSED" if result.evaluation.passed else "FAILED"

    console.print(f"## Gatekeeper Check: {status}", soft_wrap=True, highlight=False)
    console.print(
        f"- Files checked: {result.files_checked}",
        soft_wrap=True,
        highlight=False,
    )
    console.print(
        f"- Files excluded: {result.files_excluded}",
        soft_wrap=True,
        highlight=False,
    )
    if result.language != "python" or result.asset_imports > 0:
        console.print(
            f"- Asset imports: {result.asset_imports}",
            soft_wrap=True,
            highlight=False,
        )
    console.print(
        f"- Blocking findings: {blocking_count}",
        soft_wrap=True,
        highlight=False,
    )
    console.print(
        f"- Warning findings: {warning_count}",
        soft_wrap=True,
        highlight=False,
    )
    if result.preexisting_hidden is not None:
        console.print(
            f"- Pre-existing findings hidden: {result.preexisting_hidden}",
            soft_wrap=True,
            highlight=False,
        )

    if result.warnings:
        console.print("", soft_wrap=True, highlight=False)
        console.print("### Warnings", soft_wrap=True, highlight=False)
        for warning in result.warnings:
            console.print(
                f"- {_format_md_cell(warning, encoding)}",
                soft_wrap=True,
                highlight=False,
            )

    console.print("", soft_wrap=True, highlight=False)
    console.print("### Findings", soft_wrap=True, highlight=False)
    if findings:
        console.print("| Severity | Rule | Location | Message |", soft_wrap=True, highlight=False)
        console.print("| --- | --- | --- | --- |", soft_wrap=True, highlight=False)
        for finding in findings:
            location = (
                f"{finding.path}:{finding.line}"
                if finding.line is not None
                else finding.path
            )
            console.print(
                f"| {_format_md_cell(finding.severity.upper(), encoding)} "
                f"| {_format_md_cell(finding.rule_id, encoding)} "
                f"| {_format_md_cell(location, encoding)} "
                f"| {_format_md_cell(finding.message, encoding)} |",
                soft_wrap=True,
                highlight=False,
            )
    else:
        console.print("No findings.", soft_wrap=True, highlight=False)

    if result.blast_radius is not None:
        console.print("", soft_wrap=True, highlight=False)
        console.print("### Blast Radius (Advisory)", soft_wrap=True, highlight=False)
        console.print(
            "Approximate counts (dynamic imports and re-exports are not traced; "
            "\\__init\\__.py packages are undercounted for dotted imports).",
            soft_wrap=True,
            highlight=False,
        )
        if result.blast_radius:
            console.print(
                "| File | Change | Direct | Transitive |",
                soft_wrap=True,
                highlight=False,
            )
            console.print("| --- | --- | ---: | ---: |", soft_wrap=True, highlight=False)
            for item in result.blast_radius[:10]:
                console.print(
                    f"| {_format_md_cell(item.path, encoding)} "
                    f"| {_format_md_cell(item.change, encoding)} "
                    f"| {item.direct_dependents} "
                    f"| {item.transitive_dependents} |",
                    soft_wrap=True,
                    highlight=False,
                )
            if len(result.blast_radius) > 10:
                changed_label = (
                    "changed Python files"
                    if result.language == "python"
                    else "changed source files"
                )
                console.print(
                    f"Showing top 10 of {len(result.blast_radius)} {changed_label}.",
                    soft_wrap=True,
                    highlight=False,
                )
        else:
            empty_label = (
                "No changed Python files."
                if result.language == "python"
                else "No changed source files."
            )
            console.print(empty_label, soft_wrap=True, highlight=False)

    if result.unchecked_files or result.unchecked_summary:
        console.print("", soft_wrap=True, highlight=False)
        console.print("### Files Not Checked", soft_wrap=True, highlight=False)
        for skipped in result.unchecked_files[:50]:
            console.print(
                f"- {_format_md_cell(skipped.path, encoding)}: "
                f"{_format_md_cell(skipped.reason, encoding)}",
                soft_wrap=True,
                highlight=False,
            )
        if len(result.unchecked_files) > 50:
            console.print(
                f"- ... and {len(result.unchecked_files) - 50} more listed files",
                soft_wrap=True,
                highlight=False,
            )
        for grp in result.unchecked_summary:
            console.print(
                f"- {grp.count} {_format_md_cell(grp.label, encoding)} files: "
                f"{_format_md_cell(grp.reason, encoding)}",
                soft_wrap=True,
                highlight=False,
            )

    if result.intent_verification is not None:
        report = result.intent_verification
        heading = (
            "### Intent vs. Diff (Advisory) - PARTIAL REVIEW"
            if report.is_partial
            else "### Intent vs. Diff (Advisory)"
        )
        console.print("", soft_wrap=True, highlight=False)
        console.print(heading, soft_wrap=True, highlight=False)
        if report.is_partial:
            console.print(
                "**PARTIAL REVIEW**: Some PR content was omitted or truncated "
                "and was NOT reviewed by the LLM.",
                soft_wrap=True,
                highlight=False,
            )
        console.print(
            f"- Model: {_format_md_cell(report.model, encoding)}",
            soft_wrap=True,
            highlight=False,
        )
        console.print(
            f"- Payload chars: {report.payload_chars}",
            soft_wrap=True,
            highlight=False,
        )
        if report.secrets_redacted:
            console.print(
                f"- Secrets redacted from payload: {report.secrets_redacted}",
                soft_wrap=True,
                highlight=False,
            )
        if report.truncated:
            console.print("- Omitted/truncated:", soft_wrap=True, highlight=False)
            for item in report.truncated:
                console.print(
                    f"  - {_format_md_cell(item, encoding)}",
                    soft_wrap=True,
                    highlight=False,
                )
        non_banner_warnings = [
            w for w in report.warnings if not w.startswith("PARTIAL REVIEW:")
        ]
        if non_banner_warnings:
            console.print("- Warnings:", soft_wrap=True, highlight=False)
            for warning in non_banner_warnings:
                console.print(
                    f"  - {_format_md_cell(warning, encoding)}",
                    soft_wrap=True,
                    highlight=False,
                )
        if report.result is not None:
            llm_res = report.result
            console.print(
                f"- Alignment: {_format_md_cell(llm_res.intent_alignment, encoding)}",
                soft_wrap=True,
                highlight=False,
            )
            console.print(
                f"- Semantic risk score: {llm_res.semantic_risk_score}/100",
                soft_wrap=True,
                highlight=False,
            )
            console.print(
                f"- Summary: {_format_md_cell(llm_res.intent_summary, encoding)}",
                soft_wrap=True,
                highlight=False,
            )
            if llm_res.scope_creep_files:
                files_str = ", ".join(
                    _format_md_cell(p, encoding) for p in llm_res.scope_creep_files
                )
                console.print(
                    f"- Scope creep files: {files_str}",
                    soft_wrap=True,
                    highlight=False,
                )
            else:
                console.print("- Scope creep files: none", soft_wrap=True, highlight=False)
            if report.dropped_scope_creep_files:
                console.print(
                    f"- Out-of-diff scope creep paths dropped: {report.dropped_scope_creep_files}",
                    soft_wrap=True,
                    highlight=False,
                )
            if llm_res.test_cheating_flags:
                console.print("- Test cheating flags:", soft_wrap=True, highlight=False)
                for flag in llm_res.test_cheating_flags:
                    console.print(
                        f"  - {_format_md_cell(f'{flag.file}: {flag.reason}', encoding)}",
                        soft_wrap=True,
                        highlight=False,
                    )
            else:
                console.print("- Test cheating flags: none", soft_wrap=True, highlight=False)
            if report.dropped_test_cheating_files:
                console.print(
                    f"- Out-of-diff test cheating flags dropped: {report.dropped_test_cheating_files}",
                    soft_wrap=True,
                    highlight=False,
                )
            if llm_res.undisclosed_behavior_changes:
                console.print("- Undisclosed behavior changes:", soft_wrap=True, highlight=False)
                for item in llm_res.undisclosed_behavior_changes:
                    console.print(
                        f"  - {_format_md_cell(f'{item.file}: {item.reason}', encoding)}",
                        soft_wrap=True,
                        highlight=False,
                    )
            else:
                console.print(
                    "- Undisclosed behavior changes: none",
                    soft_wrap=True,
                    highlight=False,
                )
            if report.dropped_undisclosed_behavior_files:
                console.print(
                    f"- Out-of-diff undisclosed behavior changes dropped: {report.dropped_undisclosed_behavior_files}",
                    soft_wrap=True,
                    highlight=False,
                )
            if llm_res.dynamic_import_layer_verdicts:
                console.print("- Dynamic import layer verdicts:", soft_wrap=True, highlight=False)
                for verdict in llm_res.dynamic_import_layer_verdicts:
                    status_label = "VIOLATION" if verdict.violates_layer_rule else "OK"
                    rule_suffix = f" ({verdict.rule_id})" if verdict.rule_id else ""
                    summary = (
                        f"[{status_label}] {verdict.file} -> {verdict.target}"
                        f"{rule_suffix}: {verdict.reason}"
                    )
                    console.print(
                        f"  - {_format_md_cell(summary, encoding)}",
                        soft_wrap=True,
                        highlight=False,
                    )
            if llm_res.reviewer_focus_points:
                console.print("- Reviewer focus points:", soft_wrap=True, highlight=False)
                for point in llm_res.reviewer_focus_points:
                    console.print(
                        f"  - {_format_md_cell(point, encoding)}",
                        soft_wrap=True,
                        highlight=False,
                    )


def _render_result(result: CheckResult, console: Console) -> None:
    """Render discovery warnings, two-line findings, and summary."""
    encoding = console.encoding or sys.stdout.encoding
    for warning in result.warnings:
        console.print(
            f"Warning: {_format_cell(warning, encoding)}",
            soft_wrap=True,
            highlight=False,
        )

    findings = result.evaluation.findings
    for finding in findings:
        location = (
            f"{finding.path}:{finding.line}"
            if finding.line is not None
            else finding.path
        )
        header = (
            f"{_format_cell(finding.severity.upper(), encoding)}  "
            f"{_format_cell(finding.rule_id, encoding)}  "
            f"{_format_cell(location, encoding)}"
        )
        console.print(header, soft_wrap=True, highlight=False)
        console.print(
            f"    {_format_cell(finding.message, encoding)}",
            soft_wrap=True,
            highlight=False,
        )

    blocking_count = sum(1 for f in findings if f.severity == "blocking")
    warning_count = sum(1 for f in findings if f.severity == "warning")
    status = "PASSED" if result.evaluation.passed else "FAILED"
    summary = (
        f"{status}: {result.files_checked} files checked, "
        f"{blocking_count} blocking, {warning_count} warning."
    )
    if result.preexisting_hidden is not None:
        summary = f"{summary} ({result.preexisting_hidden} pre-existing findings hidden)"
    console.print(
        summary,
        soft_wrap=True,
        highlight=False,
    )
    console.print(
        f"Files excluded: {result.files_excluded}",
        soft_wrap=True,
        highlight=False,
    )
    if result.language != "python" or result.asset_imports > 0:
        console.print(
            f"Asset imports: {result.asset_imports}",
            soft_wrap=True,
            highlight=False,
        )
    if result.unchecked_files or result.unchecked_summary:
        console.print("Files not checked:", soft_wrap=True, highlight=False)
        for skipped in result.unchecked_files[:50]:
            console.print(
                f"    {_format_cell(skipped.path, encoding)}: "
                f"{_format_cell(skipped.reason, encoding)}",
                soft_wrap=True,
                highlight=False,
            )
        if len(result.unchecked_files) > 50:
            console.print(
                f"    ... and {len(result.unchecked_files) - 50} more listed files",
                soft_wrap=True,
                highlight=False,
            )
        for grp in result.unchecked_summary:
            console.print(
                f"    {grp.count} {_format_cell(grp.label, encoding)} files: "
                f"{_format_cell(grp.reason, encoding)}",
                soft_wrap=True,
                highlight=False,
            )
    if result.blast_radius:
        console.print(
            "Blast radius (advisory; approximate due to dynamic imports, re-exports, and dotted package imports):",
            soft_wrap=True,
            highlight=False,
        )
        for item in result.blast_radius:
            console.print(
                f"    {_format_cell(item.path, encoding)} ({item.change}): "
                f"{item.direct_dependents} direct, {item.transitive_dependents} transitive",
                soft_wrap=True,
                highlight=False,
            )

    if result.intent_verification is not None:
        report = result.intent_verification
        header = (
            "Intent vs. Diff (Advisory) - PARTIAL REVIEW"
            if report.is_partial
            else "Intent vs. Diff (Advisory)"
        )
        console.print(header, soft_wrap=True, highlight=False)
        if report.is_partial:
            console.print(
                "    PARTIAL REVIEW: Some PR content was omitted or truncated "
                "and was NOT reviewed by the LLM.",
                soft_wrap=True,
                highlight=False,
            )
        meta = f"    Model: {_format_cell(report.model, encoding)} | Payload: {report.payload_chars} chars"
        if report.secrets_redacted:
            meta = f"{meta} | Secrets redacted: {report.secrets_redacted}"
        console.print(meta, soft_wrap=True, highlight=False)
        for item in report.truncated:
            console.print(
                f"    Omitted/truncated: {_format_cell(item, encoding)}",
                soft_wrap=True,
                highlight=False,
            )
        for warning in report.warnings:
            if warning.startswith("PARTIAL REVIEW:"):
                continue
            console.print(
                f"    Warning: {_format_cell(warning, encoding)}",
                soft_wrap=True,
                highlight=False,
            )
        if report.result is not None:
            llm_res = report.result
            console.print(
                f"    Alignment: {_format_cell(llm_res.intent_alignment, encoding)} | "
                f"Semantic risk score: {llm_res.semantic_risk_score}/100",
                soft_wrap=True,
                highlight=False,
            )
            console.print(
                f"    Summary: {_format_cell(llm_res.intent_summary, encoding)}",
                soft_wrap=True,
                highlight=False,
            )
            if llm_res.scope_creep_files:
                files_str = ", ".join(
                    _format_cell(p, encoding) for p in llm_res.scope_creep_files
                )
                console.print(
                    f"    Scope creep files: {files_str}",
                    soft_wrap=True,
                    highlight=False,
                )
            else:
                console.print("    Scope creep files: none", soft_wrap=True, highlight=False)
            if report.dropped_scope_creep_files:
                console.print(
                    f"    Out-of-diff scope creep paths dropped: {report.dropped_scope_creep_files}",
                    soft_wrap=True,
                    highlight=False,
                )
            if llm_res.test_cheating_flags:
                for flag in llm_res.test_cheating_flags:
                    console.print(
                        f"    Test cheating flag: {_format_cell(f'{flag.file}: {flag.reason}', encoding)}",
                        soft_wrap=True,
                        highlight=False,
                    )
            else:
                console.print("    Test cheating flags: none", soft_wrap=True, highlight=False)
            if report.dropped_test_cheating_files:
                console.print(
                    f"    Out-of-diff test cheating flags dropped: {report.dropped_test_cheating_files}",
                    soft_wrap=True,
                    highlight=False,
                )
            if llm_res.undisclosed_behavior_changes:
                for item in llm_res.undisclosed_behavior_changes:
                    console.print(
                        f"    Undisclosed behavior change: {_format_cell(f'{item.file}: {item.reason}', encoding)}",
                        soft_wrap=True,
                        highlight=False,
                    )
            else:
                console.print(
                    "    Undisclosed behavior changes: none",
                    soft_wrap=True,
                    highlight=False,
                )
            if report.dropped_undisclosed_behavior_files:
                console.print(
                    f"    Out-of-diff undisclosed behavior changes dropped: {report.dropped_undisclosed_behavior_files}",
                    soft_wrap=True,
                    highlight=False,
                )
            if llm_res.dynamic_import_layer_verdicts:
                for verdict in llm_res.dynamic_import_layer_verdicts:
                    status_label = "VIOLATION" if verdict.violates_layer_rule else "OK"
                    rule_suffix = f" ({verdict.rule_id})" if verdict.rule_id else ""
                    summary = (
                        f"[{status_label}] {verdict.file} -> {verdict.target}"
                        f"{rule_suffix}: {verdict.reason}"
                    )
                    console.print(
                        f"    Dynamic import verdict: {_format_cell(summary, encoding)}",
                        soft_wrap=True,
                        highlight=False,
                    )
            if llm_res.reviewer_focus_points:
                console.print("    Reviewer focus points:", soft_wrap=True, highlight=False)
                for point in llm_res.reviewer_focus_points:
                    console.print(
                        f"      - {_format_cell(point, encoding)}",
                        soft_wrap=True,
                        highlight=False,
                    )


def _render_error(exc: Exception, console: Console) -> None:
    """Render an execution failure message safely for any console encoding."""
    encoding = console.encoding or sys.stderr.encoding
    try:
        console.print(
            f"Error: {_format_cell(str(exc), encoding)}",
            soft_wrap=True,
            highlight=False,
        )
    except Exception:
        sys.stderr.write("Error: check failed\n")


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    """Run the Gatekeeper CLI."""
    if ctx.invoked_subcommand is None:
        typer.echo("Gatekeeper ready")


@app.command()
def check(
    path: Annotated[
        Path,
        typer.Option(
            "--path",
            help="Repository root directory to check.",
        ),
    ] = Path("."),
    config: Annotated[
        Path | None,
        typer.Option(
            "--config",
            help="Path to architecture.yaml (defaults to <path>/architecture.yaml).",
        ),
    ] = None,
    base: Annotated[
        str | None,
        typer.Option(
            "--base",
            help="Compare HEAD against merge-base with this git ref.",
        ),
    ] = None,
    output_format: Annotated[
        OutputFormat,
        typer.Option(
            "--format",
            help="Output format (text or markdown).",
        ),
    ] = OutputFormat.TEXT,
    llm: Annotated[
        bool,
        typer.Option(
            "--llm",
            help=(
                "Run advisory LLM Intent vs. Diff verifier (requires --base and --intent-file). "
                "Secret redaction is pattern-based and can miss secrets."
            ),
        ),
    ] = False,
    intent_file: Annotated[
        Path | None,
        typer.Option(
            "--intent-file",
            help="Path to UTF-8 text file describing the PR intent (used with --llm).",
        ),
    ] = None,
    llm_model: Annotated[
        str,
        typer.Option(
            "--llm-model",
            help="Gemini model name for --llm.",
        ),
    ] = DEFAULT_LLM_MODEL,
    llm_timeout: Annotated[
        float,
        typer.Option(
            "--llm-timeout",
            help="Request timeout in seconds for --llm.",
        ),
    ] = DEFAULT_LLM_TIMEOUT_S,
) -> None:
    """Analyze a repository against architecture rules."""
    out_console = Console(soft_wrap=True, emoji=False)
    err_console = Console(stderr=True, soft_wrap=True)

    try:
        if llm:
            if base is None:
                raise ValueError("--llm requires --base <ref>.")
            if intent_file is None:
                raise ValueError("--llm requires --intent-file <path>.")
            if not llm_model or not llm_model.strip():
                raise ValueError("--llm-model must be a non-empty string.")
            if llm_timeout <= 0:
                raise ValueError("--llm-timeout must be greater than 0.")
            result = run_check(
                path,
                config,
                base=base,
                llm=True,
                intent_file=intent_file,
                llm_model=llm_model,
                llm_timeout_s=llm_timeout,
            )
        else:
            if intent_file is not None:
                raise ValueError("--intent-file requires --llm.")
            if llm_model != DEFAULT_LLM_MODEL:
                raise ValueError("--llm-model requires --llm.")
            if llm_timeout != DEFAULT_LLM_TIMEOUT_S:
                raise ValueError("--llm-timeout requires --llm.")
            result = run_check(path, config, base=base)
        if output_format == OutputFormat.MARKDOWN:
            _render_markdown(result, out_console)
        else:
            _render_result(result, out_console)
    except Exception as exc:
        _render_error(exc, err_console)
        raise typer.Exit(code=2) from exc

    raise typer.Exit(code=0 if result.evaluation.passed else 1)
