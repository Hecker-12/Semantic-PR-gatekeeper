"""Common protocol and registry for language source parsers."""

from __future__ import annotations

from pathlib import Path, PurePath
from typing import Protocol, runtime_checkable

from gatekeeper.parsers.models import ParsedFile


@runtime_checkable
class SourceParser(Protocol):
    """Deterministic parser producing `ParsedFile` facts for one language."""

    @property
    def language(self) -> str:
        """Canonical lowercase language identifier (for example, `'python'`)."""
        ...

    @property
    def extensions(self) -> frozenset[str]:
        """Supported lowercase file suffixes including leading dots (for example, `{'.py'}`)."""
        ...

    def parse_source(self, source: bytes, rel_path: PurePath) -> ParsedFile:
        """Parse raw source bytes at repository-relative `rel_path`."""
        ...

    def parse_file(self, path: Path, root: Path) -> ParsedFile:
        """Read and parse a source file at `path` relative to repository `root`."""
        ...


_PARSER_REGISTRY: dict[str, SourceParser] = {}


def register_parser(parser_impl: SourceParser) -> None:
    """Register a parser implementation under its canonical language name."""
    _PARSER_REGISTRY[parser_impl.language] = parser_impl


def get_parser(language: str) -> SourceParser:
    """Look up a registered `SourceParser` by language name."""
    try:
        return _PARSER_REGISTRY[language]
    except KeyError as exc:
        available = ", ".join(sorted(_PARSER_REGISTRY)) or "(none)"
        raise KeyError(
            f"No parser registered for language {language!r}. Registered: {available}."
        ) from exc


def registered_parser_languages() -> tuple[str, ...]:
    """Return sorted language names with registered parsers."""
    return tuple(sorted(_PARSER_REGISTRY))
