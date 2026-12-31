"""Unit tests for shared rule matching helpers and exhaustive UnresolvedReason mapping."""

from __future__ import annotations

from typing import get_args

import pytest
from pydantic import ValidationError

from gatekeeper.core.graph import ResolutionResult, UnresolvedImport, UnresolvedReason
from gatekeeper.core.rules._matching import excess_multiset, pair_by_priority
from gatekeeper.core.rules.engine import _UNRESOLVED_HANDLERS, _collect_builtin_findings


class TestUnresolvedReasonSeam:
    def test_handler_table_covers_every_literal(self) -> None:
        assert set(_UNRESOLVED_HANDLERS) == set(get_args(UnresolvedReason))

    def test_rejects_unknown_reason(self) -> None:
        with pytest.raises(ValidationError):
            UnresolvedImport(
                source="a.py",
                line=1,
                requested="x",
                reason="not_a_real_reason",  # type: ignore[arg-type]
            )

    @pytest.mark.parametrize(
        ("reason", "expected_rule_id", "expected_severity"),
        [
            ("alias_config_error", "alias-config-error", "blocking"),
            ("ambiguous_module", "unresolved-import", "warning"),
            ("excluded_import", "excluded-import", "blocking"),
            ("missing_module", "unresolved-import", "warning"),
            ("outside_source_roots", "unresolved-import", "warning"),
            ("possible_missing_alias", "possible-missing-alias", "blocking"),
            ("possible_missing_source_root", "possible-missing-source-root", "blocking"),
            ("relative_above_root", "unresolved-import", "warning"),
            ("tsconfig_error", "tsconfig-error", "blocking"),
            ("unchecked_extension", "unresolved-import", "warning"),
            ("undeclared_dependency", "unresolved-import", "warning"),
            ("unresolved_subpath_import", "unresolved-import", "warning"),
            ("workspace_package_unresolved", "unresolved-import", "warning"),
        ],
    )
    def test_every_reason_maps_to_expected_finding(
        self,
        reason: UnresolvedReason,
        expected_rule_id: str,
        expected_severity: str,
    ) -> None:
        item = UnresolvedImport(
            source="src/app.ts",
            line=7,
            requested="tsconfig.json" if reason == "tsconfig_error" else "mod",
            reason=reason,
            suggested_source_root="src" if reason == "possible_missing_source_root" else None,
            target_path="src/mod.d.ts" if reason in ("excluded_import", "unchecked_extension", "possible_missing_alias") else None,
            detail="bad paths" if reason in ("tsconfig_error", "workspace_package_unresolved") else None,
        )
        findings = _collect_builtin_findings((), ResolutionResult(edges=(), unresolved=(item,)))
        assert len(findings) == 1
        finding = findings[0]
        assert finding.rule_id == expected_rule_id
        assert finding.severity == expected_severity
        if reason == "tsconfig_error":
            assert finding.path == "tsconfig.json"
            assert finding.line == 1
        else:
            assert finding.path == "src/app.ts"
            assert finding.line == 7

    def test_tsconfig_errors_deduplicated_by_path_and_detail(self) -> None:
        dup_a = UnresolvedImport(
            source="a.ts", line=1, requested="tsconfig.json", reason="tsconfig_error", detail="bad"
        )
        dup_b = UnresolvedImport(
            source="b.ts", line=2, requested="tsconfig.json", reason="tsconfig_error", detail="bad"
        )
        other = UnresolvedImport(
            source="b.ts", line=3, requested="tsconfig.json", reason="tsconfig_error", detail="other"
        )
        findings = _collect_builtin_findings(
            (),
            ResolutionResult(edges=(), unresolved=(dup_a, dup_b, other)),
        )
        assert len(findings) == 2
        assert [f.message for f in findings] == [
            "Invalid or unsupported tsconfig 'tsconfig.json': bad",
            "Invalid or unsupported tsconfig 'tsconfig.json': other",
        ]


class TestPairByPriority:
    def test_matches_in_priority_order_with_fifo_ties(self) -> None:
        base = [("a", "f"), ("a", "f"), ("a", "g"), ("b", "h")]
        head = [("a", "g"), ("a", "f"), ("c", "h"), ("a", "x")]
        pairs, unmatched_base, unmatched_head = pair_by_priority(
            base,
            head,
            (
                lambda item: item,
                lambda item: item[1],
                lambda item: item[0],
            ),
            pair_remaining=False,
        )
        assert pairs == [(2, 0), (0, 1), (3, 2), (1, 3)]
        assert unmatched_base == []
        assert unmatched_head == []

    def test_pair_remaining_flag(self) -> None:
        base = ["x", "y"]
        head = ["p", "q", "r"]
        pairs_no_rem, un_b_no, un_h_no = pair_by_priority(
            base, head, (lambda s: s,), pair_remaining=False
        )
        assert pairs_no_rem == []
        assert un_b_no == [0, 1]
        assert un_h_no == [0, 1, 2]

        pairs_rem, un_b_rem, un_h_rem = pair_by_priority(
            base, head, (lambda s: s,), pair_remaining=True
        )
        assert pairs_rem == [(0, 0), (1, 1)]
        assert un_b_rem == []
        assert un_h_rem == [2]


class TestExcessMultiset:
    def test_preserves_order_and_cancels_exact_counts(self) -> None:
        base = [("skip", "a"), ("skip", "a"), ("xfail", "b")]
        head = [("skip", "a"), ("skip", "a"), ("skip", "a"), ("xfail", "c"), ("xfail", "b")]
        assert excess_multiset(base, head, lambda item: item) == [("skip", "a"), ("xfail", "c")]

    def test_handles_empty_sequences(self) -> None:
        assert excess_multiset([], [("k", 1)], lambda item: item[0]) == [("k", 1)]
        assert excess_multiset([("k", 1)], [], lambda item: item[0]) == []
