"""Per-language capability profiles unifying discovery, context loading, and checks."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from gatekeeper.parsers import (
    is_app_root_marker,
    is_ts_js_checked_path,
    is_ts_js_metadata_file,
    load_ts_js_project,
)

ProjectContextBuilder = Callable[
    [Mapping[str, bytes], Iterable[str], Iterable[str]],
    object | None,
]


@dataclass(frozen=True)
class LanguageProfile:
    """Declarative capabilities and hooks for one supported analysis language."""

    language: str
    supports_duplicate_helper: bool
    supports_test_integrity: bool
    supports_llm: bool
    skip_virtualenvs: bool
    track_unchecked_files: bool
    is_checked_path: Callable[[str], bool]
    is_metadata_file: Callable[[str], bool]
    is_app_root_marker: Callable[[str], bool]
    build_project_context: ProjectContextBuilder


def _is_python_checked_path(rel_path: str) -> bool:
    return rel_path.endswith(".py")


def _never(_name_or_path: str) -> bool:
    return False


def _no_project_context(
    _metadata_files: Mapping[str, bytes],
    _app_roots: Iterable[str],
    _unchecked_paths: Iterable[str],
) -> object | None:
    return None


def _build_ts_js_project_context(
    metadata_files: Mapping[str, bytes],
    app_roots: Iterable[str],
    unchecked_paths: Iterable[str],
) -> object:
    return load_ts_js_project(
        metadata_files,
        app_roots=app_roots,
        unchecked_paths=unchecked_paths,
    )


_PYTHON_PROFILE = LanguageProfile(
    language="python",
    supports_duplicate_helper=True,
    supports_test_integrity=True,
    supports_llm=True,
    skip_virtualenvs=True,
    track_unchecked_files=False,
    is_checked_path=_is_python_checked_path,
    is_metadata_file=_never,
    is_app_root_marker=_never,
    build_project_context=_no_project_context,
)


def _ts_js_profile(language: str) -> LanguageProfile:
    return LanguageProfile(
        language=language,
        supports_duplicate_helper=False,
        supports_test_integrity=False,
        supports_llm=False,
        skip_virtualenvs=False,
        track_unchecked_files=True,
        is_checked_path=is_ts_js_checked_path,
        is_metadata_file=is_ts_js_metadata_file,
        is_app_root_marker=is_app_root_marker,
        build_project_context=_build_ts_js_project_context,
    )


_LANGUAGE_PROFILES: dict[str, LanguageProfile] = {
    "python": _PYTHON_PROFILE,
    "typescript": _ts_js_profile("typescript"),
    "javascript": _ts_js_profile("javascript"),
}


def get_language_profile(language: str) -> LanguageProfile:
    """Return the `LanguageProfile` for `language`, raising `KeyError` if unknown."""
    if language not in _LANGUAGE_PROFILES:
        known = sorted(_LANGUAGE_PROFILES)
        raise KeyError(f"Unknown language profile {language!r}; known: {known}")
    return _LANGUAGE_PROFILES[language]
