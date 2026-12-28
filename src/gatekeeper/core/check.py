"""Orchestration entrypoint for `gatekeeper check`."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from gatekeeper.core.config import (
    ArchitectureConfig,
    ConfigError,
    is_excluded,
    layer_of,
    parse_config,
    validate_exclude_layer_overlap,
    validate_layers,
    validate_source_roots,
)
from gatekeeper.core.git_repo import (
    GitRepoError,
    GitTreeEntry,
    ensure_repo_top_level,
    find_merge_base,
    list_changed_files,
    list_tree_entries,
    read_blobs,
    read_unified_diff,
    resolve_commit,
    validate_git_ref,
)
from gatekeeper.core.graph import FileBlastRadius, compute_blast_radius, resolve_imports
from gatekeeper.core.intent_verifier import (
    DEFAULT_LLM_MODEL,
    DEFAULT_LLM_TIMEOUT_S,
    MAX_INTENT_FILE_BYTES,
    IntentVerificationReport,
    LLMClient,
    format_layer_rules,
    is_sensitive_path,
    verify_intent,
)
from gatekeeper.core.rules import EvaluationResult, Finding, diff_evaluations, evaluate
from gatekeeper.core.rules.integrity import check_integrity, check_pytest_configs
from gatekeeper.parsers import ParsedFile, parse_file, parse_source
from gatekeeper.parsers.integrity_facts import (
    PytestConfigFacts,
    SuiteFileFacts,
    extract_pytest_config_facts,
    extract_suite_facts,
    is_pytest_config_path,
    is_test_file_path,
)

_SKIPPED_DIR_NAMES = frozenset({"__pycache__", "node_modules"})


class CheckError(Exception):
    """Raised when a check cannot be completed (maps to CLI exit code 2)."""


class CheckResult(BaseModel):
    """Output summary produced by `run_check`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    files_checked: int = Field(ge=0)
    files_excluded: int = Field(default=0, ge=0)
    evaluation: EvaluationResult
    warnings: tuple[str, ...] = ()
    preexisting_hidden: int | None = Field(default=None, ge=0)
    blast_radius: tuple[FileBlastRadius, ...] | None = None
    intent_verification: IntentVerificationReport | None = None


def _inspect_pyvenv_dir(
    venv_dir: Path,
    root: Path,
    config: ArchitectureConfig,
) -> tuple[bool, bool, list[str]]:
    """Inspect a `pyvenv.cfg` dir for layered, non-excluded, and excluded `.py` files."""
    has_layered = False
    has_non_excluded = False
    excluded_paths: list[str] = []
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
                        validate_exclude_layer_overlap(rel_path, config)
                        if is_excluded(rel_path, config):
                            excluded_paths.append(rel_path)
                        else:
                            has_non_excluded = True
                            if layer_of(rel_path, config) is not None:
                                has_layered = True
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
                    validate_exclude_layer_overlap(rel_path, config)
                    if is_excluded(rel_path, config):
                        excluded_paths.append(rel_path)
                    else:
                        has_non_excluded = True
                        if layer_of(rel_path, config) is not None:
                            has_layered = True
                except ConfigError as exc:
                    raise CheckError(str(exc)) from exc

    return has_layered, has_non_excluded, excluded_paths


def discover_python_files(
    root: Path,
    config: ArchitectureConfig,
) -> tuple[tuple[Path, ...], tuple[str, ...], tuple[str, ...]]:
    """Discover `.py` files under `root` deterministically without following symlinked dirs."""
    py_files: list[Path] = []
    excluded_paths: list[str] = []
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
                    rel_path = entry.relative_to(root).as_posix()
                    try:
                        validate_exclude_layer_overlap(rel_path, config)
                    except ConfigError as exc:
                        raise CheckError(str(exc)) from exc
                    if is_excluded(rel_path, config):
                        excluded_paths.append(rel_path)
                    else:
                        py_files.append(entry)
                continue

            if entry.is_dir():
                if entry.name.startswith(".") or entry.name in _SKIPPED_DIR_NAMES:
                    continue
                if (entry / "pyvenv.cfg").exists():
                    has_layered, has_non_excluded, venv_excluded = _inspect_pyvenv_dir(
                        entry, root, config
                    )
                    if has_layered:
                        subdirs.append(entry)
                    else:
                        excluded_paths.extend(venv_excluded)
                        if has_non_excluded:
                            rel_dir = entry.relative_to(root).as_posix()
                            warnings.append(f"Skipped virtualenv directory: {rel_dir}")
                    continue
                subdirs.append(entry)
            elif entry.is_file() and entry.name.endswith(".py"):
                rel_path = entry.relative_to(root).as_posix()
                try:
                    validate_exclude_layer_overlap(rel_path, config)
                except ConfigError as exc:
                    raise CheckError(str(exc)) from exc
                if is_excluded(rel_path, config):
                    excluded_paths.append(rel_path)
                else:
                    py_files.append(entry)

        stack.extend(reversed(subdirs))

    py_files.sort(key=lambda p: p.relative_to(root).as_posix())
    excluded_paths.sort()
    warnings.sort()
    return tuple(py_files), tuple(excluded_paths), tuple(warnings)


