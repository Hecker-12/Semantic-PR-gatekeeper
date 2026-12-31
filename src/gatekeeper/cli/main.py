"""Typer CLI entrypoint for Gatekeeper."""

from __future__ import annotations

import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape

from gatekeeper.core.check import (
    DEFAULT_LLM_MODEL,
    DEFAULT_LLM_TIMEOUT_S,
    CheckResult,
    SkippedFile,
    UncheckedGroup,
    run_check,
)
from gatekeeper.core.graph import FileBlastRadius

app = typer.Typer(help="Semantic PR Risk & Architecture Gatekeeper.")

_MD_SPECIAL_RE = re.compile(r"([\\`*\[\]()_<>|#!~])")
_UNCHECKED_LIST_LIMIT = 50
_MARKDOWN_BLAST_RADIUS_LIMIT = 10


class OutputFormat(str, Enum):
    """Supported output formats for `gatekeeper check`."""

    TEXT = "text"
    MARKDOWN = "markdown"


@dataclass(frozen=True)
class _FindingRow:
    severity: str
    rule_id: str
    location: str
    message: str


@dataclass(frozen=True)
class _IntentSection:
    is_partial: bool
    model: str
    payload_chars: int
    secrets_redacted: int
    truncated: tuple[str, ...]
    warnings: tuple[str, ...]
    has_result: bool
    alignment: str = ""
    semantic_risk_score: int = 0
    summary: str = ""
    scope_creep_files: tuple[str, ...] = ()
    dropped_scope_creep_files: int = 0
    test_cheating_items: tuple[str, ...] = ()
    dropped_test_cheating_files: int = 0
    undisclosed_behavior_items: tuple[str, ...] = ()
    dropped_undisclosed_behavior_files: int = 0
    dynamic_import_items: tuple[str, ...] = ()
    reviewer_focus_points: tuple[str, ...] = ()


@dataclass(frozen=True)
class _ReportData:
    status: str
    files_checked: int
    files_excluded: int
    show_asset_imports: bool
    asset_imports: int
    blocking_count: int
    warning_count: int
    preexisting_hidden: int | None
    warnings: tuple[str, ...]
    findings: tuple[_FindingRow, ...]
    blast_radius_present: bool
    blast_radius_rows: tuple[FileBlastRadius, ...]
    blast_radius_total: int
    blast_radius_truncated: bool
    changed_label: str
    unchecked_listed: tuple[SkippedFile, ...]
    unchecked_more_count: int
    unchecked_summary: tuple[UncheckedGroup, ...]
    intent: _IntentSection | None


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


def _build_intent_section(result: CheckResult) -> _IntentSection | None:
    report = result.intent_verification
    if report is None:
        return None
    non_banner_warnings = tuple(
        w for w in report.warnings if not w.startswith("PARTIAL REVIEW:")
    )
    if report.result is None:
        return _IntentSection(
            is_partial=report.is_partial,
            model=report.model,
            payload_chars=report.payload_chars,
            secrets_redacted=report.secrets_redacted,
            truncated=report.truncated,
            warnings=non_banner_warnings,
            has_result=False,
        )
    llm_res = report.result
    dyn_items: list[str] = []
    for verdict in llm_res.dynamic_import_layer_verdicts:
        status_label = "VIOLATION" if verdict.violates_layer_rule else "OK"
        rule_suffix = f" ({verdict.rule_id})" if verdict.rule_id else ""
        dyn_items.append(
            f"[{status_label}] {verdict.file} -> {verdict.target}{rule_suffix}: {verdict.reason}"
        )
    return _IntentSection(
        is_partial=report.is_partial,
        model=report.model,
        payload_chars=report.payload_chars,
        secrets_redacted=report.secrets_redacted,
        truncated=report.truncated,
        warnings=non_banner_warnings,
        has_result=True,
        alignment=llm_res.intent_alignment,
        semantic_risk_score=llm_res.semantic_risk_score,
        summary=llm_res.intent_summary,
        scope_creep_files=llm_res.scope_creep_files,
        dropped_scope_creep_files=report.dropped_scope_creep_files,
        test_cheating_items=tuple(
            f"{flag.file}: {flag.reason}" for flag in llm_res.test_cheating_flags
        ),
        dropped_test_cheating_files=report.dropped_test_cheating_files,
        undisclosed_behavior_items=tuple(
            f"{item.file}: {item.reason}" for item in llm_res.undisclosed_behavior_changes
        ),
        dropped_undisclosed_behavior_files=report.dropped_undisclosed_behavior_files,
        dynamic_import_items=tuple(dyn_items),
        reviewer_focus_points=llm_res.reviewer_focus_points,
    )


