"""Unit tests for file-level blast radius calculation."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from gatekeeper.core.graph import FileBlastRadius, ImportEdge, compute_blast_radius


def _edge(
    source: str,
    target: str,
    *,
    type_checking_only: bool = False,
    function_local: bool = False,
) -> ImportEdge:
    return ImportEdge(
        source=source,
        target=target,
        line=1,
        end_line=1,
        type_checking_only=type_checking_only,
        function_local=function_local,
    )


def test_blast_radius_chain_diamond_and_sorting() -> None:
    # Chain: c -> b -> a, plus diamond: d -> x -> leaf and d -> y -> leaf
    head_edges = (
        _edge("c.py", "b.py"),
        _edge("b.py", "a.py"),
        _edge("d.py", "x.py"),
        _edge("d.py", "y.py"),
        _edge("x.py", "leaf.py"),
        _edge("y.py", "leaf.py"),
        _edge("z_tie.py", "x.py"),
        _edge("w_tie.py", "y.py"),
    )
    changed = [
        ("b.py", "modified"),
        ("a.py", "modified"),
        ("leaf.py", "modified"),
        ("y.py", "added"),
        ("x.py", "modified"),
        ("c.py", "modified"),
    ]

    result = compute_blast_radius(changed, head_edges=head_edges, base_edges=())

    # leaf.py: direct={x, y} (2), transitive={x, y, d, z_tie, w_tie} (5)
    # a.py: direct={b} (1), transitive={b, c} (2)
    # x.py: direct={d, z_tie} (2), transitive={d, z_tie} (2)
    # y.py: direct={d, w_tie} (2), transitive={d, w_tie} (2)
    # b.py: direct={c} (1), transitive={c} (1)
    # c.py: 0, 0
    assert result == (
        FileBlastRadius(path="leaf.py", change="modified", direct_dependents=2, transitive_dependents=5),
        FileBlastRadius(path="a.py", change="modified", direct_dependents=1, transitive_dependents=2),
        FileBlastRadius(path="x.py", change="modified", direct_dependents=2, transitive_dependents=2),
        FileBlastRadius(path="y.py", change="added", direct_dependents=2, transitive_dependents=2),
        FileBlastRadius(path="b.py", change="modified", direct_dependents=1, transitive_dependents=1),
        FileBlastRadius(path="c.py", change="modified", direct_dependents=0, transitive_dependents=0),
    )

    with pytest.raises(ValidationError):
        result[0].direct_dependents = 99  # type: ignore[misc]
    with pytest.raises(ValidationError):
        FileBlastRadius(
            path="a.py",
            change="modified",
            direct_dependents=0,
            transitive_dependents=0,
            extra=1,  # type: ignore[call-arg]
        )


def test_blast_radius_cycle_does_not_loop_or_count_self() -> None:
    head_edges = (
        _edge("a.py", "b.py"),
        _edge("b.py", "c.py"),
        _edge("c.py", "a.py"),
        _edge("a.py", "a.py"),
    )
    result = compute_blast_radius([("a.py", "modified")], head_edges=head_edges, base_edges=())

    assert result == (
        FileBlastRadius(
            path="a.py",
            change="modified",
            direct_dependents=1,
            transitive_dependents=2,
        ),
    )


def test_blast_radius_type_checking_only_excluded_and_function_local_included() -> None:
    head_edges = (
        _edge("tc_user.py", "core.py", type_checking_only=True),
        _edge("fn_user.py", "core.py", function_local=True),
        _edge("top_user.py", "fn_user.py"),
    )
    result = compute_blast_radius([("core.py", "modified")], head_edges=head_edges, base_edges=())

    assert result == (
        FileBlastRadius(
            path="core.py",
            change="modified",
            direct_dependents=1,
            transitive_dependents=2,
        ),
    )


def test_blast_radius_deleted_file_uses_base_edges() -> None:
    base_edges = (
        _edge("caller.py", "victim.py"),
        _edge("outer.py", "caller.py"),
    )
    # HEAD removed victim.py and updated caller.py so head_edges has no edges to victim.py.
    result = compute_blast_radius(
        [("victim.py", "deleted")],
        head_edges=(),
        base_edges=base_edges,
    )

    assert result == (
        FileBlastRadius(
            path="victim.py",
            change="deleted",
            direct_dependents=1,
            transitive_dependents=2,
        ),
    )
