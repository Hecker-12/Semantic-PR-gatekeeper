"""Tests for the common SourceParser protocol and registry."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

import pytest

from gatekeeper.parsers import (
    PythonParser,
    SourceParser,
    get_parser,
    parse_file,
    parse_source,
    register_parser,
    registered_parser_languages,
)


def test_python_parser_registered_and_matches_protocol() -> None:
    assert "python" in registered_parser_languages()
    parser = get_parser("python")
    assert isinstance(parser, PythonParser)
    assert isinstance(parser, SourceParser)
    assert parser.language == "python"
    assert parser.extensions == frozenset({".py"})


def test_python_parser_matches_existing_functions(tmp_path: Path) -> None:
    source = b"import os\nfrom pathlib import Path\n\ndef greet(name: str) -> str:\n    return name\n"
    rel_path = PurePosixPath("pkg/hello.py")
    parser = get_parser("python")

    assert parser.parse_source(source, rel_path) == parse_source(source, rel_path)

    file_path = tmp_path / "pkg" / "hello.py"
    file_path.parent.mkdir(parents=True)
    file_path.write_bytes(source)

    assert parser.parse_file(file_path, tmp_path) == parse_file(file_path, tmp_path)


def test_get_parser_unknown_language_raises_key_error() -> None:
    with pytest.raises(KeyError, match="no_such_lang"):
        get_parser("no_such_lang")


def test_register_parser_round_trip(monkeypatch: pytest.MonkeyPatch) -> None:
    import gatekeeper.parsers.base as base_mod

    monkeypatch.setattr(base_mod, "_PARSER_REGISTRY", dict(base_mod._PARSER_REGISTRY))

    class DummyParser:
        language = "dummy"
        extensions = frozenset({".dum"})

        def parse_source(self, source: bytes, rel_path: PurePosixPath):
            raise NotImplementedError

        def parse_file(self, path: Path, root: Path):
            raise NotImplementedError

    dummy = DummyParser()
    register_parser(dummy)
    assert get_parser("dummy") is dummy
    assert "dummy" in registered_parser_languages()
