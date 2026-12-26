"""Deterministic architecture rule evaluator (`forbidden_import`, `circular_dependency`).

Limitation: ``forbidden_import`` evaluates direct import edges only and does not
flag transitive layer violations through intermediate layers. ``duplicate_helper``
rules are skipped in Phase 1D.
"""

from __future__ import annotations

import sys
from collections import Counter, deque
from collections.abc import Iterable, Sequence

import networkx as nx

from gatekeeper.core.config import (
    ArchitectureConfig,
    CircularDependencyRule,
    ForbiddenImportRule,
    layer_of,
)
from gatekeeper.core.graph import ImportEdge, ResolutionResult
from gatekeeper.core.rules.models import EvaluationResult, Finding
from gatekeeper.parsers import ParsedFile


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
    - ``duplicate_helper`` rules are skipped in Phase 1D.
    """
    parsed_files = tuple(files)
    findings: list[Finding] = []

    forbidden_rules = [r for r in config.rules if isinstance(r, ForbiddenImportRule)]
    circular_rules = [r for r in config.rules if isinstance(r, CircularDependencyRule)]

    if forbidden_rules:
        findings.extend(_evaluate_forbidden_imports(config, forbidden_rules, resolution.edges))

    if circular_rules:
        findings.extend(_evaluate_circular_dependencies(circular_rules, resolution.edges))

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
    base_hashes = {pf.path: pf.content_hash for pf in base_files}
    changed_content_paths = {
        pf.path for pf in head_files if base_hashes.get(pf.path) != pf.content_hash
    }

    circular_rules = [r for r in config.rules if isinstance(r, CircularDependencyRule)]
    circular_rule_ids = {r.id for r in circular_rules}

    def _non_cycle_key(f: Finding) -> tuple[str, str, str, tuple[str, ...], str]:
        return (f.rule_id, f.severity, f.path, f.related, f.message)

    base_non_cycle_counts = Counter(
        _non_cycle_key(f)
        for f in base_evaluation.findings
        if f.rule_id not in circular_rule_ids
    )

    new_findings: list[Finding] = list(extra_findings)
    hidden_count = 0

    for finding in head_evaluation.findings:
        if finding.rule_id in circular_rule_ids:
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

    sorted_findings = tuple(sorted(new_findings, key=_finding_sort_key))
    passed = not any(f.severity == "blocking" for f in sorted_findings)
    return EvaluationResult(findings=sorted_findings, passed=passed), hidden_count


def _collect_builtin_findings(
    files: tuple[ParsedFile, ...],
    resolution: ResolutionResult,
) -> list[Finding]:
    """Collect built-in syntax error, unresolved import, and dynamic import findings."""
    findings: list[Finding] = []
    py_version = f"{sys.version_info.major}.{sys.version_info.minor}"

    for pf in files:
        if pf.has_syntax_errors:
            line = pf.error_lines[0] if pf.error_lines else None
            findings.append(
                Finding(
                    rule_id="syntax-error",
                    severity="blocking",
                    message=(
                        f"Syntax error detected in {pf.path} "
                        f"(checked with Python {py_version})"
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

    for item in resolution.unresolved:
        if item.reason == "excluded_import":
            target_desc = item.target_path or item.requested
            findings.append(
                Finding(
                    rule_id="excluded-import",
                    severity="blocking",
                    message=(
                        f"Import '{item.requested}' targets excluded file '{target_desc}'"
                    ),
                    path=item.source,
                    line=item.line,
                    related=(item.target_path,) if item.target_path else (),
                )
            )
        elif item.reason == "possible_missing_source_root":
            suggested = item.suggested_source_root or ""
            findings.append(
                Finding(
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
            )
        else:
            findings.append(
                Finding(
                    rule_id="unresolved-import",
                    severity="warning",
                    message=f"Unresolved import '{item.requested}' ({item.reason})",
                    path=item.source,
                    line=item.line,
                    related=(item.requested,),
                )
            )

    return findings
