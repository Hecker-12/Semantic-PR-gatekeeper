"""Tests for parsing `gatekeeper-ignore` inline suppression comments."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest
from pydantic import ValidationError

from gatekeeper.parsers import SuppressionDirective, parse_source, parse_ts_js_source
from gatekeeper.parsers.suppressions import parse_suppression_comment


class TestSuppressionDirectiveModel:
    def test_valid_directive_invariants(self) -> None:
        directive = SuppressionDirective(
            line=3,
            rule_id="no-cycles",
            reason="legacy bootstrap",
            raw="# gatekeeper-ignore: no-cycles -- legacy bootstrap",
        )
        assert directive.is_valid is True
        assert directive.error is None

    def test_invalid_directive_rejects_partial_fields(self) -> None:
        with pytest.raises(ValidationError):
            SuppressionDirective(
                line=1,
                rule_id="no-cycles",
                reason=None,
                raw="# gatekeeper-ignore: no-cycles",
                error="missing '-- <reason>'",
            )

    def test_valid_directive_requires_rule_id_and_reason(self) -> None:
        with pytest.raises(ValidationError):
            SuppressionDirective(
                line=1,
                rule_id="no-cycles",
                reason=None,
                raw="# gatekeeper-ignore: no-cycles",
            )


class TestParseSuppressionComment:
    @pytest.mark.parametrize(
        ("raw", "expected_rule", "expected_reason"),
        [
            (
                "# gatekeeper-ignore: no-cycles -- legacy bootstrap",
                "no-cycles",
                "legacy bootstrap",
            ),
            (
                "#gatekeeper-ignore:   layer_rule.v1 -- reason -- with extra dashes  ",
                "layer_rule.v1",
                "reason -- with extra dashes",
            ),
            (
                "## gatekeeper-ignore: no-foo -- double hash",
                "no-foo",
                "double hash",
            ),
            (
                "// gatekeeper-ignore: client-no-components -- migration shim",
                "client-no-components",
                "migration shim",
            ),
            (
                "/* gatekeeper-ignore: no-cycles -- single line block */",
                "no-cycles",
                "single line block",
            ),
            (
                "/** gatekeeper-ignore: jsdoc-rule -- docblock comment **/",
                "jsdoc-rule",
                "docblock comment",
            ),
            (
                "/* gatekeeper-ignore: glob-rule -- matches src/** */",
                "glob-rule",
                "matches src/**",
            ),
            (
                "# gatekeeper-ignore: api/no-db -- slash matches config.py",
                "api/no-db",
                "slash matches config.py",
            ),
        ],
    )
    def test_parses_valid_directives(
        self,
        raw: str,
        expected_rule: str,
        expected_reason: str,
    ) -> None:
        results = parse_suppression_comment(raw, line=7)
        assert len(results) == 1
        d = results[0]
        assert d.is_valid is True
        assert d.line == 7
        assert d.rule_id == expected_rule
        assert d.reason == expected_reason
        assert d.error is None
        assert d.raw == raw

    @pytest.mark.parametrize(
        "raw",
        [
            "# normal comment",
            "# Report newly added gatekeeper-ignore comments for review",
            "# GATEKEEPER-IGNORE: no-cycles -- wrong case",
            "# gatekeeper-ignored: no-cycles -- not the directive",
            "// ordinary ts comment",
            "/* block comment\n * mentioning gatekeeper-ignore in prose\n */",
        ],
    )
    def test_ignores_non_directive_comments(self, raw: str) -> None:
        assert parse_suppression_comment(raw, line=1) == ()

    @pytest.mark.parametrize(
        ("raw", "error_fragment"),
        [
            ("# gatekeeper-ignore", "expected 'gatekeeper-ignore:"),
            ("# gatekeeper-ignore no-cycles -- missing colon", "expected 'gatekeeper-ignore:"),
            ("# gatekeeper-ignore:", "missing rule id"),
            ("# gatekeeper-ignore:   ", "missing rule id"),
            ("# gatekeeper-ignore: -- reason only", "missing rule id"),
            ("# gatekeeper-ignore: no-cycles", "missing '-- <reason>'"),
            ("# gatekeeper-ignore: no-cycles --", "empty reason"),
            ("# gatekeeper-ignore: no-cycles --   ", "empty reason"),
            ("# gatekeeper-ignore: rule-a, rule-b -- two rules", "single rule id"),
            ("# gatekeeper-ignore: rule-a rule-b -- two rules", "single rule id"),
            ("/** gatekeeper-ignore: no-cycles -- **/", "empty reason"),
            ("/* gatekeeper-ignore: no-cycles -- **/", "empty reason"),
        ],
    )
    def test_reports_malformed_directives(self, raw: str, error_fragment: str) -> None:
        results = parse_suppression_comment(raw, line=4)
        assert len(results) == 1
        d = results[0]
        assert d.is_valid is False
        assert d.line == 4
        assert d.rule_id is None
        assert d.reason is None
        assert d.error is not None
        assert error_fragment in d.error

    def test_reports_multiline_block_comment_at_directive_line(self) -> None:
        raw = "/*\n * gatekeeper-ignore: no-cycles -- hidden in block\n */"
        results = parse_suppression_comment(raw, line=10)
        assert len(results) == 1
        d = results[0]
        assert d.is_valid is False
        assert d.line == 11
        assert d.error is not None
        assert "multiline" in d.error


class TestParserIntegration:
    def test_python_extracts_comments_and_ignores_strings(self) -> None:
        source = (
            b'"""\n'
            b"# gatekeeper-ignore: fake-docstring -- must not match\n"
            b'"""\n'
            b"NOTE = '# gatekeeper-ignore: fake-string -- must not match'\n"
            b"# gatekeeper-ignore: no-cycles -- standalone reason\n"
            b"import os  # gatekeeper-ignore: client-no-os -- inline reason\n"
            b"# gatekeeper-ignore: missing-reason\n"
        )
        parsed = parse_source(source, PurePosixPath("src/app.py"))
        assert len(parsed.suppressions) == 3

        s0, s1, s2 = parsed.suppressions
        assert (s0.line, s0.rule_id, s0.reason, s0.is_valid) == (
            5,
            "no-cycles",
            "standalone reason",
            True,
        )
        assert (s1.line, s1.rule_id, s1.reason, s1.is_valid) == (
            6,
            "client-no-os",
            "inline reason",
            True,
        )
        assert s2.line == 7
        assert s2.is_valid is False

    @pytest.mark.parametrize("filename", ["src/app.ts", "src/app.tsx", "src/app.js", "src/app.jsx"])
    def test_ts_js_extracts_comments_and_ignores_strings(self, filename: str) -> None:
        source = (
            b"const s1 = '// gatekeeper-ignore: fake-1 -- string';\n"
            b"const s2 = `/* gatekeeper-ignore: fake-2 -- template */`;\n"
            b"// gatekeeper-ignore: no-cycles -- line comment\n"
            b"/* gatekeeper-ignore: ui-no-db -- block comment */\n"
            b"/** gatekeeper-ignore: jsdoc-rule -- jsdoc comment */\n"
            b"/*\n"
            b" * gatekeeper-ignore: hidden-rule -- multiline\n"
            b" */\n"
        )
        parsed = parse_ts_js_source(source, PurePosixPath(filename))
        assert len(parsed.suppressions) == 4

        s0, s1, s2, s3 = parsed.suppressions
        assert (s0.line, s0.rule_id, s0.reason, s0.is_valid) == (
            3,
            "no-cycles",
            "line comment",
            True,
        )
        assert (s1.line, s1.rule_id, s1.reason, s1.is_valid) == (
            4,
            "ui-no-db",
            "block comment",
            True,
        )
        assert (s2.line, s2.rule_id, s2.reason, s2.is_valid) == (
            5,
            "jsdoc-rule",
            "jsdoc comment",
            True,
        )
        assert s3.line == 7
        assert s3.is_valid is False