def _build_report_data(
    result: CheckResult,
    *,
    blast_radius_limit: int | None,
) -> _ReportData:
    findings = result.evaluation.findings
    finding_rows = tuple(
        _FindingRow(
            severity=f.severity.upper(),
            rule_id=f.rule_id,
            location=f"{f.path}:{f.line}" if f.line is not None else f.path,
            message=f.message,
        )
        for f in findings
    )
    br_items = result.blast_radius or ()
    br_rows = br_items[:blast_radius_limit] if blast_radius_limit is not None else br_items
    changed_label = (
        "changed Python files" if result.language == "python" else "changed source files"
    )
    unchecked_listed = result.unchecked_files[:_UNCHECKED_LIST_LIMIT]
    unchecked_more = max(0, len(result.unchecked_files) - _UNCHECKED_LIST_LIMIT)
    return _ReportData(
        status="PASSED" if result.evaluation.passed else "FAILED",
        files_checked=result.files_checked,
        files_excluded=result.files_excluded,
        show_asset_imports=(result.language != "python" or result.asset_imports > 0),
        asset_imports=result.asset_imports,
        blocking_count=sum(1 for f in findings if f.severity == "blocking"),
        warning_count=sum(1 for f in findings if f.severity == "warning"),
        preexisting_hidden=result.preexisting_hidden,
        warnings=result.warnings,
        findings=finding_rows,
        blast_radius_present=result.blast_radius is not None,
        blast_radius_rows=br_rows,
        blast_radius_total=len(br_items),
        blast_radius_truncated=(len(br_rows) < len(br_items)),
        changed_label=changed_label,
        unchecked_listed=unchecked_listed,
        unchecked_more_count=unchecked_more,
        unchecked_summary=result.unchecked_summary,
        intent=_build_intent_section(result),
    )


