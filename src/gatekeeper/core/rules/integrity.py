"""Deterministic test integrity checks comparing merge-base vs HEAD test files."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from collections.abc import Sequence

from gatekeeper.core.rules.models import Finding
from gatekeeper.parsers.integrity_facts import (
    BroadRaisesSite,
    PytestConfigFacts,
    SkipXfailSite,
    SuiteClassFacts,
    SuiteFileFacts,
    SuiteFunctionFacts,
    SwallowHandlerSite,
)


def _match_functions(
    base_funcs: list[SuiteFunctionFacts],
    head_funcs: list[SuiteFunctionFacts],
) -> tuple[list[tuple[SuiteFunctionFacts, SuiteFunctionFacts]], list[SuiteFunctionFacts], list[SuiteFunctionFacts]]:
    """Match base test functions to head test functions.

    Priority:
      1. Exact `(path, qualname)` (handles in-place edits and assertion/skip checks)
      2. Same `(path, body_fingerprint)` (renamed in place)
      3. Same `(qualname, body_fingerprint)` (moved to another test file)
      4. Same `body_fingerprint` (moved and renamed across test files)
    """
    matched_base: set[int] = set()
    matched_head: set[int] = set()
    pairs: list[tuple[SuiteFunctionFacts, SuiteFunctionFacts]] = []

    def _pair_by_key(key_fn) -> None:
        base_by_key: dict[object, deque[int]] = defaultdict(deque)
        for b_idx, b_item in enumerate(base_funcs):
            if b_idx not in matched_base:
                base_by_key[key_fn(b_item)].append(b_idx)
        for h_idx, h_item in enumerate(head_funcs):
            if h_idx in matched_head:
                continue
            bucket = base_by_key.get(key_fn(h_item))
            if bucket:
                b_idx = bucket.popleft()
                matched_base.add(b_idx)
                matched_head.add(h_idx)
                pairs.append((base_funcs[b_idx], head_funcs[h_idx]))

    _pair_by_key(lambda item: (item.path, item.qualname))
    _pair_by_key(lambda item: (item.path, item.body_fingerprint))
    _pair_by_key(lambda item: (item.qualname, item.body_fingerprint))
    _pair_by_key(lambda item: item.body_fingerprint)

    unmatched_base = [f for i, f in enumerate(base_funcs) if i not in matched_base]
    unmatched_head = [f for i, f in enumerate(head_funcs) if i not in matched_head]
    return pairs, unmatched_base, unmatched_head


def _excess_skip_sites(
    base_sites: tuple[SkipXfailSite, ...],
    head_sites: tuple[SkipXfailSite, ...],
) -> list[SkipXfailSite]:
    base_counts = Counter((s.kind, s.label) for s in base_sites)
    excess: list[SkipXfailSite] = []
    for site in head_sites:
        key = (site.kind, site.label)
        if base_counts[key] > 0:
            base_counts[key] -= 1
        else:
            excess.append(site)
    return excess


def _excess_swallow_sites(
    base_sites: tuple[SwallowHandlerSite, ...],
    head_sites: tuple[SwallowHandlerSite, ...],
) -> list[SwallowHandlerSite]:
    base_counts = Counter(s.label for s in base_sites)
    excess: list[SwallowHandlerSite] = []
    for site in head_sites:
        if base_counts[site.label] > 0:
            base_counts[site.label] -= 1
        else:
            excess.append(site)
    return excess


def _excess_broad_raises_sites(
    base_sites: tuple[BroadRaisesSite, ...],
    head_sites: tuple[BroadRaisesSite, ...],
) -> list[BroadRaisesSite]:
    base_counts = Counter(s.label for s in base_sites)
    excess: list[BroadRaisesSite] = []
    for site in head_sites:
        if base_counts[site.label] > 0:
            base_counts[site.label] -= 1
        else:
            excess.append(site)
    return excess


def check_integrity(
    base_facts: Sequence[SuiteFileFacts],
    head_facts: Sequence[SuiteFileFacts],
) -> tuple[Finding, ...]:
    """Compare merge-base and HEAD test integrity facts and emit warning findings."""
    findings: list[Finding] = []

    unparseable_head_paths = {f.path for f in head_facts if f.parse_failed}
    for path in sorted(unparseable_head_paths):
        findings.append(
            Finding(
                rule_id="test-integrity-skipped",
                severity="warning",
                message=(
                    f"Test integrity checks skipped for '{path}': "
                    "file could not be parsed in HEAD."
                ),
                path=path,
                line=None,
                related=(),
            )
        )

    # Exclude base tests belonging to test files that failed to parse in HEAD so
    # they are never falsely reported as deleted.
    base_funcs = sorted(
        (
            fn
            for file_facts in base_facts
            if not file_facts.parse_failed and file_facts.path not in unparseable_head_paths
            for fn in file_facts.functions
        ),
        key=lambda item: (item.path, item.def_line, item.qualname),
    )
    head_funcs = sorted(
        (
            fn
            for file_facts in head_facts
            if not file_facts.parse_failed
            for fn in file_facts.functions
        ),
        key=lambda item: (item.path, item.def_line, item.qualname),
    )

    matched_pairs, deleted_funcs, added_funcs = _match_functions(base_funcs, head_funcs)

    for fn in deleted_funcs:
        findings.append(
            Finding(
                rule_id="test-deleted",
                severity="warning",
                message=f"Test '{fn.qualname}' deleted relative to merge-base.",
                path=fn.path,
                line=fn.def_line,
                related=(),
            )
        )

    for base_fn, head_fn in matched_pairs:
        if head_fn.assertion_count < base_fn.assertion_count:
            findings.append(
                Finding(
                    rule_id="test-fewer-assertions",
                    severity="warning",
                    message=(
                        f"Test '{head_fn.qualname}' has fewer assertions than merge-base "
                        f"({base_fn.assertion_count} -> {head_fn.assertion_count})."
                    ),
                    path=head_fn.path,
                    line=head_fn.def_line,
                    related=(),
                )
            )
        for site in _excess_skip_sites(base_fn.skip_xfail_sites, head_fn.skip_xfail_sites):
            findings.append(
                Finding(
                    rule_id="test-skip-or-xfail-added",
                    severity="warning",
                    message=(
                        f"Newly added {site.kind} ({site.label}) in test '{head_fn.qualname}'."
                    ),
                    path=head_fn.path,
                    line=site.line,
                    related=(),
                )
            )
        for site in _excess_swallow_sites(base_fn.swallow_handlers, head_fn.swallow_handlers):
            findings.append(
                Finding(
                    rule_id="test-swallowed-exception",
                    severity="warning",
                    message=(
                        f"Newly added exception handler ({site.label}) swallows errors "
                        f"in test '{head_fn.qualname}'."
                    ),
                    path=head_fn.path,
                    line=site.line,
                    related=(),
                )
            )
        for site in _excess_broad_raises_sites(
            base_fn.broad_raises_sites, head_fn.broad_raises_sites
        ):
            findings.append(
                Finding(
                    rule_id="test-broad-pytest-raises",
                    severity="warning",
                    message=(
                        f"Broadened {site.label} in existing test '{head_fn.qualname}'."
                    ),
                    path=head_fn.path,
                    line=site.line,
                    related=(),
                )
            )

    for head_fn in added_funcs:
        for site in head_fn.skip_xfail_sites:
            findings.append(
                Finding(
                    rule_id="test-skip-or-xfail-added",
                    severity="warning",
                    message=(
                        f"Newly added {site.kind} ({site.label}) in test '{head_fn.qualname}'."
                    ),
                    path=head_fn.path,
                    line=site.line,
                    related=(),
                )
            )
        for site in head_fn.swallow_handlers:
            findings.append(
                Finding(
                    rule_id="test-swallowed-exception",
                    severity="warning",
                    message=(
                        f"Newly added exception handler ({site.label}) swallows errors "
                        f"in test '{head_fn.qualname}'."
                    ),
                    path=head_fn.path,
                    line=site.line,
                    related=(),
                )
            )

    # Class-level skip/xfail markers.
    base_classes: dict[tuple[str, str], SuiteClassFacts] = {
        (cls.path, cls.qualname): cls
        for file_facts in base_facts
        if not file_facts.parse_failed
        for cls in file_facts.classes
    }
    for file_facts in head_facts:
        if file_facts.parse_failed:
            continue
        for cls in file_facts.classes:
            prev = base_classes.get((cls.path, cls.qualname))
            prev_sites = prev.skip_xfail_sites if prev is not None else ()
            for site in _excess_skip_sites(prev_sites, cls.skip_xfail_sites):
                findings.append(
                    Finding(
                        rule_id="test-skip-or-xfail-added",
                        severity="warning",
                        message=(
                            f"Newly added {site.kind} ({site.label}) on class '{cls.qualname}'."
                        ),
                        path=cls.path,
                        line=site.line,
                        related=(),
                    )
                )

    # Module-level pytestmark skip/xfail.
    base_mod_skips: dict[str, tuple[SkipXfailSite, ...]] = {
        file_facts.path: file_facts.module_skip_xfail
        for file_facts in base_facts
        if not file_facts.parse_failed
    }
    for file_facts in head_facts:
        if file_facts.parse_failed:
            continue
        prev_sites = base_mod_skips.get(file_facts.path, ())
        for site in _excess_skip_sites(prev_sites, file_facts.module_skip_xfail):
            findings.append(
                Finding(
                    rule_id="test-skip-or-xfail-added",
                    severity="warning",
                    message=(
                        f"Newly added module-level {site.kind} ({site.label}) "
                        f"in '{file_facts.path}'."
                    ),
                    path=file_facts.path,
                    line=site.line,
                    related=(),
                )
            )

    return tuple(findings)


def check_pytest_configs(
    base_configs: Sequence[PytestConfigFacts],
    head_configs: Sequence[PytestConfigFacts],
) -> tuple[Finding, ...]:
    """Emit warnings when pytest config or conftest.py collection settings change."""
    base_by_path = {cfg.path: cfg for cfg in base_configs}
    head_by_path = {cfg.path: cfg for cfg in head_configs}
    findings: list[Finding] = []

    for path in sorted(set(base_by_path) | set(head_by_path)):
        base_cfg = base_by_path.get(path)
        head_cfg = head_by_path.get(path)
        if head_cfg is not None and head_cfg.parse_failed:
            findings.append(
                Finding(
                    rule_id="test-config-changed",
                    severity="warning",
                    message=(
                        f"Collection-affecting pytest config '{path}' changed "
                        "and could not be parsed in HEAD."
                    ),
                    path=path,
                    line=1,
                    related=(),
                )
            )
            continue

        base_entries = dict(base_cfg.entries) if (base_cfg and not base_cfg.parse_failed) else {}
        head_entries = dict(head_cfg.entries) if head_cfg else {}
        changed_keys = sorted(
            key
            for key in (set(base_entries) | set(head_entries))
            if base_entries.get(key) != head_entries.get(key)
        )
        if not changed_keys:
            continue

        head_lines = dict(head_cfg.line_by_key) if head_cfg else {}
        first_line = min(
            (head_lines[key] for key in changed_keys if key in head_lines),
            default=1,
        )
        shown = ", ".join(changed_keys[:6])
        if len(changed_keys) > 6:
            shown = f"{shown}, ..."
        findings.append(
            Finding(
                rule_id="test-config-changed",
                severity="warning",
                message=(
                    f"Collection-affecting pytest config changed in '{path}' ({shown})."
                ),
                path=path,
                line=first_line,
                related=(),
            )
        )

    return tuple(findings)
