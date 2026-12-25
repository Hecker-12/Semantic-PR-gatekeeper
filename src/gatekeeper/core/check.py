"""Orchestration entrypoint for `gatekeeper check`."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from gatekeeper.core.config import (
    ArchitectureConfig,
    ConfigError,
    layer_of,
    parse_config,
    validate_layers,
    validate_source_roots,
)
from gatekeeper.core.graph import resolve_imports
from gatekeeper.core.rules import EvaluationResult, evaluate
from gatekeeper.parsers import ParsedFile, parse_file

_SKIPPED_DIR_NAMES = frozenset({"__pycache__", "node_modules"})


class CheckError(Exception):
    """Raised when a check cannot be completed (maps to CLI exit code 2)."""


class CheckResult(BaseModel):
    """Output summary produced by `run_check`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    files_checked: int = Field(ge=0)
    evaluation: EvaluationResult
    warnings: tuple[str, ...] = ()


def _pyvenv_has_layered_file(
    venv_dir: Path,
    root: Path,
    config: ArchitectureConfig,
) -> bool:
    """Return True if any `.py` file beneath `venv_dir` matches a configured layer."""
    stack: list[Path] = [venv_dir]
    while stack:
        current = stack.pop()
        try:
            entries = sorted(current.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            raise CheckError(f"Cannot read directory {current}: {exc}") from exc

        for entry in entries:
            is_symlink = entry.is_symlink()
            is_junction = getattr(entry, "is_junction", lambda: False)()
            if is_symlink or is_junction:
                if entry.is_dir():
                    continue
                if entry.name.endswith(".py"):
                    rel_path = entry.relative_to(root).as_posix()
                    try:
                        if layer_of(rel_path, config) is not None:
                            return True
                    except ConfigError as exc:
                        raise CheckError(str(exc)) from exc
                continue

            if entry.is_dir():
                if entry.name.startswith(".") or entry.name in _SKIPPED_DIR_NAMES:
                    continue
                stack.append(entry)
            elif entry.is_file() and entry.name.endswith(".py"):
                rel_path = entry.relative_to(root).as_posix()
                try:
                    if layer_of(rel_path, config) is not None:
                        return True
                except ConfigError as exc:
                    raise CheckError(str(exc)) from exc

    return False


def discover_python_files(
    root: Path,
    config: ArchitectureConfig,
) -> tuple[tuple[Path, ...], tuple[str, ...]]:
    """Discover `.py` files under `root` deterministically without following symlinked dirs."""
    py_files: list[Path] = []
    warnings: list[str] = []
    stack: list[Path] = [root]

    while stack:
        current_dir = stack.pop()
        try:
            entries = sorted(current_dir.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            raise CheckError(f"Cannot read directory {current_dir}: {exc}") from exc

        subdirs: list[Path] = []
        for entry in entries:
            is_symlink = entry.is_symlink()
            is_junction = getattr(entry, "is_junction", lambda: False)()
            if is_symlink or is_junction:
                if entry.is_dir():
                    rel_dir = entry.relative_to(root).as_posix()
                    warnings.append(f"Skipped symlinked directory: {rel_dir}")
                    continue
                if entry.name.endswith(".py"):
                    py_files.append(entry)
                continue

            if entry.is_dir():
                if entry.name.startswith(".") or entry.name in _SKIPPED_DIR_NAMES:
                    continue
                if (entry / "pyvenv.cfg").exists() and not _pyvenv_has_layered_file(
                    entry, root, config
                ):
                    rel_dir = entry.relative_to(root).as_posix()
                    warnings.append(f"Skipped virtualenv directory: {rel_dir}")
                    continue
                subdirs.append(entry)
            elif entry.is_file() and entry.name.endswith(".py"):
                py_files.append(entry)

        stack.extend(reversed(subdirs))

    py_files.sort(key=lambda p: p.relative_to(root).as_posix())
    warnings.sort()
    return tuple(py_files), tuple(warnings)


def run_check(root: Path, config_path: Path | None = None) -> CheckResult:
    """Run config loading, discovery, parsing, import resolution, and rule evaluation."""
    if not root.exists() or not root.is_dir():
        raise CheckError(f"Target path is not an existing directory: {root}")

    effective_config_path = config_path if config_path is not None else root / "architecture.yaml"
    try:
        config_text = effective_config_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CheckError(
            f"Cannot read configuration file {effective_config_path}: {exc}"
        ) from exc

    try:
        config = parse_config(config_text)
    except ConfigError as exc:
        raise CheckError(str(exc)) from exc

    py_files, discovery_warnings = discover_python_files(root, config)

    parsed_files: list[ParsedFile] = []
    for py_path in py_files:
        try:
            parsed_files.append(parse_file(py_path, root))
        except (OSError, ValueError) as exc:
            raise CheckError(f"Failed to parse {py_path}: {exc}") from exc

    checked_paths = [pf.path for pf in parsed_files]
    try:
        validate_source_roots(config, checked_paths)
        validate_layers(config, checked_paths)
        resolution = resolve_imports(parsed_files, config.source_roots)
        evaluation = evaluate(config, parsed_files, resolution)
    except ConfigError as exc:
        raise CheckError(str(exc)) from exc

    return CheckResult(
        files_checked=len(parsed_files),
        evaluation=evaluation,
        warnings=discovery_warnings,
    )
