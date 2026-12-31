"""Shared parser for `gatekeeper-ignore` inline suppression comments."""

from __future__ import annotations

import re
from collections.abc import Sequence

from tree_sitter import Node

from gatekeeper.parsers.base import node_text
from gatekeeper.parsers.models import SuppressionDirective

_DIRECTIVE_PREFIX = "gatekeeper-ignore"
SUPPRESSION_FORMAT_HINT = "expected 'gatekeeper-ignore: <rule-id> -- <reason>'"
_DIRECTIVE_ATTEMPT_RE = re.compile(rf"^{re.escape(_DIRECTIVE_PREFIX)}(?::|\s|$)")
_SEPARATOR_RE = re.compile(r"^(.*?)\s+--(?:\s+(.*)|$)")
_OPEN_BLOCK_RE = re.compile(r"^/\*+")
_CLOSE_BLOCK_RE = re.compile(r"\*+/$")


def _strip_single_line_marker(raw_comment: str) -> str:
    """Strip `#`, `//`, or single-line `/* ... */` / `/** ... **/` comment delimiters."""
    stripped = raw_comment.strip()
    if stripped.startswith("/*") and stripped.endswith("*/"):
        inner = _OPEN_BLOCK_RE.sub("", stripped)
        inner = _CLOSE_BLOCK_RE.sub("", inner)
        return inner.strip()
    if stripped.startswith("//"):
        return stripped.lstrip("/").strip()
    if stripped.startswith("#"):
        return stripped.lstrip("#").strip()
    return stripped


def _invalid_directive(line: int, raw: str, error: str) -> SuppressionDirective:
    return SuppressionDirective(line=line, raw=raw, error=error)


def _parse_single_line_body(body: str, line: int, raw: str) -> SuppressionDirective | None:
    if not _DIRECTIVE_ATTEMPT_RE.match(body):
        return None

    if not body.startswith(f"{_DIRECTIVE_PREFIX}:"):
        return _invalid_directive(
            line,
            raw,
            SUPPRESSION_FORMAT_HINT,
        )

    rest = body[len(_DIRECTIVE_PREFIX) + 1 :].strip()
    if not rest or rest.startswith("--"):
        return _invalid_directive(line, raw, "missing rule id")

    match = _SEPARATOR_RE.match(rest)
    if match is None:
        return _invalid_directive(line, raw, "missing '-- <reason>'")

    rule_part = match.group(1).strip()
    reason_part = (match.group(2) or "").strip()

    if not rule_part:
        return _invalid_directive(line, raw, "missing rule id")
    if "," in rule_part or any(ch.isspace() for ch in rule_part):
        return _invalid_directive(line, raw, "expected a single rule id")
    if not reason_part:
        return _invalid_directive(line, raw, "empty reason after '--'")

    return SuppressionDirective(
        line=line,
        rule_id=rule_part,
        reason=reason_part,
        raw=raw,
    )


def parse_suppression_comment(raw_comment: str, line: int) -> tuple[SuppressionDirective, ...]:
    """Extract zero or more `SuppressionDirective` entries from one Tree-sitter comment node."""
    stripped = raw_comment.strip()
    if stripped.startswith("/*") and stripped.endswith("*/") and "\n" in stripped:
        inner = stripped[2:-2]
        findings: list[SuppressionDirective] = []
        for offset, text_line in enumerate(inner.split("\n")):
            body = text_line.strip().lstrip("*").strip()
            if _DIRECTIVE_ATTEMPT_RE.match(body):
                findings.append(
                    _invalid_directive(
                        line + offset,
                        text_line.strip(),
                        "multiline block comments are not supported",
                    )
                )
        return tuple(findings)

    parsed = _parse_single_line_body(_strip_single_line_marker(raw_comment), line, raw_comment)
    return (parsed,) if parsed is not None else ()


def extract_suppressions(
    comment_nodes: Sequence[Node],
    source: bytes,
) -> tuple[SuppressionDirective, ...]:
    """Extract all `gatekeeper-ignore` directives from sorted Tree-sitter comment nodes."""
    directives: list[SuppressionDirective] = []
    for node in comment_nodes:
        raw = node_text(node, source)
        directives.extend(parse_suppression_comment(raw, node.start_point.row + 1))
    return tuple(directives)
