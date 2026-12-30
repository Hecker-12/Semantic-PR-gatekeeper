"""Deterministic intra-repository Python import resolver.

Limitation: ``import a.b.c`` creates an edge only to ``a.b.c`` (no implicit
edges are emitted for intermediate ancestor ``__init__.py`` packages).
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import PurePath, PurePosixPath

from gatekeeper.core.graph.base import register_resolver
from gatekeeper.core.graph.models import ImportEdge, ResolutionResult, UnresolvedImport
from gatekeeper.parsers import ImportStatement, ParsedFile, module_name_from_path


@dataclass(frozen=True)
class _IndexedFile:
    """File paired with its most specific matching source root."""

    path: str
    is_package: bool
    root_idx: int | None
    rel_parts: tuple[str, ...]
    parsed: ParsedFile | None = None
    is_excluded: bool = False


@dataclass(frozen=True)
class _ModuleIndex:
    """Resolved module tables per root, namespace prefixes, and missing-root candidates."""

    per_root_targets: dict[str, dict[int, _IndexedFile]]
    global_namespaces: set[str]
    per_root_namespaces: dict[int, set[str]]
    missing_root_candidates: dict[str, str]
    repo_root_excluded_targets: dict[str, _IndexedFile]

    def resolve_target(
        self,
        module_name: str,
        source_root_idx: int | None,
        *,
        is_relative: bool,
    ) -> tuple[_IndexedFile | None, bool]:
        """Return `(target_file, is_ambiguous)` respecting relative/absolute root rules."""
        roots_map = self.per_root_targets.get(module_name)
        if not roots_map:
            return None, False

        if is_relative:
            if source_root_idx is None:
                return None, False
            return roots_map.get(source_root_idx), False

        if source_root_idx is not None and source_root_idx in roots_map:
            return roots_map[source_root_idx], len(roots_map) > 1

        first_root_idx = min(roots_map)
        return roots_map[first_root_idx], len(roots_map) > 1

    def is_namespace(
        self,
        module_name: str,
        source_root_idx: int | None,
        *,
        is_relative: bool,
    ) -> bool:
        """Return True if `module_name` is a namespace package in the active scope."""
        if is_relative:
            if source_root_idx is None:
                return False
            return module_name in self.per_root_namespaces.get(source_root_idx, ())
        return module_name in self.global_namespaces

    def is_known_top_level(self, module: str) -> bool:
        """Return True if the top-level package segment exists in the repository."""
        if not module:
            return False
        top = module.split(".", 1)[0]
        return top in self.per_root_targets or top in self.global_namespaces

    def find_missing_source_root(self, candidate: str) -> str | None:
        """Return a suggested non-source-root directory if `candidate` matches rules."""
        if not candidate:
            return None
        parts = candidate.split(".")
        if len(parts) < 2:
            return None
        if parts[0] in sys.stdlib_module_names:
            return None
        return self.missing_root_candidates.get(candidate)

    def find_repo_root_excluded(self, module_name: str) -> _IndexedFile | None:
        """Return an excluded file matching a repo-root-relative module name."""
        if not module_name:
            return None
        return self.repo_root_excluded_targets.get(module_name)


def resolve_imports(
    files: Iterable[ParsedFile],
    source_roots: Sequence[str] = (".",),
    excluded_paths: Sequence[str] = (),
) -> ResolutionResult:
    """Resolve static imports across parsed files without touching the filesystem.

    Excluded file paths are indexed by path only (never parsed) so imports from
    checked files targeting excluded files are reported as ``excluded_import``.

    Limitation: dotted ``import a.b.c`` creates an edge to ``a.b.c`` only and
    does not create edges to ancestor ``__init__.py`` files.
    """
    parsed_files = tuple(files)
    normalized_roots = _normalize_source_roots(source_roots)
    checked_indexed = [
        _assign_source_root(
            pf.path,
            pf.is_package,
            normalized_roots,
            parsed=pf,
            is_excluded=False,
        )
        for pf in parsed_files
    ]
    checked_path_set = {pf.path for pf in parsed_files}
    excluded_indexed = [
        _assign_source_root(
            ex_path,
            PurePosixPath(ex_path).name == "__init__.py",
            normalized_roots,
            parsed=None,
            is_excluded=True,
        )
        for ex_path in excluded_paths
        if ex_path not in checked_path_set
    ]
    indexed_files = [*checked_indexed, *excluded_indexed]
    index = _build_module_index(indexed_files, normalized_roots)

    edges: set[ImportEdge] = set()
    unresolved: set[UnresolvedImport] = set()

    for item in checked_indexed:
        assert item.parsed is not None
        for stmt in item.parsed.imports:
            _resolve_statement(item, stmt, index, edges, unresolved)

    sorted_edges = tuple(
        sorted(
            edges,
            key=lambda e: (
                e.source,
                e.target,
                e.line,
                e.end_line,
                e.type_checking_only,
                e.function_local,
            ),
        )
    )
    sorted_unresolved = tuple(
        sorted(
            unresolved,
            key=lambda u: (
                u.source,
                u.line,
                u.requested,
                u.reason,
                u.suggested_source_root or "",
                u.target_path or "",
            ),
        )
    )
    return ResolutionResult(edges=sorted_edges, unresolved=sorted_unresolved)


def _normalize_source_roots(source_roots: Sequence[str]) -> tuple[tuple[str, ...], ...]:
    """Normalize source root strings into deduplicated POSIX path part tuples."""
    normalized: list[tuple[str, ...]] = []
    seen: set[tuple[str, ...]] = set()
    for root in source_roots:
        posix = PurePath(root).as_posix()
        parts = PurePosixPath(posix).parts
        if parts == (".",):
            parts = ()
        if parts not in seen:
            seen.add(parts)
            normalized.append(parts)
    return tuple(normalized)


def _assign_source_root(
    path: str,
    is_package: bool,
    roots: Sequence[tuple[str, ...]],
    *,
    parsed: ParsedFile | None = None,
    is_excluded: bool = False,
) -> _IndexedFile:
    """Assign a file path to its longest matching source root (tie-break by root order)."""
    file_parts = PurePosixPath(path).parts
    best_root_idx: int | None = None
    best_len = -1
    best_rel_parts: tuple[str, ...] = file_parts

    for root_idx, root_parts in enumerate(roots):
        root_len = len(root_parts)
        if len(file_parts) <= root_len:
            continue
        if file_parts[:root_len] != root_parts:
            continue
        if root_len > best_len:
            best_len = root_len
            best_root_idx = root_idx
            best_rel_parts = file_parts[root_len:]

    return _IndexedFile(
        path=path,
        is_package=is_package,
        root_idx=best_root_idx,
        rel_parts=best_rel_parts,
        parsed=parsed,
        is_excluded=is_excluded,
    )


def _build_module_index(
    indexed_files: Sequence[_IndexedFile],
    normalized_roots: Sequence[tuple[str, ...]],
) -> _ModuleIndex:
    """Index modules per root (package beats regular module within each root)."""
    per_root_targets: dict[str, dict[int, _IndexedFile]] = {}
    mods_by_root: dict[int, set[str]] = {}
    repo_root_excluded_targets: dict[str, _IndexedFile] = {}

    for item in indexed_files:
        if item.is_excluded:
            repo_mod_name = module_name_from_path(PurePosixPath(item.path))
            if repo_mod_name is not None:
                existing_repo = repo_root_excluded_targets.get(repo_mod_name)
                if existing_repo is None or (item.is_package and not existing_repo.is_package):
                    repo_root_excluded_targets[repo_mod_name] = item

        if item.root_idx is None:
            continue
        rel_path = PurePosixPath(*item.rel_parts)
        mod_name = module_name_from_path(rel_path)
        if mod_name is None:
            continue

        mods_by_root.setdefault(item.root_idx, set()).add(mod_name)
        roots_map = per_root_targets.setdefault(mod_name, {})
        existing = roots_map.get(item.root_idx)
        if existing is None or (item.is_package and not existing.is_package):
            roots_map[item.root_idx] = item

    global_namespaces: set[str] = set()
    per_root_namespaces: dict[int, set[str]] = {}
    for root_idx, root_mods in mods_by_root.items():
        ns_set = per_root_namespaces.setdefault(root_idx, set())
        for mod_name in root_mods:
            parts = mod_name.split(".")
            for i in range(1, len(parts)):
                prefix = ".".join(parts[:i])
                if root_idx not in per_root_targets.get(prefix, ()):
                    ns_set.add(prefix)
                if prefix not in per_root_targets:
                    global_namespaces.add(prefix)

    missing_root_candidates = _build_trailing_root_candidates(indexed_files, normalized_roots)

    return _ModuleIndex(
        per_root_targets=per_root_targets,
        global_namespaces=global_namespaces,
        per_root_namespaces=per_root_namespaces,
        missing_root_candidates=missing_root_candidates,
        repo_root_excluded_targets=repo_root_excluded_targets,
    )


def _build_trailing_root_candidates(
    indexed_files: Sequence[_IndexedFile],
    normalized_roots: Sequence[tuple[str, ...]],
) -> dict[str, str]:
    """Map trailing dotted module/package paths (>=2 parts) to missing source root dirs."""
    configured_root_set = set(normalized_roots)
    candidates_by_mod: dict[str, set[str]] = {}

    for item in indexed_files:
        if item.is_excluded:
            continue
        file_parts = PurePosixPath(item.path).parts
        if not file_parts:
            continue
        if file_parts[-1] == "__init__.py":
            all_segs = file_parts[:-1]
        elif file_parts[-1].endswith(".py"):
            all_segs = (*file_parts[:-1], PurePosixPath(file_parts[-1]).stem)
        else:
            continue

        if len(all_segs) < 2:
            continue

        for k in range(0, len(all_segs) - 1):
            dir_parts = all_segs[:k]
            if dir_parts in configured_root_set:
                continue
            trailing_segs = all_segs[k:]
            if not all(seg.isidentifier() for seg in trailing_segs):
                continue
            dir_str = "." if k == 0 else "/".join(dir_parts)
            for end in range(2, len(trailing_segs) + 1):
                mod = ".".join(trailing_segs[:end])
                candidates_by_mod.setdefault(mod, set()).add(dir_str)

    return {mod: min(dirs) for mod, dirs in candidates_by_mod.items()}


def _resolve_statement(
    source_item: _IndexedFile,
    stmt: ImportStatement,
    index: _ModuleIndex,
    edges: set[ImportEdge],
    unresolved: set[UnresolvedImport],
) -> None:
    """Resolve a single ImportStatement and record resulting edges or diagnostics."""
    if stmt.kind == "from" and stmt.level == 0 and stmt.module == "__future__":
        return

    if stmt.kind == "import":
        for item in stmt.names:
            _resolve_concrete_or_ns_target(
                source_item=source_item,
                stmt=stmt,
                target_module=item.name,
                is_relative=False,
                index=index,
                edges=edges,
                unresolved=unresolved,
            )
        return

    # kind == "from"
    if stmt.level > 0:
        if source_item.root_idx is None:
            unresolved.add(
                UnresolvedImport(
                    source=source_item.path,
                    line=stmt.start_line,
                    requested="." * stmt.level + stmt.module,
                    reason="outside_source_roots",
                )
            )
            return

        pkg_parts = source_item.rel_parts[:-1]
        if stmt.level > len(pkg_parts):
            unresolved.add(
                UnresolvedImport(
                    source=source_item.path,
                    line=stmt.start_line,
                    requested="." * stmt.level + stmt.module,
                    reason="relative_above_root",
                )
            )
            return

        ups = stmt.level - 1
        base_parts = pkg_parts[: len(pkg_parts) - ups]
        mod_parts = tuple(stmt.module.split(".")) if stmt.module else ()
        base_module = ".".join((*base_parts, *mod_parts))
        is_relative = True
    else:
        base_module = stmt.module
        is_relative = False

    if stmt.is_wildcard:
        _resolve_concrete_or_ns_target(
            source_item=source_item,
            stmt=stmt,
            target_module=base_module,
            is_relative=is_relative,
            index=index,
            edges=edges,
            unresolved=unresolved,
        )
        return

    for item in stmt.names:
        submod = f"{base_module}.{item.name}" if base_module else item.name
        sub_target, sub_ambig = index.resolve_target(
            submod,
            source_item.root_idx,
            is_relative=is_relative,
        )
        if sub_target is not None:
            _record_resolved_target(
                source_path=source_item.path,
                target_item=sub_target,
                stmt=stmt,
                module_name=submod,
                is_ambiguous=sub_ambig,
                edges=edges,
                unresolved=unresolved,
            )
            continue

        if index.is_namespace(submod, source_item.root_idx, is_relative=is_relative):
            # Namespace subpackage has no file: no edge, no warning.
            continue

        base_target, base_ambig = index.resolve_target(
            base_module,
            source_item.root_idx,
            is_relative=is_relative,
        )
        if base_target is not None:
            _record_resolved_target(
                source_path=source_item.path,
                target_item=base_target,
                stmt=stmt,
                module_name=base_module,
                is_ambiguous=base_ambig,
                edges=edges,
                unresolved=unresolved,
            )
            continue

        if not is_relative:
            excluded_match: tuple[str, _IndexedFile] | None = None
            for candidate in (submod, base_module):
                excluded_target = index.find_repo_root_excluded(candidate)
                if excluded_target is not None:
                    excluded_match = (candidate, excluded_target)
                    break
            if excluded_match is not None:
                matched_mod, excluded_target = excluded_match
                _record_resolved_target(
                    source_path=source_item.path,
                    target_item=excluded_target,
                    stmt=stmt,
                    module_name=matched_mod,
                    is_ambiguous=False,
                    edges=edges,
                    unresolved=unresolved,
                )
                continue

            matched_req: str | None = None
            suggested_root: str | None = None
            for candidate in (submod, base_module):
                suggested_root = index.find_missing_source_root(candidate)
                if suggested_root is not None:
                    matched_req = candidate
                    break
            if matched_req is not None and suggested_root is not None:
                unresolved.add(
                    UnresolvedImport(
                        source=source_item.path,
                        line=stmt.start_line,
                        requested=matched_req,
                        reason="possible_missing_source_root",
                        suggested_source_root=suggested_root,
                    )
                )
                continue

        if index.is_namespace(base_module, source_item.root_idx, is_relative=is_relative):
            unresolved.add(
                UnresolvedImport(
                    source=source_item.path,
                    line=stmt.start_line,
                    requested=submod,
                    reason="missing_module",
                )
            )
            continue

        if is_relative or index.is_known_top_level(base_module):
            unresolved.add(
                UnresolvedImport(
                    source=source_item.path,
                    line=stmt.start_line,
                    requested=base_module,
                    reason="missing_module",
                )
            )


def _resolve_concrete_or_ns_target(
    source_item: _IndexedFile,
    stmt: ImportStatement,
    target_module: str,
    is_relative: bool,
    index: _ModuleIndex,
    edges: set[ImportEdge],
    unresolved: set[UnresolvedImport],
) -> None:
    """Resolve a module path that may be concrete, namespace, external, or missing."""
    target_file, is_ambiguous = index.resolve_target(
        target_module,
        source_item.root_idx,
        is_relative=is_relative,
    )
    if target_file is not None:
        _record_resolved_target(
            source_path=source_item.path,
            target_item=target_file,
            stmt=stmt,
            module_name=target_module,
            is_ambiguous=is_ambiguous,
            edges=edges,
            unresolved=unresolved,
        )
        return

    if index.is_namespace(target_module, source_item.root_idx, is_relative=is_relative):
        # Namespace packages have no backing file: no edge and no warning.
        return

    if not is_relative:
        excluded_target = index.find_repo_root_excluded(target_module)
        if excluded_target is not None:
            _record_resolved_target(
                source_path=source_item.path,
                target_item=excluded_target,
                stmt=stmt,
                module_name=target_module,
                is_ambiguous=False,
                edges=edges,
                unresolved=unresolved,
            )
            return

        suggested_root = index.find_missing_source_root(target_module)
        if suggested_root is not None:
            unresolved.add(
                UnresolvedImport(
                    source=source_item.path,
                    line=stmt.start_line,
                    requested=target_module,
                    reason="possible_missing_source_root",
                    suggested_source_root=suggested_root,
                )
            )
            return

    if is_relative or index.is_known_top_level(target_module):
        unresolved.add(
            UnresolvedImport(
                source=source_item.path,
                line=stmt.start_line,
                requested=target_module,
                reason="missing_module",
            )
        )


def _record_resolved_target(
    source_path: str,
    target_item: _IndexedFile,
    stmt: ImportStatement,
    module_name: str,
    is_ambiguous: bool,
    edges: set[ImportEdge],
    unresolved: set[UnresolvedImport],
) -> None:
    """Emit an ImportEdge (dropping self-edges), block excluded targets, and flag ambiguity."""
    if target_item.path == source_path:
        return

    if target_item.is_excluded:
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=module_name,
                reason="excluded_import",
                target_path=target_item.path,
            )
        )
        return

    edges.add(
        ImportEdge(
            source=source_path,
            target=target_item.path,
            line=stmt.start_line,
            end_line=stmt.end_line,
            type_checking_only=stmt.type_checking_only,
            function_local=stmt.function_local,
        )
    )
    if is_ambiguous:
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=module_name,
                reason="ambiguous_module",
            )
        )


class PythonImportResolver:
    """`ImportResolver` adapter wrapping the deterministic Python import resolver."""

    language: str = "python"

    def resolve(
        self,
        files: Iterable[ParsedFile],
        source_roots: Sequence[str] = (".",),
        excluded_paths: Sequence[str] = (),
        *,
        project_context: object | None = None,
    ) -> ResolutionResult:
        """Resolve static Python imports across parsed files without filesystem access."""
        if project_context is not None:
            raise TypeError(
                f"PythonImportResolver does not accept project_context, got {type(project_context).__name__}."
            )
        return resolve_imports(
            files,
            source_roots=source_roots,
            excluded_paths=excluded_paths,
        )


register_resolver(PythonImportResolver())
