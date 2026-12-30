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

        def resolve(self, files, source_roots=(".",), excluded_paths=()):
            raise NotImplementedError

    dummy = DummyResolver()
    register_resolver(dummy)
    assert get_resolver("dummy") is dummy
    assert "dummy" in registered_resolver_languages()