def _read_intent_file(intent_file: Path) -> str:
    """Safely read a bounded UTF-8 intent file, refusing sensitive paths."""
    if is_sensitive_path(intent_file.name):
        raise CheckError(
            f"Refusing to read sensitive file as --intent-file: {intent_file.name}"
        )
    if not intent_file.exists() or not intent_file.is_file():
        raise CheckError(f"Intent file does not exist or is not a file: {intent_file}")
    try:
        with intent_file.open("rb") as fh:
            raw = fh.read(MAX_INTENT_FILE_BYTES + 1)
    except OSError as exc:
        raise CheckError(f"Cannot read intent file {intent_file}: {exc}") from exc
    if len(raw) > MAX_INTENT_FILE_BYTES:
        raise CheckError(
            f"Intent file exceeds maximum size of {MAX_INTENT_FILE_BYTES} bytes: {intent_file}"
        )
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CheckError(f"Intent file is not valid UTF-8: {intent_file}: {exc}") from exc


def run_check(
    root: Path,
    config_path: Path | None = None,
    base: str | None = None,
    *,
    llm: bool = False,
    intent_file: Path | None = None,
    llm_model: str = DEFAULT_LLM_MODEL,
    llm_timeout_s: float = DEFAULT_LLM_TIMEOUT_S,
    llm_client: LLMClient | None = None,
) -> CheckResult:
    """Run config loading, discovery, parsing, import resolution, and rule evaluation."""
    if llm:
        if base is None:
            raise CheckError("--llm requires --base <ref>.")
        if intent_file is None:
            raise CheckError("--llm requires --intent-file <path>.")
        if not llm_model or not llm_model.strip():
            raise CheckError("--llm-model must be a non-empty string.")
        if llm_timeout_s <= 0:
            raise CheckError("--llm-timeout must be greater than 0.")
    else:
        if intent_file is not None:
            raise CheckError("--intent-file requires --llm.")
        if llm_model != DEFAULT_LLM_MODEL:
            raise CheckError("--llm-model requires --llm.")
        if llm_timeout_s != DEFAULT_LLM_TIMEOUT_S:
            raise CheckError("--llm-timeout requires --llm.")
        if llm_client is not None:
            raise CheckError("llm_client requires llm=True.")

    if not root.exists() or not root.is_dir():
        raise CheckError(f"Target path is not an existing directory: {root}")

    if base is not None:
        return _run_base_diff_check(
            root,
            config_path,
            base,
            llm=llm,
            intent_file=intent_file,
            llm_model=llm_model,
            llm_timeout_s=llm_timeout_s,
            llm_client=llm_client,
        )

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

    py_files, excluded_paths, discovery_warnings = discover_python_files(root, config)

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
        resolution = resolve_imports(
            parsed_files,
            config.source_roots,
            excluded_paths=excluded_paths,
        )
        evaluation = evaluate(config, parsed_files, resolution)
    except ConfigError as exc:
        raise CheckError(str(exc)) from exc

    return CheckResult(
        files_checked=len(parsed_files),
        files_excluded=len(excluded_paths),
        evaluation=evaluation,
        warnings=discovery_warnings,
    )


def _has_skipped_ancestor_dir(rel_path: str) -> bool:
    """Return True if any directory component of `rel_path` is hidden, __pycache__, or node_modules."""
    dir_parts = PurePosixPath(rel_path).parts[:-1]
    return any(part.startswith(".") or part in _SKIPPED_DIR_NAMES for part in dir_parts)