def _emit_markdown(data: _ReportData, esc: Callable[[str], str]) -> str:
    lines: list[str] = [
        f"## Gatekeeper Check: {data.status}",
        f"- Files checked: {data.files_checked}",
        f"- Files excluded: {data.files_excluded}",
    ]
    if data.show_asset_imports:
        lines.append(f"- Asset imports: {data.asset_imports}")
    lines.extend(
        [
            f"- Blocking findings: {data.blocking_count}",
            f"- Warning findings: {data.warning_count}",
        ]
    )
    if data.preexisting_hidden is not None:
        lines.append(f"- Pre-existing findings hidden: {data.preexisting_hidden}")

    if data.warnings:
        lines.extend(["", "### Warnings"])
        lines.extend(f"- {esc(w)}" for w in data.warnings)

    lines.extend(["", "### Findings"])
    if data.findings:
        lines.extend(["| Severity | Rule | Location | Message |", "| --- | --- | --- | --- |"])
        lines.extend(
            f"| {esc(f.severity)} | {esc(f.rule_id)} | {esc(f.location)} | {esc(f.message)} |"
            for f in data.findings
        )
    else:
        lines.append("No findings.")

    if data.blast_radius_present:
        lines.extend(
            [
                "",
                "### Blast Radius (Advisory)",
                "Approximate counts (dynamic imports and re-exports are not traced; "
                "\\__init\\__.py packages are undercounted for dotted imports).",
            ]
        )
        if data.blast_radius_rows:
            lines.extend(["| File | Change | Direct | Transitive |", "| --- | --- | ---: | ---: |"])
            lines.extend(
                f"| {esc(item.path)} | {esc(item.change)} "
                f"| {item.direct_dependents} | {item.transitive_dependents} |"
                for item in data.blast_radius_rows
            )
            if data.blast_radius_truncated:
                lines.append(
                    f"Showing top {len(data.blast_radius_rows)} of "
                    f"{data.blast_radius_total} {data.changed_label}."
                )
        else:
            lines.append(f"No {data.changed_label}.")

    if data.unchecked_listed or data.unchecked_summary:
        lines.extend(["", "### Files Not Checked"])
        lines.extend(f"- {esc(s.path)}: {esc(s.reason)}" for s in data.unchecked_listed)
        if data.unchecked_more_count:
            lines.append(f"- ... and {data.unchecked_more_count} more listed files")
        lines.extend(
            f"- {grp.count} {esc(grp.label)} files: {esc(grp.reason)}"
            for grp in data.unchecked_summary
        )

    if data.intent is not None:
        intent = data.intent
        heading = (
            "### Intent vs. Diff (Advisory) - PARTIAL REVIEW"
            if intent.is_partial
            else "### Intent vs. Diff (Advisory)"
        )
        lines.extend(["", heading])
        if intent.is_partial:
            lines.append(
                "**PARTIAL REVIEW**: Some PR content was omitted or truncated "
                "and was NOT reviewed by the LLM."
            )
        lines.extend(
            [
                f"- Model: {esc(intent.model)}",
                f"- Payload chars: {intent.payload_chars}",
            ]
        )
        if intent.secrets_redacted:
            lines.append(f"- Secrets redacted from payload: {intent.secrets_redacted}")
        if intent.truncated:
            lines.append("- Omitted/truncated:")
            lines.extend(f"  - {esc(item)}" for item in intent.truncated)
        if intent.warnings:
            lines.append("- Warnings:")
            lines.extend(f"  - {esc(w)}" for w in intent.warnings)
        if intent.has_result:
            lines.extend(
                [
                    f"- Alignment: {esc(intent.alignment)}",
                    f"- Semantic risk score: {intent.semantic_risk_score}/100",
                    f"- Summary: {esc(intent.summary)}",
                ]
            )
            if intent.scope_creep_files:
                files_str = ", ".join(esc(p) for p in intent.scope_creep_files)
                lines.append(f"- Scope creep files: {files_str}")
            else:
                lines.append("- Scope creep files: none")
            if intent.dropped_scope_creep_files:
                lines.append(
                    f"- Out-of-diff scope creep paths dropped: {intent.dropped_scope_creep_files}"
                )
            if intent.test_cheating_items:
                lines.append("- Test cheating flags:")
                lines.extend(f"  - {esc(item)}" for item in intent.test_cheating_items)
            else:
                lines.append("- Test cheating flags: none")
            if intent.dropped_test_cheating_files:
                lines.append(
                    f"- Out-of-diff test cheating flags dropped: {intent.dropped_test_cheating_files}"
                )
            if intent.undisclosed_behavior_items:
                lines.append("- Undisclosed behavior changes:")
                lines.extend(f"  - {esc(item)}" for item in intent.undisclosed_behavior_items)
            else:
                lines.append("- Undisclosed behavior changes: none")
            if intent.dropped_undisclosed_behavior_files:
                lines.append(
                    "- Out-of-diff undisclosed behavior changes dropped: "
                    f"{intent.dropped_undisclosed_behavior_files}"
                )
            if intent.dynamic_import_items:
                lines.append("- Dynamic import layer verdicts:")
                lines.extend(f"  - {esc(item)}" for item in intent.dynamic_import_items)
            if intent.reviewer_focus_points:
                lines.append("- Reviewer focus points:")
                lines.extend(f"  - {esc(pt)}" for pt in intent.reviewer_focus_points)

    return "\n".join(lines)


