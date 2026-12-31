"""Tests for the common ImportResolver protocol and registry."""

from __future__ import annotations

from pathlib import PurePosixPath

import pytest

from gatekeeper.core.graph import (
    ImportResolver,
    PythonImportResolver,
    get_resolver,
    register_resolver,
    registered_resolver_languages,
    resolve_imports,
)
from gatekeeper.parsers import parse_source


def test_python_resolver_registered_and_matches_protocol() -> None:
    assert "python" in registered_resolver_languages()
    resolver = get_resolver("python")
    assert isinstance(resolver, PythonImportResolver)
    assert isinstance(resolver, ImportResolver)
    assert resolver.language == "python"


def test_python_resolver_matches_resolve_imports() -> None:
    files = (
        parse_source(b"import pkg.b\n", PurePosixPath("pkg/a.py")),
        parse_source(b"from . import missing\n", PurePosixPath("pkg/b.py")),
    )
    resolver = get_resolver("python")

    via_interface = resolver.resolve(
        files,
        source_roots=(".",),
        excluded_paths=("pkg/excluded.py",),
    )
    direct = resolve_imports(
        files,
        source_roots=(".",),
        excluded_paths=("pkg/excluded.py",),
    )
    assert via_interface == direct


def test_get_resolver_unknown_language_raises_key_error() -> None:
    with pytest.raises(KeyError, match="no_such_lang"):
        get_resolver("no_such_lang")


def test_register_resolver_round_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    import gatekeeper.core.graph.base as base_mod

    monkeypatch.setattr(base_mod, "_RESOLVER_REGISTRY", dict(base_mod._RESOLVER_REGISTRY))

    class DummyResolver:
        language = "dummy"

        def resolve(self, files, source_roots=(".",), excluded_paths=(), *, project_context=None):
            raise NotImplementedError

    dummy = DummyResolver()
    register_resolver(dummy)
    assert get_resolver("dummy") is dummy
    assert "dummy" in registered_resolver_languages()


def test_python_resolver_rejects_unexpected_project_context() -> None:
    resolver = get_resolver("python")
    with pytest.raises(TypeError, match="project_context"):
        resolver.resolve((), project_context=object())


def test_ts_js_resolver_accepts_project_context_and_rejects_wrong_type() -> None:
    from gatekeeper.parsers import TsJsProjectContext, load_ts_js_project, parse_ts_js_source

    files = (
        parse_ts_js_source(b'import { b } from "@/b";\n', PurePosixPath("src/a.ts")),
        parse_ts_js_source(b"export const b = 1;\n", PurePosixPath("src/b.ts")),
    )
    project_context = load_ts_js_project(
        {
            "tsconfig.json": b'{"compilerOptions": {"paths": {"@/*": ["./src/*"]}}, "include": ["src"]}',
            "package.json": b'{"name": "app", "dependencies": {"react": "^19.0.0"}}',
        },
        app_roots=(".",),
    )
    assert isinstance(project_context, TsJsProjectContext)
    assert project_context.package_dependencies["."] == frozenset({"react"})

    resolver = get_resolver("typescript")
    result = resolver.resolve(files, project_context=project_context)
    assert len(result.edges) == 1
    assert result.unresolved == ()

    with pytest.raises(TypeError, match="TsJsProjectContext"):
        resolver.resolve(files, project_context=object())