def _discover_git_tree_python_entries(
    entries: tuple[GitTreeEntry, ...],
    config: ArchitectureConfig,
    tree_label: str,
) -> tuple[tuple[GitTreeEntry, ...], tuple[str, ...], tuple[str, ...]]:
    """Filter git tree entries using the same rules as local discovery."""
    warnings: list[str] = []
    candidate_py: list[GitTreeEntry] = []
    excluded_paths: list[str] = []
    pyvenv_dirs: set[str] = set()

    for entry in entries:
        if entry.mode == "160000" or entry.obj_type == "commit":
            if not _has_skipped_ancestor_dir(entry.path):
                warnings.append(f"Skipped submodule directory ({tree_label}): {entry.path}")
            continue

        if entry.mode == "120000":
            if entry.path.endswith(".py"):
                raise CheckError(
                    f"Symlinked Python file (mode 120000) in {tree_label} tree: {entry.path}"
                )
            continue

        if entry.obj_type != "blob":
            continue

        if _has_skipped_ancestor_dir(entry.path):
            continue

        parts = PurePosixPath(entry.path).parts
        if parts[-1] == "pyvenv.cfg" and len(parts) > 1:
            pyvenv_dirs.add("/".join(parts[:-1]))
        elif entry.path.endswith(".py"):
            try:
                validate_exclude_layer_overlap(entry.path, config)
            except ConfigError as exc:
                raise CheckError(str(exc)) from exc
            if is_excluded(entry.path, config):
                excluded_paths.append(entry.path)
            else:
                candidate_py.append(entry)

    skipped_venvs: set[str] = set()
    for venv_dir in sorted(pyvenv_dirs):
        prefix = f"{venv_dir}/"
        has_non_excluded = False
        has_layered = False
        for py_entry in candidate_py:
            if not py_entry.path.startswith(prefix):
                continue
            has_non_excluded = True
            try:
                if layer_of(py_entry.path, config) is not None:
                    has_layered = True
                    break
            except ConfigError as exc:
                raise CheckError(str(exc)) from exc
        if has_non_excluded and not has_layered:
            skipped_venvs.add(venv_dir)
            warnings.append(f"Skipped virtualenv directory ({tree_label}): {venv_dir}")

    kept_entries = [
        entry
        for entry in candidate_py
        if not any(entry.path.startswith(f"{v}/") for v in skipped_venvs)
    ]
    kept_entries.sort(key=lambda e: e.path)
    excluded_paths.sort()
    warnings.sort()
    return tuple(kept_entries), tuple(excluded_paths), tuple(warnings)


