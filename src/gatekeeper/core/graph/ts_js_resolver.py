"""Deterministic intra-repository TypeScript/JavaScript import resolver.

Pure and filesystem-free: all path lookups are case-sensitive POSIX string
matches (even on Windows) so behavior matches Linux CI and avoids silent
casing bugs.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from pathlib import PurePosixPath

from gatekeeper.core.graph.base import register_resolver
from gatekeeper.core.graph.models import ImportEdge, ResolutionResult, UnresolvedImport
from gatekeeper.parsers import ImportStatement, ParsedFile, TsConfig, TsConfigSet

_CHECKED_EXTS: tuple[str, ...] = (".ts", ".tsx", ".js", ".jsx")
_CHECKED_EXT_SET: frozenset[str] = frozenset(_CHECKED_EXTS)
_UNCHECKED_CODE_EXTS: tuple[str, ...] = (".d.ts", ".mjs", ".cjs", ".mts", ".cts")
_UNCHECKED_CODE_EXT_SET: frozenset[str] = frozenset(_UNCHECKED_CODE_EXTS)

ASSET_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".css",
        ".scss",
        ".sass",
        ".less",
        ".styl",
        ".json",
        ".jsonc",
        ".json5",
        ".svg",
        ".png",
        ".jpg",
        ".jpeg",
        ".gif",
        ".webp",
        ".avif",
        ".ico",
        ".bmp",
        ".tiff",
        ".tif",
        ".woff",
        ".woff2",
        ".ttf",
        ".otf",
        ".eot",
        ".mp3",
        ".mp4",
        ".webm",
        ".ogg",
        ".wav",
        ".txt",
        ".md",
    }
)

_EXTERNAL_SCHEMES: tuple[str, ...] = ("node:", "http:", "https:", "data:")


def _strip_import_suffix(specifier: str) -> str:
    """Strip Vite/bundler `?query` and `#hash` suffixes while preserving `#subpath` imports."""
    q_idx = specifier.find("?")
    h_idx = specifier.find("#")
    cut: int | None = None
    if q_idx > 0:
        cut = q_idx
    if h_idx > 0 and (cut is None or h_idx < cut):
        cut = h_idx
    return specifier[:cut] if cut is not None else specifier


def _is_relative_specifier(spec: str) -> bool:
    return spec in (".", "..") or spec.startswith(("./", "../"))


def _is_alias_like_prefix(spec: str) -> bool:
    """Return True for `@/...` or `~/...` alias patterns (excluding `@scope/pkg`)."""
    return spec.startswith(("@/", "~/"))


def _match_workspace_package(spec: str, workspace_packages: frozenset[str]) -> str | None:
    """Return the matched local workspace package name if `spec` targets one."""
    if not workspace_packages:
        return None
    if spec in workspace_packages:
        return spec
    for pkg in sorted(workspace_packages, key=len, reverse=True):
        if spec.startswith(f"{pkg}/"):
            return pkg
    return None


def _normalize_posix(path: str) -> tuple[str | None, bool]:
    """Normalize a POSIX path without filesystem access.

    Returns `(normalized_path, escaped_root)`. `normalized_path` is `None` when
    the path escapes above the repository root.
    """
    parts: list[str] = []
    for seg in path.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if not parts:
                return None, True
            parts.pop()
        else:
            parts.append(seg)
    return ("/".join(parts) if parts else "."), False


def _join_rel(base_dir: str, rel: str) -> tuple[str | None, bool]:
    """Join `rel` onto repo-relative POSIX `base_dir` case-sensitively."""
    if rel.startswith("/"):
        return _normalize_posix(rel.lstrip("/"))
    if base_dir in ("", "."):
        return _normalize_posix(rel)
    return _normalize_posix(f"{base_dir}/{rel}")


def _dir_of(rel_path: str) -> str:
    parent = PurePosixPath(rel_path).parent.as_posix()
    return parent or "."


def _suffix_of(path: str) -> str:
    """Return lowercased suffix, recognizing `.d.ts` before `.ts`."""
    lower = path.lower()
    if lower.endswith(".d.ts"):
        return ".d.ts"
    return PurePosixPath(path).suffix.lower()


def _is_asset_path(path: str) -> bool:
    return PurePosixPath(path).suffix.lower() in ASSET_EXTENSIONS


def _lookup_candidate(
    base_candidate: str,
    *,
    force_dir: bool,
    checked_paths: set[str],
    excluded_paths: set[str],
    unchecked_paths: set[str],
) -> tuple[str, str] | None:
    """Resolve `base_candidate` case-sensitively.

    Returns `(kind, matched_path)` where `kind` is one of:
      - `"checked"`
      - `"excluded"`
      - `"asset"`
      - `"unchecked"`
    or `None` when no matching file exists in any provided set.
    """
    all_target_paths = checked_paths | excluded_paths

    def _classify_exact(cand: str) -> tuple[str, str] | None:
        if cand in checked_paths:
            return "checked", cand
        if cand in excluded_paths:
            return "excluded", cand
        if cand in unchecked_paths:
            return ("asset" if _is_asset_path(cand) else "unchecked"), cand
        return None

    if not force_dir and base_candidate != ".":
        # 1. Exact path match (checked, excluded, asset, or unchecked).
        exact = _classify_exact(base_candidate)
        if exact is not None:
            return exact

        # 2. TypeScript ESM extension mapping: `.js` -> `.ts`/`.tsx` (and `.d.ts`), `.jsx` -> `.tsx`.
        lower_cand = base_candidate.lower()
        esm_fallbacks: tuple[str, ...] = ()
        esm_unchecked_fallbacks: tuple[str, ...] = ()
        if lower_cand.endswith(".js"):
            stem = base_candidate[:-3]
            esm_fallbacks = (f"{stem}.ts", f"{stem}.tsx")
            esm_unchecked_fallbacks = (f"{stem}.d.ts",)
        elif lower_cand.endswith(".jsx"):
            stem = base_candidate[:-4]
            esm_fallbacks = (f"{stem}.tsx",)

        for fb in esm_fallbacks:
            if fb in all_target_paths:
                return ("checked" if fb in checked_paths else "excluded"), fb
        for fb in esm_unchecked_fallbacks:
            if fb in excluded_paths:
                return "excluded", fb
            if fb in unchecked_paths:
                return "unchecked", fb

        # 3. Extensionless file resolution (checked/excluded in TS extension order).
        suffix = _suffix_of(base_candidate)
        if suffix not in _CHECKED_EXT_SET and suffix not in _UNCHECKED_CODE_EXT_SET and not _is_asset_path(base_candidate):
            for ext in _CHECKED_EXTS:
                cand = f"{base_candidate}{ext}"
                if cand in all_target_paths:
                    return ("checked" if cand in checked_paths else "excluded"), cand
            for ext in _UNCHECKED_CODE_EXTS:
                cand = f"{base_candidate}{ext}"
                if cand in excluded_paths:
                    return "excluded", cand
                if cand in unchecked_paths:
                    return "unchecked", cand

    # 4. Directory `index.*` resolution.
    prefix = "" if base_candidate == "." else f"{base_candidate}/"
    for ext in _CHECKED_EXTS:
        idx_cand = f"{prefix}index{ext}"
        if idx_cand in all_target_paths:
            return ("checked" if idx_cand in checked_paths else "excluded"), idx_cand
    for ext in _UNCHECKED_CODE_EXTS:
        idx_cand = f"{prefix}index{ext}"
        if idx_cand in excluded_paths:
            return "excluded", idx_cand
        if idx_cand in unchecked_paths:
            return "unchecked", idx_cand

    return None


def _nearest_app_root(source_dir: str, app_roots: frozenset[str]) -> str | None:
    """Walk upward from `source_dir` to find the nearest enclosing dir in `app_roots`."""
    if not app_roots:
        return None
    curr = PurePosixPath(source_dir) if source_dir not in ("", ".") else PurePosixPath(".")
    while True:
        posix = curr.as_posix() or "."
        if posix in app_roots:
            return posix
        if posix == ".":
            return None
        curr = curr.parent


def resolve_ts_js_imports(
    files: Iterable[ParsedFile],
    source_roots: Sequence[str] = (".",),
    excluded_paths: Sequence[str] = (),
    *,
    tsconfigs: TsConfigSet | None = None,
    unchecked_paths: Iterable[str] = (),
    workspace_packages: Iterable[str] = (),
    app_roots: Iterable[str] = (),
) -> ResolutionResult:
    """Resolve static TS/JS imports across parsed files without touching the filesystem.

    `source_roots` is accepted for interface parity with `ImportResolver`.
    All path matching is case-sensitive POSIX string lookup.
    """
    del source_roots  # Resolution follows relative paths, tsconfig paths, and baseUrl.

    parsed_files = tuple(files)
    checked_set = {pf.path for pf in parsed_files}
    excluded_set = {p for p in excluded_paths if p not in checked_set}
    unchecked_set = {p for p in unchecked_paths if p not in checked_set and p not in excluded_set}
    workspace_pkg_set = frozenset(workspace_packages)
    app_root_set = frozenset(r.strip("/") or "." for r in app_roots)
    cfg_set = tsconfigs if tsconfigs is not None else TsConfigSet()

    edges: set[ImportEdge] = set()
    unresolved: set[UnresolvedImport] = set()
    asset_imports = 0

    for pf in parsed_files:
        file_cfg = cfg_set.config_for_file(pf.path)
        file_cfg_errors = cfg_set.config_errors_for_file(pf.path)
        for err in file_cfg_errors:
            unresolved.add(
                UnresolvedImport(
                    source=pf.path,
                    line=1,
                    requested=_extract_config_ref(err),
                    reason="tsconfig_error",
                    detail=err,
                )
            )

        has_broken_config = bool(file_cfg_errors)
        src_dir = _dir_of(pf.path)

        for stmt in pf.imports:
            outcome = _resolve_statement(
                source_path=pf.path,
                source_dir=src_dir,
                stmt=stmt,
                file_cfg=file_cfg,
                has_broken_config=has_broken_config,
                checked_paths=checked_set,
                excluded_paths=excluded_set,
                unchecked_paths=unchecked_set,
                workspace_packages=workspace_pkg_set,
                app_roots=app_root_set,
                edges=edges,
                unresolved=unresolved,
            )
            if outcome == "asset":
                asset_imports += 1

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
                u.detail or "",
            ),
        )
    )
    return ResolutionResult(
        edges=sorted_edges,
        unresolved=sorted_unresolved,
        asset_imports=asset_imports,
    )


def _extract_config_ref(error_message: str) -> str:
    """Pull the leading config filename prefix from a tsconfig error message if present."""
    if ":" in error_message:
        prefix = error_message.split(":", 1)[0].strip()
        if prefix.endswith(".json"):
            return prefix
    return "tsconfig.json"


def _record_match(
    source_path: str,
    stmt: ImportStatement,
    kind: str,
    target_path: str,
    edges: set[ImportEdge],
    unresolved: set[UnresolvedImport],
) -> str:
    if kind == "asset":
        return "asset"
    if target_path == source_path:
        return "self"
    if kind == "excluded":
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=stmt.module,
                reason="excluded_import",
                target_path=target_path,
            )
        )
        return "excluded"
    if kind == "unchecked":
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=stmt.module,
                reason="unchecked_extension",
                target_path=target_path,
            )
        )
        return "unchecked"

    edges.add(
        ImportEdge(
            source=source_path,
            target=target_path,
            line=stmt.start_line,
            end_line=stmt.end_line,
            type_checking_only=stmt.type_checking_only,
            function_local=stmt.function_local,
        )
    )
    return "edge"


def _resolve_statement(
    *,
    source_path: str,
    source_dir: str,
    stmt: ImportStatement,
    file_cfg: TsConfig | None,
    has_broken_config: bool,
    checked_paths: set[str],
    excluded_paths: set[str],
    unchecked_paths: set[str],
    workspace_packages: frozenset[str],
    app_roots: frozenset[str],
    edges: set[ImportEdge],
    unresolved: set[UnresolvedImport],
) -> str | None:
    raw_spec = stmt.module
    clean_spec = _strip_import_suffix(raw_spec)
    if not clean_spec:
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=raw_spec,
                reason="missing_module",
            )
        )
        return "unresolved"

    # Built-in / URL schemes are always external.
    if clean_spec.startswith(_EXTERNAL_SCHEMES):
        return "external"

    force_dir = clean_spec in (".", "..") or clean_spec.endswith("/")
    spec_no_slash = clean_spec.rstrip("/") if clean_spec not in (".", "..") else clean_spec

    # 1. Relative imports (`./...`, `../...`, `.`, `..`).
    if _is_relative_specifier(clean_spec):
        cand, escaped = _join_rel(source_dir, spec_no_slash)
        if escaped or cand is None:
            unresolved.add(
                UnresolvedImport(
                    source=source_path,
                    line=stmt.start_line,
                    requested=raw_spec,
                    reason="relative_above_root",
                )
            )
            return "unresolved"
        hit = _lookup_candidate(
            cand,
            force_dir=force_dir,
            checked_paths=checked_paths,
            excluded_paths=excluded_paths,
            unchecked_paths=unchecked_paths,
        )
        if hit is not None:
            return _record_match(source_path, stmt, hit[0], hit[1], edges, unresolved)
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=raw_spec,
                reason="missing_module",
            )
        )
        return "unresolved"

    # 2. Leading `/` root-absolute imports (always local, never silently external).
    # Asset extensions fall back to `<nearest_app_root>/public/<path>`.
    if clean_spec.startswith("/"):
        cand, escaped = _normalize_posix(spec_no_slash.lstrip("/"))
        if not escaped and cand is not None:
            hit = _lookup_candidate(
                cand,
                force_dir=force_dir,
                checked_paths=checked_paths,
                excluded_paths=excluded_paths,
                unchecked_paths=unchecked_paths,
            )
            if hit is not None:
                return _record_match(source_path, stmt, hit[0], hit[1], edges, unresolved)

            if not force_dir and _is_asset_path(cand):
                app_dir = _nearest_app_root(source_dir, app_roots)
                if app_dir is not None:
                    pub_base = "public" if app_dir == "." else f"{app_dir}/public"
                    pub_cand = f"{pub_base}/{cand}"
                    if pub_cand in excluded_paths:
                        return _record_match(
                            source_path, stmt, "excluded", pub_cand, edges, unresolved
                        )
                    if pub_cand in unchecked_paths:
                        return _record_match(
                            source_path, stmt, "asset", pub_cand, edges, unresolved
                        )
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=raw_spec,
                reason="missing_module",
            )
        )
        return "unresolved"

    # 3. Node.js `#...` subpath imports (never silently external).
    if clean_spec.startswith("#"):
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=raw_spec,
                reason="unresolved_subpath_import",
            )
        )
        return "unresolved"

    # 4. tsconfig `compilerOptions.paths` match.
    if file_cfg is not None:
        alias_match = file_cfg.match_path_alias(clean_spec)
        if alias_match is not None:
            alias, wildcard = alias_match
            for target_pat in alias.targets:
                mapped = target_pat.replace("*", wildcard)
                mapped_force_dir = mapped in (".", "..") or mapped.endswith("/")
                mapped_no_slash = mapped.rstrip("/") if mapped not in (".", "..") else mapped
                cand, escaped = _join_rel(alias.base_dir, mapped_no_slash)
                if escaped or cand is None:
                    continue
                hit = _lookup_candidate(
                    cand,
                    force_dir=mapped_force_dir,
                    checked_paths=checked_paths,
                    excluded_paths=excluded_paths,
                    unchecked_paths=unchecked_paths,
                )
                if hit is not None:
                    return _record_match(source_path, stmt, hit[0], hit[1], edges, unresolved)
            unresolved.add(
                UnresolvedImport(
                    source=source_path,
                    line=stmt.start_line,
                    requested=raw_spec,
                    reason="alias_config_error" if has_broken_config else "missing_module",
                )
            )
            return "unresolved"

        # 5. tsconfig `compilerOptions.baseUrl` lookup (only resolves if file exists).
        if file_cfg.base_url is not None:
            cand, escaped = _join_rel(file_cfg.base_url, spec_no_slash)
            if not escaped and cand is not None:
                hit = _lookup_candidate(
                    cand,
                    force_dir=force_dir,
                    checked_paths=checked_paths,
                    excluded_paths=excluded_paths,
                    unchecked_paths=unchecked_paths,
                )
                if hit is not None:
                    return _record_match(source_path, stmt, hit[0], hit[1], edges, unresolved)

    # 6. Unmatched `@/...` or `~/...` alias prefixes (never silently external).
    if _is_alias_like_prefix(clean_spec):
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=raw_spec,
                reason="alias_config_error" if has_broken_config else "missing_module",
            )
        )
        return "unresolved"

    # 7. Local workspace package names (never silently external).
    matched_ws = _match_workspace_package(clean_spec, workspace_packages)
    if matched_ws is not None:
        unresolved.add(
            UnresolvedImport(
                source=source_path,
                line=stmt.start_line,
                requested=raw_spec,
                reason="workspace_package_unresolved",
                detail=f"Matches local workspace package '{matched_ws}'",
            )
        )
        return "unresolved"

    # 8. Remaining bare specifiers are treated as external npm packages.
    return "external"


class TsJsImportResolver:
    """`ImportResolver` adapter for TypeScript and JavaScript."""

    def __init__(self, language: str = "typescript") -> None:
        self._language = language

    @property
    def language(self) -> str:
        return self._language

    def resolve(
        self,
        files: Iterable[ParsedFile],
        source_roots: Sequence[str] = (".",),
        excluded_paths: Sequence[str] = (),
        *,
        tsconfigs: TsConfigSet | None = None,
        unchecked_paths: Iterable[str] = (),
        workspace_packages: Iterable[str] = (),
        app_roots: Iterable[str] = (),
    ) -> ResolutionResult:
        """Resolve static TS/JS imports across parsed files without filesystem access."""
        return resolve_ts_js_imports(
            files,
            source_roots=source_roots,
            excluded_paths=excluded_paths,
            tsconfigs=tsconfigs,
            unchecked_paths=unchecked_paths,
            workspace_packages=workspace_packages,
            app_roots=app_roots,
        )


register_resolver(TsJsImportResolver("typescript"))
register_resolver(TsJsImportResolver("javascript"))
