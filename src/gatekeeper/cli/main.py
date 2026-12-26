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
                console.print(
                    f"Showing top 10 of {len(result.blast_radius)} changed Python files.",
                    soft_wrap=True,
                    highlight=False,
                )
        else:
            console.print("No changed Python files.", soft_wrap=True, highlight=False)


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
) -> None:
    """Analyze a Python repository against architecture rules."""
    out_console = Console(soft_wrap=True, emoji=False)
    err_console = Console(stderr=True, soft_wrap=True)

    try:
        result = run_check(path, config, base=base)
        if output_format == OutputFormat.MARKDOWN:
            _render_markdown(result, out_console)
        else:
            _render_result(result, out_console)
    except Exception as exc:
        _render_error(exc, err_console)
        raise typer.Exit(code=2) from exc

    raise typer.Exit(code=0 if result.evaluation.passed else 1)
