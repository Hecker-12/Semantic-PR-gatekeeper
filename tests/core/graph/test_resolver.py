"""Unit and fixture tests for the Phase 1B import resolver."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest
from pydantic import ValidationError

from gatekeeper.core.graph import (
    ImportEdge,
    ResolutionResult,
    UnresolvedImport,
    resolve_imports,
)
from gatekeeper.parsers import parse_file, parse_source

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "fixtures" / "sample_repo"


def _pf(rel_path: str, code: str):
    """Build an in-memory ParsedFile without touching the filesystem."""
    return parse_source(code.encode("utf-8"), PurePosixPath(rel_path))


def test_models_are_frozen_and_forbid_extras() -> None:
    edge = ImportEdge(
        source="a.py",
        target="b.py",
        line=1,
        end_line=1,
        type_checking_only=False,
        function_local=False,
    )
    with pytest.raises(ValidationError):
        edge.target = "c.py"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        UnresolvedImport(source="a.py", line=1, requested="x", reason="y", extra=1)  # type: ignore[call-arg]


def test_from_import_submodule_vs_symbol_fallback_and_wildcard() -> None:
    files = [
        _pf("pkg/__init__.py", "VAL = 1\n"),
        _pf("pkg/sub.py", "X = 2\n"),
        _pf("caller.py", "from pkg import sub\nfrom pkg import VAL\nfrom pkg import *\n"),
    ]
    result = resolve_imports(files)

    assert result == ResolutionResult(
        edges=(
            ImportEdge(
                source="caller.py",
                target="pkg/__init__.py",
                line=2,
                end_line=2,
                type_checking_only=False,
                function_local=False,
            ),
            ImportEdge(
                source="caller.py",
                target="pkg/__init__.py",
                line=3,
                end_line=3,
                type_checking_only=False,
                function_local=False,
            ),
            ImportEdge(
                source="caller.py",
                target="pkg/sub.py",
                line=1,
                end_line=1,
                type_checking_only=False,
                function_local=False,
            ),
        ),
        unresolved=(),
    )


def test_dotted_import_targets_leaf_only_without_ancestor_edges() -> None:
    files = [
        _pf("a/__init__.py", ""),
        _pf("a/b/__init__.py", ""),
        _pf("a/b/c.py", "VAL = 1\n"),
        _pf("main.py", "import a.b.c\n"),
    ]
    result = resolve_imports(files)

    assert result.unresolved == ()
    assert result.edges == (
        ImportEdge(
            source="main.py",
            target="a/b/c.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
    )


def test_relative_imports_module_init_and_above_root() -> None:
    files = [
        _pf("x.py", ""),
        _pf("top.py", "from . import x\nfrom .. import x\n"),
        _pf("pkg/__init__.py", "from . import sub\nfrom .. import x\n"),
        _pf("pkg/sub.py", "from . import helper\nfrom .. import pkg_sym\n"),
        _pf("pkg/helper.py", ""),
        _pf(
            "pkg/deep/__init__.py",
            "from . import leaf\nfrom .. import helper\nfrom ... import x\n",
        ),
        _pf("pkg/deep/leaf.py", "from .. import sub\nfrom ... import nope\n"),
    ]
    result = resolve_imports(files)

    assert result.edges == (
        ImportEdge(
            source="pkg/__init__.py",
            target="pkg/sub.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="pkg/deep/__init__.py",
            target="pkg/deep/leaf.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="pkg/deep/__init__.py",
            target="pkg/helper.py",
            line=2,
            end_line=2,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="pkg/deep/leaf.py",
            target="pkg/sub.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="pkg/sub.py",
            target="pkg/helper.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
    )
    assert result.unresolved == (
        UnresolvedImport(source="pkg/__init__.py", line=2, requested="..", reason="relative_above_root"),
        UnresolvedImport(source="pkg/deep/__init__.py", line=3, requested="...", reason="relative_above_root"),
        UnresolvedImport(source="pkg/deep/leaf.py", line=2, requested="...", reason="relative_above_root"),
        UnresolvedImport(source="pkg/sub.py", line=2, requested="..", reason="relative_above_root"),
        UnresolvedImport(source="top.py", line=1, requested=".", reason="relative_above_root"),
        UnresolvedImport(source="top.py", line=2, requested="..", reason="relative_above_root"),
    )


def test_namespace_packages_import_and_from() -> None:
    files = [
        _pf("services/a.py", ""),
        _pf("services/nested/b.py", ""),
        _pf(
            "caller.py",
            (
                "import services\n"
                "from services import a\n"
                "from services import nested\n"
                "from services import missing\n"
            ),
        ),
    ]
    result = resolve_imports(files)

    assert result.edges == (
        ImportEdge(
            source="caller.py",
            target="services/a.py",
            line=2,
            end_line=2,
            type_checking_only=False,
            function_local=False,
        ),
    )
    assert result.unresolved == (
        UnresolvedImport(
            source="caller.py",
            line=4,
            requested="services.missing",
            reason="missing_module",
        ),
    )


def test_package_beats_module_and_duplicate_across_roots_is_ambiguous() -> None:
    files = [
        _pf("root1/mod.py", ""),
        _pf("root1/mod/__init__.py", ""),
        _pf("root1/shared.py", ""),
        _pf("root2/shared.py", ""),
        _pf("root1/caller.py", "import mod\nimport shared\n"),
    ]
    result = resolve_imports(files, source_roots=("root1", "root2"))

    assert result.edges == (
        ImportEdge(
            source="root1/caller.py",
            target="root1/mod/__init__.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="root1/caller.py",
            target="root1/shared.py",
            line=2,
            end_line=2,
            type_checking_only=False,
            function_local=False,
        ),
    )
    assert result.unresolved == (
        UnresolvedImport(
            source="root1/caller.py",
            line=2,
            requested="shared",
            reason="ambiguous_module",
        ),
    )


def test_most_specific_source_root_wins_regardless_of_order() -> None:
    files = [
        _pf("src/app.py", ""),
        _pf("src/sub/deep.py", ""),
        _pf("caller.py", "import app\nimport deep\nimport src.app\n"),
    ]
    # Note "." comes BEFORE "src", which comes BEFORE "src/sub".
    result = resolve_imports(files, source_roots=(".", "src", "src/sub"))

    assert result.edges == (
        ImportEdge(
            source="caller.py",
            target="src/app.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="caller.py",
            target="src/sub/deep.py",
            line=2,
            end_line=2,
            type_checking_only=False,
            function_local=False,
        ),
    )
    # "src.app" is unknown as top-level because src/app.py is owned by "src", not ".".
    assert result.unresolved == ()


def test_source_root_order_breaks_ties_across_distinct_roots() -> None:
    files = [
        _pf("root_a/dup.py", ""),
        _pf("root_b/dup.py", ""),
        _pf("main.py", "import dup\n"),
    ]
    res_b_first = resolve_imports(files, source_roots=("root_b", "root_a"))
    assert res_b_first.edges == (
        ImportEdge(
            source="main.py",
            target="root_b/dup.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
    )
    assert res_b_first.unresolved == (
        UnresolvedImport(
            source="main.py",
            line=1,
            requested="dup",
            reason="ambiguous_module",
        ),
    )


def test_files_outside_source_roots_behavior() -> None:
    files = [
        _pf("src/core.py", "import scripts\nimport helper\n"),
        _pf("scripts/helper.py", "import core\nfrom . import sibling\n"),
        _pf("scripts/sibling.py", ""),
    ]
    result = resolve_imports(files, source_roots=("src",))

    # scripts/helper.py cannot be imported, its absolute import of core resolves,
    # and its relative import fails with outside_source_roots.
    assert result.edges == (
        ImportEdge(
            source="scripts/helper.py",
            target="src/core.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
    )
    assert result.unresolved == (
        UnresolvedImport(
            source="scripts/helper.py",
            line=2,
            requested=".",
            reason="outside_source_roots",
        ),
    )


def test_external_missing_future_self_dynamic_and_flags() -> None:
    files = [
        _pf("pkg/__init__.py", ""),
        _pf(
            "pkg/mod.py",
            (
                "from __future__ import annotations\n"
                "import os, requests\n"
                "from typing import TYPE_CHECKING\n"
                "import pkg.mod\n"
                "import pkg.missing\n"
                "if TYPE_CHECKING:\n"
                "    import target_tc\n"
                "def run():\n"
                "    import target_fn\n"
                "    importlib.import_module('target_dyn')\n"
            ),
        ),
        _pf("target_tc.py", ""),
        _pf("target_fn.py", ""),
        _pf("target_dyn.py", ""),
    ]
    result = resolve_imports(files)

    assert result.edges == (
        ImportEdge(
            source="pkg/mod.py",
            target="target_fn.py",
            line=9,
            end_line=9,
            type_checking_only=False,
            function_local=True,
        ),
        ImportEdge(
            source="pkg/mod.py",
            target="target_tc.py",
            line=7,
            end_line=7,
            type_checking_only=True,
            function_local=False,
        ),
    )
    assert result.unresolved == (
        UnresolvedImport(
            source="pkg/mod.py",
            line=5,
            requested="pkg.missing",
            reason="missing_module",
        ),
    )


def test_deterministic_ordering_independent_of_input_order() -> None:
    files = [
        _pf("z.py", "import a\nimport b.missing\n"),
        _pf("b/ok.py", ""),
        _pf("a.py", "import b.ok\n"),
    ]
    res_forward = resolve_imports(files)
    res_reversed = resolve_imports(reversed(files))
    assert res_forward == res_reversed


def test_sample_repo_exact_resolution() -> None:
    parsed_files = [parse_file(p, FIXTURE_ROOT) for p in FIXTURE_ROOT.rglob("*.py")]
    result = resolve_imports(parsed_files)

    expected_edges = (
        ImportEdge(
            source="routes/bad_checkout.py",
            target="repositories/db.py",
            line=3,
            end_line=3,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="routes/bad_checkout.py",
            target="utils/pricing.py",
            line=4,
            end_line=4,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="routes/orders.py",
            target="services/order_service.py",
            line=3,
            end_line=3,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="routes/orders.py",
            target="utils/pricing.py",
            line=4,
            end_line=4,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="services/a.py",
            target="services/b.py",
            line=3,
            end_line=3,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="services/b.py",
            target="services/a.py",
            line=3,
            end_line=3,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="services/order_service.py",
            target="repositories/db.py",
            line=3,
            end_line=3,
            type_checking_only=False,
            function_local=False,
        ),
        ImportEdge(
            source="services/order_service.py",
            target="utils/pricing.py",
            line=4,
            end_line=4,
            type_checking_only=False,
            function_local=False,
        ),
    )

    assert result == ResolutionResult(edges=expected_edges, unresolved=())


def test_cross_root_relative_import_uses_own_root_only() -> None:
    files = [
        _pf("a/pkg/__init__.py", ""),
        _pf("a/pkg/db.py", ""),
        _pf("b/pkg/__init__.py", ""),
        _pf("b/pkg/db.py", ""),
        _pf("b/pkg/main.py", "from . import db\n"),
    ]
    result = resolve_imports(files, source_roots=("a", "b"))

    assert result.edges == (
        ImportEdge(
            source="b/pkg/main.py",
            target="b/pkg/db.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
    )
    assert result.unresolved == ()


def test_cross_root_relative_missing_does_not_leak_across_roots() -> None:
    files = [
        _pf("a/pkg/__init__.py", ""),
        _pf("a/pkg/db.py", ""),
        _pf("b/pkg/__init__.py", ""),
        _pf("b/pkg/main.py", "from .db import x\n"),
    ]
    result = resolve_imports(files, source_roots=("a", "b"))

    assert result.edges == ()
    assert result.unresolved == (
        UnresolvedImport(
            source="b/pkg/main.py",
            line=1,
            requested="pkg.db",
            reason="missing_module",
        ),
    )


def test_cross_root_absolute_import_prefers_own_root_and_flags_ambiguous() -> None:
    files = [
        _pf("a/pkg/__init__.py", ""),
        _pf("a/pkg/db.py", ""),
        _pf("b/pkg/__init__.py", ""),
        _pf("b/pkg/db.py", ""),
        _pf("b/pkg/main.py", "import pkg.db\n"),
    ]
    result = resolve_imports(files, source_roots=("a", "b"))

    assert result.edges == (
        ImportEdge(
            source="b/pkg/main.py",
            target="b/pkg/db.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
    )
    assert result.unresolved == (
        UnresolvedImport(
            source="b/pkg/main.py",
            line=1,
            requested="pkg.db",
            reason="ambiguous_module",
        ),
    )


def test_possible_missing_source_root_detection() -> None:
    files = [
        _pf("backend/app/__init__.py", ""),
        _pf("backend/app/crud.py", "def create(): pass\n"),
        _pf("backend/app/main.py", "from app import crud\n"),
    ]
    res_wrong = resolve_imports(files, source_roots=(".",))
    assert res_wrong.edges == ()
    assert res_wrong.unresolved == (
        UnresolvedImport(
            source="backend/app/main.py",
            line=1,
            requested="app.crud",
            reason="possible_missing_source_root",
            suggested_source_root="backend",
        ),
    )

    res_fixed = resolve_imports(files, source_roots=("backend",))
    assert res_fixed.unresolved == ()
    assert res_fixed.edges == (
        ImportEdge(
            source="backend/app/main.py",
            target="backend/app/crud.py",
            line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
    )


def test_possible_missing_source_root_exclusions() -> None:
    files = [
        _pf("backend/os/path.py", ""),
        _pf("backend/requests/other.py", ""),
        _pf("backend/logging.py", ""),
        _pf("services/sub/leaf.py", ""),
        _pf("backend/services/sub.py", ""),
        _pf("m/__init__.py", "SYM = 1\n"),
        _pf("backend/m/SYM.py", ""),
        _pf(
            "caller.py",
            (
                "import os.path\n"
                "import requests.auth\n"
                "import logging\n"
                "from services import sub\n"
                "from m import SYM\n"
            ),
        ),
    ]
    result = resolve_imports(files, source_roots=(".",))

    assert result.edges == (
        ImportEdge(
            source="caller.py",
            target="m/__init__.py",
            line=5,
            end_line=5,
            type_checking_only=False,
            function_local=False,
        ),
    )
    assert result.unresolved == ()


def test_repo_root_excluded_imports_blocked_without_init() -> None:
    files = [
        _pf(
            "src/app.py",
            "import fixtures.h.bridge\nfrom fixtures.h import bridge\n",
        ),
    ]
    result = resolve_imports(
        files,
        source_roots=("src",),
        excluded_paths=("fixtures/h/bridge.py",),
    )

    assert result.edges == ()
    assert result.unresolved == (
        UnresolvedImport(
            source="src/app.py",
            line=1,
            requested="fixtures.h.bridge",
            reason="excluded_import",
            target_path="fixtures/h/bridge.py",
        ),
        UnresolvedImport(
            source="src/app.py",
            line=2,
            requested="fixtures.h.bridge",
            reason="excluded_import",
            target_path="fixtures/h/bridge.py",
        ),
    )


def test_repo_root_excluded_third_party_sharing_top_level_not_flagged() -> None:
    files = [
        _pf(
            "src/app.py",
            (
                "import fixtures\n"
                "import fixtures.other\n"
                "from fixtures import something\n"
                "from fixtures.h import other_attr\n"
            ),
        ),
    ]
    result = resolve_imports(
        files,
        source_roots=("src",),
        excluded_paths=("fixtures/h/bridge.py",),
    )

    assert result.edges == ()
    assert result.unresolved == ()


def test_checked_module_shadows_excluded_name() -> None:
    # Repo-root excluded file shadowed by a checked module under source_roots.
    files = [
        _pf("src/fixtures/h/bridge.py", "X = 1\n"),
        _pf(
            "src/app.py",
            "import fixtures.h.bridge\nfrom fixtures.h import bridge\n",
        ),
    ]
    res_repo_shadow = resolve_imports(
        files,
        source_roots=("src",),
        excluded_paths=("fixtures/h/bridge.py",),
    )
    assert res_repo_shadow.unresolved == ()
    assert [(e.source, e.target, e.line) for e in res_repo_shadow.edges] == [
        ("src/app.py", "src/fixtures/h/bridge.py", 1),
        ("src/app.py", "src/fixtures/h/bridge.py", 2),
    ]

    # Same source root: Python precedence holds — excluded package __init__.py beats src/pkg.py.
    same_root_files = [
        _pf("src/pkg.py", "Y = 2\n"),
        _pf("src/app.py", "import pkg\n"),
    ]
    res_same_root = resolve_imports(
        same_root_files,
        source_roots=("src",),
        excluded_paths=("src/pkg/__init__.py",),
    )
    assert res_same_root.edges == ()
    assert res_same_root.unresolved == (
        UnresolvedImport(
            source="src/app.py",
            line=1,
            requested="pkg",
            reason="excluded_import",
            target_path="src/pkg/__init__.py",
        ),
    )
