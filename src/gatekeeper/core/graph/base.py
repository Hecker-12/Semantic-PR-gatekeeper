"""Common protocol and registry for language import resolvers."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Protocol, runtime_checkable

from gatekeeper.core.graph.models import ResolutionResult
from gatekeeper.parsers import ParsedFile


@runtime_checkable
class ImportResolver(Protocol):
    """Deterministic intra-repository import resolver for one language."""

    @property
    def language(self) -> str:
        """Canonical lowercase language identifier (for example, `'python'`)."""
        ...

    def resolve(
        self,
        files: Iterable[ParsedFile],
        source_roots: Sequence[str] = (".",),
        excluded_paths: Sequence[str] = (),
        *,
        project_context: object | None = None,
    ) -> ResolutionResult:
        """Resolve static imports across parsed files without touching the filesystem."""
        ...


_RESOLVER_REGISTRY: dict[str, ImportResolver] = {}


def register_resolver(resolver_impl: ImportResolver) -> None:
    """Register an import resolver implementation under its canonical language name."""
    _RESOLVER_REGISTRY[resolver_impl.language] = resolver_impl


def get_resolver(language: str) -> ImportResolver:
    """Look up a registered `ImportResolver` by language name."""
    if language not in _RESOLVER_REGISTRY:
        known = sorted(_RESOLVER_REGISTRY)
        raise KeyError(f"Unknown resolver language {language!r}; known: {known}")
    return _RESOLVER_REGISTRY[language]


def registered_resolver_languages() -> tuple[str, ...]:
    """Return sorted language names with registered import resolvers."""
    return tuple(sorted(_RESOLVER_REGISTRY))