def _run_base_diff_check(
    root: Path,
    config_path: Path | None,
    base: str,
    *,
    llm: bool = False,
    intent_file: Path | None = None,
    llm_model: str = DEFAULT_LLM_MODEL,
    llm_timeout_s: float = DEFAULT_LLM_TIMEOUT_S,
    llm_client: LLMClient | None = None,
) -> CheckResult:
    """Analyze merge-base(<base>, HEAD) vs HEAD strictly from git objects."""
    intent_text: str | None = None
    if llm:
        assert intent_file is not None
        intent_text = _read_intent_file(intent_file)

    try:
        validate_git_ref(base)
        ensure_repo_top_level(root)
        base_sha = resolve_commit(root, base)
        head_sha = resolve_commit(root, "HEAD")
        merge_base_sha = find_merge_base(root, base_sha, head_sha)
        base_entries = list_tree_entries(root, merge_base_sha)
        head_entries = list_tree_entries(root, head_sha)
    except GitRepoError as exc:
        raise CheckError(str(exc)) from exc

    effective_config_path = config_path if config_path is not None else root / "architecture.yaml"
    resolved_root = root.resolve()
    resolved_cfg = effective_config_path.resolve()
    try:
        config_rel = resolved_cfg.relative_to(resolved_root).as_posix()
        config_inside_repo = True
    except ValueError:
        config_rel = None
        config_inside_repo = False

    base_by_path = {entry.path: entry for entry in base_entries}
    head_by_path = {entry.path: entry for entry in head_entries}
    extra_findings: list[Finding] = []

    if config_inside_repo:
        assert config_rel is not None
        base_cfg_entry = base_by_path.get(config_rel)
        if base_cfg_entry is None:
            raise CheckError(f"Configuration file {config_rel!r} does not exist at merge-base.")
        if base_cfg_entry.mode == "120000" or base_cfg_entry.obj_type != "blob":
            raise CheckError(
                f"Configuration file {config_rel!r} at merge-base is not a regular blob."
            )

        needed_cfg_shas = [base_cfg_entry.sha]
        head_cfg_entry = head_by_path.get(config_rel)
        if (
            head_cfg_entry is not None
            and head_cfg_entry.obj_type == "blob"
            and head_cfg_entry.mode != "120000"
        ):
            needed_cfg_shas.append(head_cfg_entry.sha)

        try:
            cfg_blobs = read_blobs(root, needed_cfg_shas)
        except GitRepoError as exc:
            raise CheckError(str(exc)) from exc

        base_cfg_bytes = cfg_blobs[base_cfg_entry.sha]
        try:
            config = parse_config(base_cfg_bytes.decode("utf-8"))
        except (UnicodeDecodeError, ConfigError) as exc:
            raise CheckError(f"Invalid merge-base configuration {config_rel!r}: {exc}") from exc

        cfg_changed = False
        if (
            head_cfg_entry is None
            or head_cfg_entry.mode == "120000"
            or head_cfg_entry.obj_type != "blob"
        ):
            cfg_changed = True
        else:
            head_cfg_bytes = cfg_blobs[head_cfg_entry.sha]
            if base_cfg_bytes.replace(b"\r\n", b"\n") != head_cfg_bytes.replace(b"\r\n", b"\n"):
                cfg_changed = True

        if cfg_changed:
            extra_findings.append(
                Finding(
                    rule_id="architecture-config-changed",
                    severity="warning",
                    message=(
                        f"Configuration file '{config_rel}' changed in HEAD; "
                        "evaluated using merge-base rules."
                    ),
                    path=config_rel,
                    line=1,
                    related=(),
                )
            )
    else:
        try:
            config_text = resolved_cfg.read_text(encoding="utf-8")
            config = parse_config(config_text)
        except (OSError, UnicodeDecodeError, ConfigError) as exc:
            raise CheckError(
                f"Cannot read external configuration file {effective_config_path}: {exc}"
            ) from exc

    base_py_entries, base_excluded_paths, base_warnings = _discover_git_tree_python_entries(
        base_entries, config, "merge-base"
    )
    head_py_entries, head_excluded_paths, head_warnings = _discover_git_tree_python_entries(
        head_entries, config, "HEAD"
    )

    try:
        all_blobs = read_blobs(
            root,
            [*(e.sha for e in base_py_entries), *(e.sha for e in head_py_entries)],
        )
    except GitRepoError as exc:
        raise CheckError(str(exc)) from exc

    base_files = tuple(
        parse_source(all_blobs[entry.sha], PurePosixPath(entry.path))
        for entry in base_py_entries
    )
    head_files = tuple(
        parse_source(all_blobs[entry.sha], PurePosixPath(entry.path))
        for entry in head_py_entries
    )

    head_paths = [pf.path for pf in head_files]
    try:
        # Validate source roots and layers on HEAD only.
        validate_source_roots(config, head_paths)
        validate_layers(config, head_paths)

        base_resolution = resolve_imports(
            base_files,
            config.source_roots,
            excluded_paths=base_excluded_paths,
        )
        base_evaluation = evaluate(config, base_files, base_resolution)

        head_resolution = resolve_imports(
            head_files,
            config.source_roots,
            excluded_paths=head_excluded_paths,
        )
        head_evaluation = evaluate(config, head_files, head_resolution)
    except ConfigError as exc:
        raise CheckError(str(exc)) from exc

    base_syntax_errors = {pf.path for pf in base_files if pf.has_syntax_errors}
    head_syntax_errors = {pf.path for pf in head_files if pf.has_syntax_errors}
    facts_cache: dict[tuple[str, str, bool], SuiteFileFacts] = {}

    def _get_suite_facts(
        entry: GitTreeEntry,
        syntax_errors: set[str],
    ) -> SuiteFileFacts:
        failed = entry.path in syntax_errors
        cache_key = (entry.path, entry.sha, failed)
        if cache_key not in facts_cache:
            facts_cache[cache_key] = extract_suite_facts(
                all_blobs[entry.sha],
                entry.path,
                force_parse_failed=failed,
            )
        return facts_cache[cache_key]

    base_suite_facts = [
        _get_suite_facts(entry, base_syntax_errors)
        for entry in base_py_entries
        if is_test_file_path(entry.path)
    ]
    head_suite_facts = [
        _get_suite_facts(entry, head_syntax_errors)
        for entry in head_py_entries
        if is_test_file_path(entry.path)
    ]
    extra_findings.extend(check_integrity(base_suite_facts, head_suite_facts))

    def _collect_pytest_config_entries(
        tree_by_path: dict[str, GitTreeEntry],
    ) -> dict[str, GitTreeEntry]:
        selected: dict[str, GitTreeEntry] = {}
        for path, entry in tree_by_path.items():
            if entry.obj_type != "blob" or entry.mode == "120000":
                continue
            if _has_skipped_ancestor_dir(path) or not is_pytest_config_path(path):
                continue
            try:
                if is_excluded(path, config):
                    continue
            except ConfigError as exc:
                raise CheckError(str(exc)) from exc
            selected[path] = entry
        return selected

    base_cfg_entries = _collect_pytest_config_entries(base_by_path)
    head_cfg_entries = _collect_pytest_config_entries(head_by_path)
    changed_cfg_paths = sorted(
        path
        for path in (set(base_cfg_entries) | set(head_cfg_entries))
        if (
            (base_cfg_entries[path].sha if path in base_cfg_entries else None)
            != (head_cfg_entries[path].sha if path in head_cfg_entries else None)
        )
    )
    if changed_cfg_paths:
        missing_shas = [
            entry.sha
            for path in changed_cfg_paths
            for entry in (base_cfg_entries.get(path), head_cfg_entries.get(path))
            if entry is not None and entry.sha not in all_blobs
        ]
        if missing_shas:
            try:
                extra_blobs = read_blobs(root, missing_shas)
            except GitRepoError as exc:
                raise CheckError(str(exc)) from exc
            all_blobs.update(extra_blobs)

        base_pytest_cfgs: list[PytestConfigFacts] = []
        head_pytest_cfgs: list[PytestConfigFacts] = []
        for path in changed_cfg_paths:
            if path in base_cfg_entries:
                b_entry = base_cfg_entries[path]
                base_pytest_cfgs.append(
                    extract_pytest_config_facts(
                        all_blobs[b_entry.sha],
                        path,
                        force_parse_failed=(path in base_syntax_errors),
                    )
                )
            if path in head_cfg_entries:
                h_entry = head_cfg_entries[path]
                head_pytest_cfgs.append(
                    extract_pytest_config_facts(
                        all_blobs[h_entry.sha],
                        path,
                        force_parse_failed=(path in head_syntax_errors),
                    )
                )
        extra_findings.extend(check_pytest_configs(base_pytest_cfgs, head_pytest_cfgs))

    filtered_eval, hidden_count = diff_evaluations(
        config=config,
        base_files=base_files,
        base_resolution=base_resolution,
        base_evaluation=base_evaluation,
        head_files=head_files,
        head_resolution=head_resolution,
        head_evaluation=head_evaluation,
        extra_findings=extra_findings,
    )

    base_shas = {entry.path: entry.sha for entry in base_py_entries}
    head_shas = {entry.path: entry.sha for entry in head_py_entries}
    changed_files: list[tuple[str, Literal["added", "modified", "deleted"]]] = []
    for path in sorted(set(base_shas) | set(head_shas)):
        if path not in base_shas:
            changed_files.append((path, "added"))
        elif path not in head_shas:
            changed_files.append((path, "deleted"))
        elif base_shas[path] != head_shas[path]:
            changed_files.append((path, "modified"))

    blast_radius = compute_blast_radius(
        changed_files=changed_files,
        head_edges=head_resolution.edges,
        base_edges=base_resolution.edges,
    )

    intent_report: IntentVerificationReport | None = None
    if llm:
        assert intent_text is not None
        try:
            all_changed = list_changed_files(root, merge_base_sha, head_sha)
            safe_diff_paths = [p for p, _ in all_changed if not is_sensitive_path(p)]
            file_diffs = read_unified_diff(
                root,
                merge_base_sha,
                head_sha,
                safe_diff_paths,
            )
        except GitRepoError as exc:
            raise CheckError(str(exc)) from exc
        intent_report = verify_intent(
            intent_text=intent_text,
            changed_files=all_changed,
            blast_radius=blast_radius,
            findings=filtered_eval.findings,
            file_diffs=file_diffs,
            layer_rules_text=format_layer_rules(config),
            model=llm_model,
            timeout_s=llm_timeout_s,
            client=llm_client,
        )

    combined_warnings = tuple(sorted({*base_warnings, *head_warnings}))
    return CheckResult(
        files_checked=len(head_files),
        files_excluded=len(head_excluded_paths),
        evaluation=filtered_eval,
        warnings=combined_warnings,
        preexisting_hidden=hidden_count,
        blast_radius=blast_radius,
        intent_verification=intent_report,
    )
