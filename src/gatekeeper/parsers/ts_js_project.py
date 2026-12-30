"""Pure TS/JS project-metadata parser (`package.json`, `tsconfig*.json`, `jsconfig*.json`)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from gatekeeper.parsers.ts_js_parser import TS_JS_EXTENSIONS
from gatekeeper.parsers.tsconfig import TsConfigSet, load_tsconfigs

_DEP_SECTION_KEYS = (
    "dependencies",
    "devDependencies",
    "peerDependencies",
    "optionalDependencies",
)


@dataclass(frozen=True)
class TsJsProjectContext:
    """Resolved project metadata needed for deterministic TS/JS import resolution."""

    tsconfigs: TsConfigSet = field(default_factory=TsConfigSet)
    unchecked_paths: tuple[str, ...] = ()
    workspace_packages: frozenset[str] = frozenset()
    app_roots: frozenset[str] = frozenset()
    package_dependencies: dict[str, frozenset[str]] = field(default_factory=dict)


def is_tsconfig_name(name: str) -> bool:
    """Return True for `tsconfig*.json` and `jsconfig*.json` filenames."""
    lower = name.lower()
    return (
        (lower.startswith("tsconfig") or lower.startswith("jsconfig"))
        and lower.endswith(".json")
    )


def is_package_json_name(name: str) -> bool:
    """Return True for `package.json` filenames (case-insensitive)."""
    return name.lower() == "package.json"


def is_ts_js_metadata_file(rel_path: str) -> bool:
    """Return True if `rel_path` is a `package.json`, `tsconfig*.json`, or `jsconfig*.json`."""
    name = PurePosixPath(rel_path).name
    return is_package_json_name(name) or is_tsconfig_name(name)


def is_app_root_marker(name: str) -> bool:
    """Return True for filenames marking a frontend app root (`package.json`, `vite.config.*`)."""
    lower = name.lower()
    return lower == "package.json" or lower.startswith("vite.config.")


def is_ts_js_checked_path(rel_path: str) -> bool:
    """Return True for `.ts`, `.tsx`, `.js`, `.jsx` paths excluding `.d.ts` declarations."""
    lower = rel_path.lower()
    return lower.endswith(tuple(TS_JS_EXTENSIONS)) and not lower.endswith(".d.ts")


def _dir_of_rel(rel_path: str) -> str:
    parent = PurePosixPath(rel_path).parent.as_posix()
    return parent or "."


def _extract_package_dependencies(
    pkg_json_files: Mapping[str, bytes],
) -> dict[str, frozenset[str]]:
    """Map each `package.json` directory to the union of declared dependency names."""
    deps_by_dir: dict[str, frozenset[str]] = {}
    for rel_path, raw in pkg_json_files.items():
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        names: set[str] = set()
        for key in _DEP_SECTION_KEYS:
            section = data.get(key)
            if isinstance(section, dict):
                names.update(k for k in section if isinstance(k, str) and k.strip())
        deps_by_dir[_dir_of_rel(rel_path)] = frozenset(names)
    return deps_by_dir


def _extract_workspace_package_names(pkg_json_files: Mapping[str, bytes]) -> frozenset[str]:
    """Read local workspace package names from `package.json` blobs without running code."""
    if len(pkg_json_files) <= 1:
        return frozenset()
    names: set[str] = set()
    for raw in pkg_json_files.values():
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if not isinstance(data, dict):
            continue
        if "workspaces" in data:
            continue
        pkg_name = data.get("name")
        if isinstance(pkg_name, str) and pkg_name.strip():
            names.add(pkg_name.strip())
    return frozenset(names)


def load_ts_js_project(
    metadata_files: Mapping[str, bytes],
    *,
    app_roots: Iterable[str] = (),
    unchecked_paths: Iterable[str] = (),
) -> TsJsProjectContext:
    """Build a `TsJsProjectContext` from raw `tsconfig*.json`/`jsconfig*.json`/`package.json` bytes."""
    tsconfig_files: dict[str, bytes] = {}
    pkg_json_files: dict[str, bytes] = {}
    for rel_path, raw in metadata_files.items():
        name = PurePosixPath(rel_path).name
        if is_package_json_name(name):
            pkg_json_files[rel_path] = raw
        elif is_tsconfig_name(name):
            tsconfig_files[rel_path] = raw

    return TsJsProjectContext(
        tsconfigs=load_tsconfigs(tsconfig_files),
        unchecked_paths=tuple(unchecked_paths),
        workspace_packages=_extract_workspace_package_names(pkg_json_files),
        app_roots=frozenset(app_roots),
        package_dependencies=_extract_package_dependencies(pkg_json_files),
    )
