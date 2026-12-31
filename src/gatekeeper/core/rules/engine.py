"""Deterministic architecture rule evaluator (`forbidden_import`, `circular_dependency`, `duplicate_helper`).

Limitations:
- ``forbidden_import`` evaluates direct import edges only and does not flag
  transitive layer violations through intermediate layers.
- ``duplicate_helper`` compares normalized ASTs deterministically (Phase 2A);
  ``similarity_threshold`` applies to the later embedding stage and is unused
  here. Identically named globals or imports from different modules compare as
  equal, so such matches can be false positives.
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict, deque
from collections.abc import Callable, Iterable, Sequence
from typing import NamedTuple

import networkx as nx

from gatekeeper.core.config import (
    ArchitectureConfig,
    CircularDependencyRule,
    DuplicateHelperRule,
    ForbiddenImportRule,
    layer_of,
)
from gatekeeper.core.graph import ImportEdge, ResolutionResult, UnresolvedImport, UnresolvedReason
from gatekeeper.core.language_profiles import get_language_profile
from gatekeeper.core.rules._matching import excess_multiset, pair_by_priority
from gatekeeper.core.rules.models import EvaluationResult, Finding
from gatekeeper.parsers import ParsedFile, SuppressionDirective
from gatekeeper.parsers.suppressions import SUPPRESSION_FORMAT_HINT

MIN_DUPLICATE_STATEMENTS = 3
MIN_DUPLICATE_BODY_NODES = 12
SUPPRESSION_ADDED_RULE_ID = "gatekeeper-ignore-added"
SUPPRESSION_INVALID_RULE_ID = "gatekeeper-ignore-invalid"
_SUPPRESSION_RULE_IDS = frozenset({SUPPRESSION_ADDED_RULE_ID, SUPPRESSION_INVALID_RULE_ID})


def _suppression_finding(path: str, directive: SuppressionDirective) -> Finding:
    if directive.is_valid:
        assert directive.rule_id is not None and directive.reason is not None
        return Finding(
            rule_id=SUPPRESSION_ADDED_RULE_ID,
            severity="warning",
            message=(
                f"Inline suppression for '{directive.rule_id}' requires human approval: "
                f"{directive.reason} (reporting only; does not suppress findings)"
            ),
            path=path,
            line=directive.line,
            related=(directive.rule_id,),
        )
    hint_suffix = "" if directive.error == SUPPRESSION_FORMAT_HINT else f" ({SUPPRESSION_FORMAT_HINT})"
    return Finding(
        rule_id=SUPPRESSION_INVALID_RULE_ID,
        severity="warning",
        message=(
            f"Malformed gatekeeper-ignore comment ({directive.error}): "
            f"{directive.raw!r}{hint_suffix}; requires human review"
        ),
        path=path,
        line=directive.line,
        related=(),
    )


def _suppression_diff_key(entry: tuple[str, SuppressionDirective]) -> tuple[str, ...]:
    path, directive = entry
    if directive.is_valid:
        assert directive.rule_id is not None and directive.reason is not None
        return ("valid", path, directive.rule_id, directive.reason)
    return ("invalid", path, " ".join(directive.raw.split()))


class _IndexedFunction(NamedTuple):
    path: str
    qualname: str
    def_line: int
    fingerprint: str


def _is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__") and len(name) > 4


def _collect_eligible_functions(
    files: Sequence[ParsedFile],
) -> dict[str, list[_IndexedFunction]]:
    """Group non-dunder, non-trivial function fingerprints by hash, deterministically sorted."""
    groups: dict[str, list[_IndexedFunction]] = defaultdict(list)
    for pf in files:
        for fp in pf.function_fingerprints:
            if _is_dunder(fp.name):
                continue
            if (
                fp.statement_count < MIN_DUPLICATE_STATEMENTS
                or fp.body_node_count < MIN_DUPLICATE_BODY_NODES
            ):
                continue
            groups[fp.fingerprint].append(
                _IndexedFunction(
                    path=pf.path,
                    qualname=fp.qualname,
                    def_line=fp.def_line,
                    fingerprint=fp.fingerprint,
                )
            )
    for entries in groups.values():
        entries.sort(key=lambda item: (item.path, item.def_line, item.qualname))
    return groups


def _duplicate_finding(
    rule: DuplicateHelperRule,
    copy: _IndexedFunction,
    canonical: _IndexedFunction,
) -> Finding:
    return Finding(
        rule_id=rule.id,
        severity="warning",
        message=(
            f"Structurally identical to '{canonical.qualname}' at "
            f"{canonical.path}:{canonical.def_line} "
            "(deterministic AST match; similarity_threshold is unused here)"
        ),
        path=copy.path,
        line=copy.def_line,
        related=(canonical.path,),
    )


def _function_end_lines(files: Sequence[ParsedFile]) -> dict[tuple[str, str, int], int]:
    """Map `(path, qualname, def_line)` to `end_line` for function definitions."""
    end_lines: dict[tuple[str, str, int], int] = {}
    for pf in files:
        for defn in pf.definitions:
            if defn.kind == "function":
                end_lines[(pf.path, defn.qualname, defn.def_line)] = defn.end_line
    return end_lines


def _suppress_nested_copies(
    candidates: Sequence[tuple[_IndexedFunction, _IndexedFunction]],
    end_lines: dict[tuple[str, str, int], int],
) -> list[tuple[_IndexedFunction, _IndexedFunction]]:
    """Drop reported copies nested inside another reported outer function copy."""
    outer_by_path: dict[str, list[tuple[str, int, int | None]]] = defaultdict(list)
    for copy, _ in candidates:
        outer_end = end_lines.get((copy.path, copy.qualname, copy.def_line))
        outer_by_path[copy.path].append((copy.qualname, copy.def_line, outer_end))

    kept: list[tuple[_IndexedFunction, _IndexedFunction]] = []
    for copy, canonical in candidates:
        nested_inside_reported = False
        for outer_qual, outer_def_line, outer_end in outer_by_path[copy.path]:
            if outer_qual == copy.qualname and outer_def_line == copy.def_line:
                continue
            if not copy.qualname.startswith(f"{outer_qual}.<locals>."):
                continue
            if outer_end is None or (outer_def_line < copy.def_line <= outer_end):
                nested_inside_reported = True
                break
        if not nested_inside_reported:
            kept.append((copy, canonical))
    return kept


def _evaluate_duplicate_helpers(
    rules: list[DuplicateHelperRule],
    files: tuple[ParsedFile, ...],
) -> list[Finding]:
    """Flag structurally identical functions across `files` as warnings."""
    groups = _collect_eligible_functions(files)
    candidates: list[tuple[_IndexedFunction, _IndexedFunction]] = []
    for entries in groups.values():
        if len(entries) < 2:
            continue
        canonical = entries[0]
        for copy in entries[1:]:
            candidates.append((copy, canonical))

    filtered = _suppress_nested_copies(candidates, _function_end_lines(files))
    findings: list[Finding] = []
    for copy, canonical in filtered:
        for rule in rules:
            findings.append(_duplicate_finding(rule, copy, canonical))
    return findings


def _match_base_to_head(
    base_group: list[_IndexedFunction],
    head_group: list[_IndexedFunction],
) -> tuple[list[int], list[int]]:
    """Match base functions 1-to-1 to head functions in the same fingerprint group.

    Returns `(matched_head_indices, unmatched_head_indices)`, both sorted.
    Priority:
      1. Exact `(path, qualname)`
      2. Same `path` (renamed in place)
      3. Same `qualname` (moved across files)
      4. Remaining 1-to-1 (moved and renamed across files)
    """
    pairs, _, unmatched_indices = pair_by_priority(
        base_group,
        head_group,
        (
            lambda item: (item.path, item.qualname),
            lambda item: item.path,
            lambda item: item.qualname,
        ),
        pair_remaining=True,
    )
    matched_indices = sorted(h_idx for _, h_idx in pairs)
    return matched_indices, unmatched_indices


def evaluate(
    config: ArchitectureConfig,
    files: Iterable[ParsedFile],
    resolution: ResolutionResult,
) -> EvaluationResult:
    """Evaluate configured rules and built-in checks against parsed files and edges.

    Notes:
    - ``forbidden_import`` checks direct ``resolution.edges`` only (including
      ``type_checking_only`` and ``function_local`` edges); transitive paths
      across intermediate layers are not detected.
    - ``circular_dependency`` checks strongly connected components of size > 1,
      ignoring ``type_checking_only`` and ``function_local`` edges.
    - ``duplicate_helper`` flags structurally identical non-dunder, non-trivial
      functions via normalized AST fingerprinting (always ``warning``;
      ``similarity_threshold`` is unused here).
    """
    parsed_files = tuple(files)
    findings: list[Finding] = []

    forbidden_rules = [r for r in config.rules if isinstance(r, ForbiddenImportRule)]
    circular_rules = [r for r in config.rules if isinstance(r, CircularDependencyRule)]
    duplicate_rules = [r for r in config.rules if isinstance(r, DuplicateHelperRule)]

    if forbidden_rules:
        findings.extend(_evaluate_forbidden_imports(config, forbidden_rules, resolution.edges))

    if circular_rules:
        findings.extend(_evaluate_circular_dependencies(circular_rules, resolution.edges))

    if duplicate_rules and get_language_profile(config.language).supports_duplicate_helper:
        findings.extend(_evaluate_duplicate_helpers(duplicate_rules, parsed_files))

    findings.extend(_collect_builtin_findings(parsed_files, resolution))

    sorted_findings = tuple(sorted(findings, key=_finding_sort_key))
    passed = not any(finding.severity == "blocking" for finding in sorted_findings)
    return EvaluationResult(findings=sorted_findings, passed=passed)


def _finding_sort_key(
    finding: Finding,
) -> tuple[str, str, str, bool, int, tuple[str, ...], str]:
    """Sort key covering every Finding field, safely handling ``line=None``."""
    return (
        finding.rule_id,
        finding.severity,
        finding.path,
        finding.line is None,
        finding.line if finding.line is not None else 0,
        finding.related,
        finding.message,
    )


def _evaluate_forbidden_imports(
    config: ArchitectureConfig,
    rules: list[ForbiddenImportRule],
    edges: tuple[ImportEdge, ...],
) -> list[Finding]:
    """Evaluate direct edges against configured `forbidden_import` rules."""
    layer_cache: dict[str, str | None] = {}

    def _cached_layer(path: str) -> str | None:
        if path not in layer_cache:
            layer_cache[path] = layer_of(path, config)
        return layer_cache[path]

    findings: list[Finding] = []
    for edge in edges:
        src_layer = _cached_layer(edge.source)
        tgt_layer = _cached_layer(edge.target)
        for rule in rules:
            if src_layer == rule.from_layer and tgt_layer in rule.forbid_import:
                findings.append(
                    Finding(
                        rule_id=rule.id,
                        severity=rule.severity,
                        message=(
                            f"Forbidden direct import from layer {src_layer!r} "
                            f"to layer {tgt_layer!r}: {edge.source} -> {edge.target}"
                        ),
                        path=edge.source,
                        line=edge.line,
                        related=(edge.target,),
                    )
                )
    return findings


def _build_cycle_graph(
    edges: tuple[ImportEdge, ...],
) -> tuple[nx.DiGraph, dict[tuple[str, str], ImportEdge]]:
    """Build a directed graph of non-exempt edges with earliest edge lookup."""
    graph = nx.DiGraph()
    edge_lookup: dict[tuple[str, str], ImportEdge] = {}

    for edge in edges:
        if edge.type_checking_only or edge.function_local:
            continue
        pair = (edge.source, edge.target)
        if pair not in edge_lookup:
            edge_lookup[pair] = edge
            graph.add_edge(edge.source, edge.target)
    return graph, edge_lookup


def _cycle_edges_in_graph(graph: nx.DiGraph) -> set[tuple[str, str]]:
    """Return every directed edge whose endpoints lie in the same SCC of size > 1."""
    cycle_edges: set[tuple[str, str]] = set()
    for comp in nx.strongly_connected_components(graph):
        if len(comp) <= 1:
            continue
        for u in comp:
            for v in graph.successors(u):
                if v in comp:
                    cycle_edges.add((u, v))
    return cycle_edges


def _evaluate_circular_dependencies(
    rules: list[CircularDependencyRule],
    edges: tuple[ImportEdge, ...],
) -> list[Finding]:
    """Find SCC cycles (ignoring type_checking_only and function_local edges)."""
    graph, edge_lookup = _build_cycle_graph(edges)
    components = [
        sorted(comp)
        for comp in nx.strongly_connected_components(graph)
        if len(comp) > 1
    ]
    components.sort()

    findings: list[Finding] = []
    for comp_nodes in components:
        cycle_path = _find_shortest_cycle(graph, comp_nodes)
        first_edge = edge_lookup[(cycle_path[0], cycle_path[1])]
        cycle_desc = " -> ".join(cycle_path)
        for rule in rules:
            findings.append(
                Finding(
                    rule_id=rule.id,
                    severity=rule.severity,
                    message=(
                        f"Circular dependency involving {len(comp_nodes)} files: {cycle_desc}"
                    ),
                    path=first_edge.source,
                    line=first_edge.line,
                    related=cycle_path,
                )
            )
    return findings


def _find_shortest_cycle(graph: nx.DiGraph, comp_nodes: list[str]) -> tuple[str, ...]:
    """Deterministically find one simple cycle starting at `comp_nodes[0]`."""
    comp_set = set(comp_nodes)
    start = comp_nodes[0]
    parent: dict[str, str] = {}
    queue: deque[str] = deque()

    for neighbor in sorted(graph.successors(start)):
        if neighbor in comp_set:
            if neighbor == start:
                return (start, start)
            parent[neighbor] = start
            queue.append(neighbor)

    while queue:
        current = queue.popleft()
        for neighbor in sorted(graph.successors(current)):
            if neighbor not in comp_set:
                continue
            if neighbor == start:
                path: list[str] = [start]
                node = current
                while True:
                    path.append(node)
                    if node == start:
                        break
                    node = parent[node]
                path.reverse()
                return tuple(path)
            if neighbor not in parent:
                parent[neighbor] = current
                queue.append(neighbor)

    raise RuntimeError(f"Expected cycle within strongly connected component: {comp_nodes!r}")


def _find_cycle_through_edge(
    graph: nx.DiGraph,
    comp_set: set[str],
    seed_edge: tuple[str, str],
) -> tuple[str, ...]:
    """Find a shortest simple cycle within `comp_set` whose first edge is `seed_edge`."""
    start_u, next_v = seed_edge
    if next_v == start_u:
        return (start_u, start_u)

    parent: dict[str, str] = {}
    queue: deque[str] = deque([next_v])
    while queue:
        current = queue.popleft()
        for neighbor in sorted(graph.successors(current)):
            if neighbor not in comp_set:
                continue
            if neighbor == start_u:
                tail: list[str] = [start_u]
                node = current
                while True:
                    tail.append(node)
                    if node == next_v:
                        break
                    node = parent[node]
                tail.reverse()
                return (start_u, *tail)
            if neighbor not in parent and neighbor != next_v:
                parent[neighbor] = current
                queue.append(neighbor)

    raise RuntimeError(f"Expected cycle through edge {seed_edge!r} within SCC {comp_set!r}")


def diff_evaluations(
    config: ArchitectureConfig,
    base_files: Iterable[ParsedFile],
    base_resolution: ResolutionResult,
    base_evaluation: EvaluationResult,
    head_files: Iterable[ParsedFile],
    head_resolution: ResolutionResult,
    head_evaluation: EvaluationResult,
    extra_findings: Sequence[Finding] = (),
) -> tuple[EvaluationResult, int]:
    """Filter `head_evaluation` to findings newly introduced relative to `merge-base`.

    Returns `(introduced_evaluation, hidden_preexisting_count)`.
    """
    base_files_t = tuple(base_files)
    head_files_t = tuple(head_files)
    base_hashes = {pf.path: pf.content_hash for pf in base_files_t}
    changed_content_paths = {
        pf.path for pf in head_files_t if base_hashes.get(pf.path) != pf.content_hash
    }

    circular_rules = [r for r in config.rules if isinstance(r, CircularDependencyRule)]
    circular_rule_ids = {r.id for r in circular_rules}
    duplicate_rules = [r for r in config.rules if isinstance(r, DuplicateHelperRule)]
    duplicate_rule_ids = {r.id for r in duplicate_rules}
    special_rule_ids = circular_rule_ids | duplicate_rule_ids | _SUPPRESSION_RULE_IDS

    def _non_cycle_key(f: Finding) -> tuple[str, str, str, tuple[str, ...], str]:
        return (f.rule_id, f.severity, f.path, f.related, f.message)

    base_non_cycle_counts = Counter(
        _non_cycle_key(f)
        for f in base_evaluation.findings
        if f.rule_id not in special_rule_ids
    )

    new_findings: list[Finding] = list(extra_findings)
    hidden_count = 0

    for finding in head_evaluation.findings:
        if finding.rule_id in special_rule_ids:
            continue
        if finding.rule_id == "syntax-error" and finding.path in changed_content_paths:
            # A syntax error in any file modified since base is never hidden.
            new_findings.append(finding)
            continue

        key = _non_cycle_key(finding)
        if base_non_cycle_counts[key] > 0:
            base_non_cycle_counts[key] -= 1
            hidden_count += 1
        else:
            new_findings.append(finding)

    # Evaluate cycles edge-by-edge so moved-line existing cycles hide while grown cycles report.
    if circular_rules:
        base_graph, _ = _build_cycle_graph(base_resolution.edges)
        base_cycle_edges = _cycle_edges_in_graph(base_graph)

        head_graph, head_edge_lookup = _build_cycle_graph(head_resolution.edges)
        head_components = sorted(
            [sorted(c) for c in nx.strongly_connected_components(head_graph) if len(c) > 1]
        )

        for comp_nodes in head_components:
            comp_set = set(comp_nodes)
            scc_edges = sorted(
                (u, v)
                for u in comp_nodes
                for v in head_graph.successors(u)
                if v in comp_set
            )
            new_scc_edges = [e for e in scc_edges if e not in base_cycle_edges]
            if not new_scc_edges:
                hidden_count += len(circular_rules)
                continue

            seed_edge = new_scc_edges[0]
            cycle_path = _find_cycle_through_edge(head_graph, comp_set, seed_edge)
            first_edge = head_edge_lookup[seed_edge]
            cycle_desc = " -> ".join(cycle_path)
            for rule in circular_rules:
                new_findings.append(
                    Finding(
                        rule_id=rule.id,
                        severity=rule.severity,
                        message=(
                            f"Circular dependency involving {len(comp_nodes)} files: {cycle_desc}"
                        ),
                        path=first_edge.source,
                        line=first_edge.line,
                        related=cycle_path,
                    )
                )

    # Evaluate duplicate helpers by fingerprint multiset so moved/shifted copies hide.
    if duplicate_rules and get_language_profile(config.language).supports_duplicate_helper:
        base_groups = _collect_eligible_functions(base_files_t)
        head_groups = _collect_eligible_functions(head_files_t)
        candidates: list[tuple[_IndexedFunction, _IndexedFunction]] = []
        for fp_hash, head_group in head_groups.items():
            if len(head_group) < 2:
                continue
            base_group = base_groups.get(fp_hash, [])
            matched_indices, unmatched_indices = _match_base_to_head(base_group, head_group)
            if matched_indices:
                canonical = head_group[matched_indices[0]]
                new_copies = [head_group[i] for i in unmatched_indices]
            else:
                canonical = head_group[0]
                new_copies = head_group[1:]

            hidden_for_group = max(0, len(head_group) - 1) - len(new_copies)
            hidden_count += hidden_for_group * len(duplicate_rules)
            for copy in new_copies:
                candidates.append((copy, canonical))

        filtered = _suppress_nested_copies(candidates, _function_end_lines(head_files_t))
        for copy, canonical in filtered:
            for rule in duplicate_rules:
                new_findings.append(_duplicate_finding(rule, copy, canonical))

    # Match inline suppression directives by multiset so pure line moves and deletions hide.
    base_suppressions = [
        (pf.path, directive) for pf in base_files_t for directive in pf.suppressions
    ]
    head_suppressions = [
        (pf.path, directive) for pf in head_files_t for directive in pf.suppressions
    ]
    new_suppressions = excess_multiset(
        base_suppressions,
        head_suppressions,
        _suppression_diff_key,
    )
    hidden_count += len(head_suppressions) - len(new_suppressions)
    for path, directive in new_suppressions:
        new_findings.append(_suppression_finding(path, directive))

    sorted_findings = tuple(sorted(new_findings, key=_finding_sort_key))
    passed = not any(f.severity == "blocking" for f in sorted_findings)
    return EvaluationResult(findings=sorted_findings, passed=passed), hidden_count


_UnresolvedHandler = Callable[[UnresolvedImport], Finding]


def _default_unresolved_finding(item: UnresolvedImport) -> Finding:
    return Finding(
        rule_id="unresolved-import",
        severity="warning",
        message=f"Unresolved import '{item.requested}' ({item.reason})",
        path=item.source,
        line=item.line,
        related=(item.requested,),
    )


def _excluded_import_finding(item: UnresolvedImport) -> Finding:
    target_desc = item.target_path or item.requested
    return Finding(
        rule_id="excluded-import",
        severity="blocking",
        message=f"Import '{item.requested}' targets excluded file '{target_desc}'",
        path=item.source,
        line=item.line,
        related=(item.target_path,) if item.target_path else (),
    )


def _missing_source_root_finding(item: UnresolvedImport) -> Finding:
    suggested = item.suggested_source_root or ""
    return Finding(
        rule_id="possible-missing-source-root",
        severity="blocking",
        message=(
            f"Import '{item.requested}' resolved to no file, but matches "
            f"a repository module under '{suggested}'; consider adding "
            f"'{suggested}' to source_roots"
        ),
        path=item.source,
        line=item.line,
        related=(suggested,) if suggested else (),
    )


def _tsconfig_error_finding(item: UnresolvedImport) -> Finding:
    detail = item.detail or "could not be understood"
    return Finding(
        rule_id="tsconfig-error",
        severity="blocking",
        message=f"Invalid or unsupported tsconfig '{item.requested}': {detail}",
        path=item.requested,
        line=1,
        related=(),
    )


def _alias_config_error_finding(item: UnresolvedImport) -> Finding:
    return Finding(
        rule_id="alias-config-error",
        severity="blocking",
        message=(
            f"Unresolved local or alias import '{item.requested}' "
            "(alias config could not be understood)"
        ),
        path=item.source,
        line=item.line,
        related=(item.requested,),
    )


def _possible_missing_alias_finding(item: UnresolvedImport) -> Finding:
    target_desc = item.target_path or item.requested
    return Finding(
        rule_id="possible-missing-alias",
        severity="blocking",
        message=(
            f"Unresolved bare/alias import '{item.requested}' matches "
            f"repository code path '{target_desc}' (missing alias config?)"
        ),
        path=item.source,
        line=item.line,
        related=(item.target_path,) if item.target_path else (item.requested,),
    )


def _unchecked_extension_finding(item: UnresolvedImport) -> Finding:
    target_desc = item.target_path or item.requested
    return Finding(
        rule_id="unresolved-import",
        severity="warning",
        message=(
            f"Import '{item.requested}' targets unchecked file "
            f"'{target_desc}' (unchecked_extension)"
        ),
        path=item.source,
        line=item.line,
        related=(item.target_path,) if item.target_path else (item.requested,),
    )


def _workspace_package_finding(item: UnresolvedImport) -> Finding:
    extra = f" - {item.detail}" if item.detail else ""
    return Finding(
        rule_id="unresolved-import",
        severity="warning",
        message=(
            f"Unresolved workspace package import '{item.requested}' "
            f"({item.reason}){extra}"
        ),
        path=item.source,
        line=item.line,
        related=(item.requested,),
    )


_UNRESOLVED_HANDLERS: dict[UnresolvedReason, _UnresolvedHandler] = {
    "alias_config_error": _alias_config_error_finding,
    "ambiguous_module": _default_unresolved_finding,
    "excluded_import": _excluded_import_finding,
    "missing_module": _default_unresolved_finding,
    "outside_source_roots": _default_unresolved_finding,
    "possible_missing_alias": _possible_missing_alias_finding,
    "possible_missing_source_root": _missing_source_root_finding,
    "relative_above_root": _default_unresolved_finding,
    "tsconfig_error": _tsconfig_error_finding,
    "unchecked_extension": _unchecked_extension_finding,
    "undeclared_dependency": _default_unresolved_finding,
    "unresolved_subpath_import": _default_unresolved_finding,
    "workspace_package_unresolved": _workspace_package_finding,
}


def _collect_builtin_findings(
    files: tuple[ParsedFile, ...],
    resolution: ResolutionResult,
) -> list[Finding]:
    """Collect built-in syntax error, unresolved import, and dynamic import findings."""
    findings: list[Finding] = []
    py_version = f"{sys.version_info.major}.{sys.version_info.minor}"

    seen_tsconfig_errors: set[tuple[str, str]] = set()

    for pf in files:
        if pf.has_syntax_errors:
            line = pf.error_lines[0] if pf.error_lines else None
            if pf.language == "python":
                checker_label = f"Python {py_version}"
            else:
                checker_label = f"tree-sitter {pf.language}"
            findings.append(
                Finding(
                    rule_id="syntax-error",
                    severity="blocking",
                    message=(
                        f"Syntax error detected in {pf.path} "
                        f"(checked with {checker_label})"
                    ),
                    path=pf.path,
                    line=line,
                    related=(),
                )
            )

        for dyn in pf.dynamic_imports:
            target_info = f" ({dyn.target})" if dyn.target is not None else ""
            findings.append(
                Finding(
                    rule_id="dynamic-import",
                    severity="warning",
                    message=f"Dynamic import via {dyn.callee}{target_info}",
                    path=pf.path,
                    line=dyn.line,
                    related=(dyn.target,) if dyn.target is not None else (),
                )
            )

        for directive in pf.suppressions:
            findings.append(_suppression_finding(pf.path, directive))

    for item in resolution.unresolved:
        if item.reason == "tsconfig_error":
            detail = item.detail or "could not be understood"
            dedupe_key = (item.requested, detail)
            if dedupe_key in seen_tsconfig_errors:
                continue
            seen_tsconfig_errors.add(dedupe_key)
        findings.append(_UNRESOLVED_HANDLERS[item.reason](item))

    return findings
