"""Deterministic architecture rule evaluator (`forbidden_import`, `circular_dependency`).

Limitation: ``forbidden_import`` evaluates direct import edges only and does not
flag transitive layer violations through intermediate layers. ``duplicate_helper``
rules are skipped in Phase 1D.
"""

from __future__ import annotations

import sys
from collections import deque
from collections.abc import Iterable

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


def _evaluate_circular_dependencies(
    rules: list[CircularDependencyRule],
    edges: tuple[ImportEdge, ...],
) -> list[Finding]:
    """Find SCC cycles (ignoring type_checking_only and function_local edges)."""
    graph = nx.DiGraph()
    edge_lookup: dict[tuple[str, str], ImportEdge] = {}

    for edge in edges:
        if edge.type_checking_only or edge.function_local:
            continue
        pair = (edge.source, edge.target)
        if pair not in edge_lookup:
            edge_lookup[pair] = edge
            graph.add_edge(edge.source, edge.target)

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
        if item.reason == "possible_missing_source_root":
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