def _emit_text(data: _ReportData, esc: Callable[[str], str]) -> str:
    lines: list[str] = [f"Warning: {esc(w)}" for w in data.warnings]
    for f in data.findings:
        lines.append(f"{esc(f.severity)}  {esc(f.rule_id)}  {esc(f.location)}")
        lines.append(f"    {esc(f.message)}")

    summary = (
        f"{data.status}: {data.files_checked} files checked, "
        f"{data.blocking_count} blocking, {data.warning_count} warning."
    )
    if data.preexisting_hidden is not None:
        summary = f"{summary} ({data.preexisting_hidden} pre-existing findings hidden)"
    lines.extend([summary, f"Files excluded: {data.files_excluded}"])
    if data.show_asset_imports:
        lines.append(f"Asset imports: {data.asset_imports}")

    if data.unchecked_listed or data.unchecked_summary:
        lines.append("Files not checked:")
        lines.extend(f"    {esc(s.path)}: {esc(s.reason)}" for s in data.unchecked_listed)
        if data.unchecked_more_count:
            lines.append(f"    ... and {data.unchecked_more_count} more listed files")
        lines.extend(
            f"    {grp.count} {esc(grp.label)} files: {esc(grp.reason)}"
            for grp in data.unchecked_summary
        )

    if data.blast_radius_rows:
        lines.append(
            "Blast radius (advisory; approximate due to dynamic imports, re-exports, "
            "and dotted package imports):"
        )
        lines.extend(
            f"    {esc(item.path)} ({item.change}): "
            f"{item.direct_dependents} direct, {item.transitive_dependents} transitive"
            for item in data.blast_radius_rows
        )

    if data.intent is not None:
        intent = data.intent
        header = (
            "Intent vs. Diff (Advisory) - PARTIAL REVIEW"
            if intent.is_partial
            else "Intent vs. Diff (Advisory)"
        )
        lines.append(header)
        if intent.is_partial:
            lines.append(
                "    PARTIAL REVIEW: Some PR content was omitted or truncated "
                "and was NOT reviewed by the LLM."
            )
        meta = f"    Model: {esc(intent.model)} | Payload: {intent.payload_chars} chars"
        if intent.secrets_redacted:
            meta = f"{meta} | Secrets redacted: {intent.secrets_redacted}"
        lines.append(meta)
        lines.extend(f"    Omitted/truncated: {esc(item)}" for item in intent.truncated)
        lines.extend(f"    Warning: {esc(w)}" for w in intent.warnings)
        if intent.has_result:
            lines.extend(
                [
                    f"    Alignment: {esc(intent.alignment)} | "
                    f"Semantic risk score: {intent.semantic_risk_score}/100",
                    f"    Summary: {esc(intent.summary)}",
                ]
            )
            if intent.scope_creep_files:
                files_str = ", ".join(esc(p) for p in intent.scope_creep_files)
                lines.append(f"    Scope creep files: {files_str}")
            else:
                lines.append("    Scope creep files: none")
            if intent.dropped_scope_creep_files:
                lines.append(
                    f"    Out-of-diff scope creep paths dropped: {intent.dropped_scope_creep_files}"
                )
            if intent.test_cheating_items:
                lines.extend(
                    f"    Test cheating flag: {esc(item)}" for item in intent.test_cheating_items
                )
            else:
                lines.append("    Test cheating flags: none")
            if intent.dropped_test_cheating_files:
                lines.append(
                    f"    Out-of-diff test cheating flags dropped: {intent.dropped_test_cheating_files}"
                )
            if intent.undisclosed_behavior_items:
                lines.extend(
                    f"    Undisclosed behavior change: {esc(item)}"
                    for item in intent.undisclosed_behavior_items
                )
            else:
                lines.append("    Undisclosed behavior changes: none")
            if intent.dropped_undisclosed_behavior_files:
                lines.append(
                    "    Out-of-diff undisclosed behavior changes dropped: "
                    f"{intent.dropped_undisclosed_behavior_files}"
                )
            lines.extend(
                f"    Dynamic import verdict: {esc(item)}" for item in intent.dynamic_import_items
            )
            if intent.reviewer_focus_points:
                lines.append("    Reviewer focus points:")
                lines.extend(f"      - {esc(pt)}" for pt in intent.reviewer_focus_points)

    return "\n".join(lines)


def render_report(
    result: CheckResult,
    output_format: OutputFormat = OutputFormat.TEXT,
    *,
    encoding: str | None = None,
) -> str:
    """Format a `CheckResult` as escaped Rich-ready text or GitHub-flavored Markdown."""
    if output_format == OutputFormat.MARKDOWN:
        data = _build_report_data(result, blast_radius_limit=_MARKDOWN_BLAST_RADIUS_LIMIT)
        return _emit_markdown(data, lambda s: _format_md_cell(s, encoding))
    data = _build_report_data(result, blast_radius_limit=None)
    return _emit_text(data, lambda s: _format_cell(s, encoding))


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
        result = run_check(
            path,
            config,
            base=base,
            llm=llm,
            intent_file=intent_file,
            llm_model=llm_model,
            llm_timeout_s=llm_timeout,
        )
        encoding = out_console.encoding or sys.stdout.encoding
        rendered = render_report(result, output_format, encoding=encoding)
        out_console.print(rendered, soft_wrap=True, highlight=False)
    except Exception as exc:
        _render_error(exc, err_console)
        raise typer.Exit(code=2) from exc

    raise typer.Exit(code=0 if result.evaluation.passed else 1)
