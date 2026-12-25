"""Advisory file-level blast radius computed from resolved import edges.

Limitations:
- Dynamic imports and re-exports are not traced, so counts are approximate.
- ``__init__.py`` files are undercounted because ``import a.b.c`` creates no
  edge to intermediate parent packages.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Literal

import networkx as nx

from gatekeeper.core.graph.models import FileBlastRadius, ImportEdge


def _build_dependency_graph(edges: Iterable[ImportEdge]) -> nx.DiGraph:
    """Build directed graph `source -> target` excluding `type_checking_only` edges."""
    graph = nx.DiGraph()
    for edge in edges:
        if edge.type_checking_only:
            continue
        graph.add_edge(edge.source, edge.target)
    return graph


def compute_blast_radius(
    changed_files: Iterable[tuple[str, Literal["added", "modified", "deleted"]]],
    head_edges: Iterable[ImportEdge],
    base_edges: Iterable[ImportEdge],
) -> tuple[FileBlastRadius, ...]:
    """Compute advisory direct and transitive dependents for changed `.py` files.

    Uses ``head_edges`` for added/modified files and ``base_edges`` for deleted
    files. Excludes ``type_checking_only`` edges while keeping ``function_local``
    edges. Cycles do not loop or count a file as its own dependent.

    Limitations: dynamic imports and re-exports make counts approximate, and
    ``__init__.py`` packages are undercounted because dotted imports like
    ``import a.b.c`` emit no edges to parent packages.
    """
    head_graph = _build_dependency_graph(head_edges)
    base_graph = _build_dependency_graph(base_edges)

    items: list[FileBlastRadius] = []
    for path, change in changed_files:
        graph = base_graph if change == "deleted" else head_graph
        if path in graph:
            direct = len(set(graph.predecessors(path)) - {path})
            transitive = len(nx.ancestors(graph, path) - {path})
        else:
            direct = 0
            transitive = 0

        items.append(
            FileBlastRadius(
                path=path,
                change=change,
                direct_dependents=direct,
                transitive_dependents=transitive,
            )
        )

    items.sort(key=lambda item: (-item.transitive_dependents, item.path))
    return tuple(items)
