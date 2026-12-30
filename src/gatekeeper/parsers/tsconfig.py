"""Pure, deterministic parser for TypeScript `tsconfig.json` (JSONC) files.

Never executes Node/tsc or reads `node_modules`. Operates strictly on an
in-memory mapping of repository-relative POSIX paths to raw bytes.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import PurePosixPath
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

_GLOB_META_CHARS = frozenset("*?")
_DEFAULT_EXCLUDES = ("node_modules", "bower_components", "jspm_packages")


class _TsConfigModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class TsPathAlias(_TsConfigModel):
    """A single `compilerOptions.paths` mapping anchored to its effective base dir."""

    pattern: str
    targets: tuple[str, ...]
    base_dir: str


class TsConfig(_TsConfigModel):
    """Resolved representation of a single `tsconfig*.json` file."""

    path: str
    base_dir: str
    base_url: str | None = None
    paths: tuple[TsPathAlias, ...] = ()
    files: tuple[str, ...] | None = None
    include: tuple[str, ...] | None = None
    exclude: tuple[str, ...] = ()
    references: tuple[str, ...] = ()
    extends: tuple[str, ...] = ()
    understood: bool = True
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def includes_file(self, rel_path: str) -> bool:
        """Return True if repo-relative POSIX `rel_path` is included by this config.

        Follows TypeScript precedence:
        1. Explicit `files` entries always match (even if matched by `exclude`).
        2. Effective `include` is `self.include` if specified, else `()` when
           `self.files` is specified (e.g., Vite root `"files": []`), else `("**/*",)`
           anchored to `self.base_dir`.
        3. Entries matching `exclude` (or default `node_modules` when `exclude` is
           omitted) are excluded.
        """
        norm = _normalize_rel_path(rel_path)
        if norm is None:
            return False

        if self.files is not None and norm in self.files:
            return True

        if self.include is not None:
            include_patterns = self.include
        elif self.files is not None:
            include_patterns = ()
        else:
            default_pat = "**/*" if self.base_dir == "." else f"{self.base_dir}/**/*"
            include_patterns = (default_pat,)

        if not include_patterns:
            return False

        if not any(_match_ts_pattern(norm, pat) for pat in include_patterns):
            return False

        if any(_match_ts_pattern(norm, pat) for pat in self.exclude):
            return False

        return True

    def match_path_alias(self, specifier: str) -> tuple[TsPathAlias, str] | None:
        """Return the winning `(alias, matched_wildcard)` for `specifier`, or None.

        Follows TypeScript `paths` matching: exact match wins over wildcard
        match; among wildcard matches, the longest prefix before `*` wins
        (tie-breaking by longest suffix, then declaration order).
        """
        if not self.paths:
            return None

        best_wildcard: tuple[int, int, int, TsPathAlias, str] | None = None
        for idx, alias in enumerate(self.paths):
            pattern = alias.pattern
            if "*" not in pattern:
                if specifier == pattern:
                    return alias, ""
                continue

            prefix, sep, suffix = pattern.partition("*")
            if "*" in suffix:
                # TypeScript allows at most one '*' in a paths pattern.
                continue
            if not sep:
                continue
            if (
                len(specifier) >= len(prefix) + len(suffix)
                and specifier.startswith(prefix)
                and specifier.endswith(suffix)
            ):
                mid_end = len(specifier) - len(suffix) if suffix else len(specifier)
                matched = specifier[len(prefix) : mid_end]
                score = (len(prefix), len(suffix), -idx)
                if best_wildcard is None or score > best_wildcard[:3]:
                    best_wildcard = (score[0], score[1], score[2], alias, matched)

        if best_wildcard is not None:
            return best_wildcard[3], best_wildcard[4]
        return None


class TsConfigSet(_TsConfigModel):
    """Collection of all loaded `tsconfig*.json` files and their diagnostics."""

    configs: dict[str, TsConfig] = Field(default_factory=dict)
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    @property
    def has_errors(self) -> bool:
        """Return True if any config could not be fully understood."""
        return bool(self.errors) or any(not cfg.understood for cfg in self.configs.values())

    def config_for_file(self, rel_path: str) -> TsConfig | None:
        """Select the `TsConfig` that actually includes `rel_path`.

        Follows `references` from enclosing solution-style configs (such as
        Vite's root `tsconfig.json` with `"files": []` and `"references"`).
        """
        norm = _normalize_rel_path(rel_path)
        if norm is None or not self.configs:
            return None

        referenced_paths: set[str] = set()
        for cfg in self.configs.values():
            for ref in cfg.references:
                referenced_paths.add(ref)

        matching: list[TsConfig] = [
            cfg for cfg in self.configs.values() if cfg.includes_file(norm)
        ]
        if not matching:
            return None

        def _sort_key(cfg: TsConfig) -> tuple[int, int, int, str]:
            depth = 0 if cfg.base_dir == "." else len(PurePosixPath(cfg.base_dir).parts)
            explicit_file_match = 1 if (cfg.files is not None and norm in cfg.files) else 0
            is_referenced = 1 if cfg.path in referenced_paths else 0
            return (-explicit_file_match, -depth, -is_referenced, cfg.path)

        matching.sort(key=_sort_key)
        return matching[0]

    def config_errors_for_file(self, rel_path: str) -> tuple[str, ...]:
        """Return config errors affecting `rel_path` (including broken enclosing/referenced configs)."""
        norm = _normalize_rel_path(rel_path)
        if norm is None:
            return self.errors

        relevant: list[str] = []
        matched = self.config_for_file(norm)
        if matched is not None and not matched.understood:
            relevant.extend(matched.errors)

        # Also check enclosing tsconfig.json files (and their reference chains)
        # in case a broken solution config prevented locating the real leaf config.
        enclosing_dirs = _ancestor_dirs(norm)
        visited: set[str] = set()
        stack: list[str] = []
        for cfg in self.configs.values():
            if cfg.base_dir in enclosing_dirs and cfg.path not in visited:
                stack.append(cfg.path)
                visited.add(cfg.path)

        while stack:
            cfg_path = stack.pop()
            cfg = self.configs.get(cfg_path)
            if cfg is None:
                continue
            if not cfg.understood:
                if matched is None or cfg.path == matched.path or cfg.base_dir in enclosing_dirs:
                    relevant.extend(cfg.errors)
            for ref in cfg.references:
                if ref not in visited:
                    visited.add(ref)
                    stack.append(ref)

        return tuple(dict.fromkeys(relevant))


def strip_jsonc(text: str) -> str:
    """Strip UTF-8 BOM, `//` and `/* */` comments, and trailing commas from JSONC.

    String literals (including escaped quotes and backslashes) are preserved
    verbatim. Raises `ValueError` for unterminated block comments.
    """
    if text.startswith("\ufeff"):
        text = text[1:]

    out: list[str] = []
    n = len(text)
    i = 0
    in_string = False

    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if ch == '"':
                in_string = False
            i += 1
            continue

        if ch == '"':
            in_string = True
            out.append(ch)
            i += 1
            continue

        if ch == "/" and i + 1 < n:
            nxt = text[i + 1]
            if nxt == "/":
                i += 2
                while i < n and text[i] not in ("\n", "\r"):
                    i += 1
                continue
            if nxt == "*":
                end = text.find("*/", i + 2)
                if end == -1:
                    raise ValueError("Unterminated block comment in JSONC.")
                # Preserve newlines for clearer json.JSONDecodeError line numbers.
                newlines = text[i : end + 2].count("\n")
                if newlines:
                    out.append("\n" * newlines)
                i = end + 2
                continue

        out.append(ch)
        i += 1

    # Remove trailing commas before '}' or ']' outside string literals.
    no_comments = "".join(out)
    cleaned: list[str] = []
    m = len(no_comments)
    j = 0
    in_string = False
    while j < m:
        ch = no_comments[j]
        if in_string:
            cleaned.append(ch)
            if ch == "\\" and j + 1 < m:
                cleaned.append(no_comments[j + 1])
                j += 2
                continue
            if ch == '"':
                in_string = False
            j += 1
            continue

        if ch == '"':
            in_string = True
            cleaned.append(ch)
            j += 1
            continue

        if ch == ",":
            k = j + 1
            while k < m and no_comments[k] in (" ", "\t", "\n", "\r"):
                k += 1
            if k < m and no_comments[k] in ("}", "]"):
                j += 1
                continue

        cleaned.append(ch)
        j += 1

    return "".join(cleaned)


@dataclass(frozen=True)
class _RawMergedConfig:
    base_url: str | None
    paths: tuple[tuple[str, tuple[str, ...]], ...] | None
    paths_owner_dir: str | None
    files: tuple[str, ...] | None
    include: tuple[str, ...] | None
    exclude: tuple[str, ...] | None
    references: tuple[str, ...]
    extends: tuple[str, ...]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]


def load_tsconfigs(config_files: Mapping[str, bytes]) -> TsConfigSet:
    """Parse all provided `tsconfig*.json` files, following `extends` and `references`.

    Keys in `config_files` must be repo-relative POSIX paths (e.g. `"tsconfig.json"`).
    """
    normalized_files: dict[str, bytes] = {}
    for raw_path, content in config_files.items():
        norm = _normalize_rel_path(raw_path)
        if norm is not None:
            normalized_files[norm] = content

    cache: dict[str, TsConfig] = {}
    global_errors: list[str] = []
    global_warnings: list[str] = []

    def _resolve_one(cfg_path: str, stack: tuple[str, ...]) -> TsConfig:
        if cfg_path in cache:
            return cache[cfg_path]
        base_dir = _dir_of(cfg_path)

        if cfg_path in stack:
            msg = f"{cfg_path}: circular tsconfig extends chain: {' -> '.join((*stack, cfg_path))}"
            return TsConfig(
                path=cfg_path,
                base_dir=base_dir,
                understood=False,
                errors=(msg,),
            )

        raw_bytes = normalized_files.get(cfg_path)
        if raw_bytes is None:
            msg = f"{cfg_path}: referenced or extended config file was not found in repository"
            return TsConfig(
                path=cfg_path,
                base_dir=base_dir,
                understood=False,
                errors=(msg,),
            )

        merged = _parse_raw_config(
            cfg_path=cfg_path,
            raw_bytes=raw_bytes,
            available_paths=normalized_files,
            resolve_extends=lambda ext_path: _resolve_raw(ext_path, (*stack, cfg_path)),
        )
        paths_base = merged.base_url if merged.base_url is not None else (merged.paths_owner_dir or base_dir)
        aliases = tuple(
            TsPathAlias(pattern=pat, targets=targets, base_dir=paths_base)
            for pat, targets in (merged.paths or ())
        )

        if merged.exclude is not None:
            effective_exclude = merged.exclude
        else:
            effective_exclude = tuple(
                _anchor_pattern(base_dir, d) for d in _DEFAULT_EXCLUDES
            )

        cfg = TsConfig(
            path=cfg_path,
            base_dir=base_dir,
            base_url=merged.base_url,
            paths=aliases,
            files=merged.files,
            include=merged.include,
            exclude=effective_exclude,
            references=merged.references,
            extends=merged.extends,
            understood=not merged.errors,
            errors=merged.errors,
            warnings=merged.warnings,
        )
        cache[cfg_path] = cfg
        return cfg

    raw_cache: dict[str, _RawMergedConfig] = {}

    def _resolve_raw(cfg_path: str, stack: tuple[str, ...]) -> _RawMergedConfig:
        if cfg_path in raw_cache:
            return raw_cache[cfg_path]
        if cfg_path in stack:
            msg = f"{cfg_path}: circular tsconfig extends chain: {' -> '.join((*stack, cfg_path))}"
            return _RawMergedConfig(
                base_url=None,
                paths=None,
                paths_owner_dir=None,
                files=None,
                include=None,
                exclude=None,
                references=(),
                extends=(),
                errors=(msg,),
                warnings=(),
            )
        raw_bytes = normalized_files.get(cfg_path)
        if raw_bytes is None:
            msg = f"{cfg_path}: extended config file was not found in repository"
            return _RawMergedConfig(
                base_url=None,
                paths=None,
                paths_owner_dir=None,
                files=None,
                include=None,
                exclude=None,
                references=(),
                extends=(),
                errors=(msg,),
                warnings=(),
            )
        merged = _parse_raw_config(
            cfg_path=cfg_path,
            raw_bytes=raw_bytes,
            available_paths=normalized_files,
            resolve_extends=lambda ext_path: _resolve_raw(ext_path, (*stack, cfg_path)),
        )
        raw_cache[cfg_path] = merged
        return merged

    # Parse every discovered config file.
    for cfg_path in sorted(normalized_files):
        cfg = _resolve_one(cfg_path, ())
        global_errors.extend(cfg.errors)
        global_warnings.extend(cfg.warnings)

    # Validate reference targets and detect reference cycles.
    for cfg_path in sorted(list(cache)):
        cfg = cache[cfg_path]
        extra_errors: list[str] = []
        for ref_path in cfg.references:
            if ref_path not in normalized_files:
                extra_errors.append(
                    f"{cfg_path}: referenced tsconfig {ref_path!r} was not found in repository"
                )
        if extra_errors:
            updated = cfg.model_copy(
                update={
                    "understood": False,
                    "errors": tuple(dict.fromkeys((*cfg.errors, *extra_errors))),
                }
            )
            cache[cfg_path] = updated
            global_errors.extend(extra_errors)

    _detect_reference_cycles(cache, global_errors)

    return TsConfigSet(
        configs=dict(sorted(cache.items())),
        errors=tuple(dict.fromkeys(global_errors)),
        warnings=tuple(dict.fromkeys(global_warnings)),
    )


def _detect_reference_cycles(
    configs: dict[str, TsConfig],
    global_errors: list[str],
) -> None:
    """Detect cycles in tsconfig `references` and mark participating configs ununderstood."""
    visited: set[str] = set()
    active: list[str] = []
    active_set: set[str] = set()
    cycle_msgs: dict[str, list[str]] = {}

    def _dfs(path: str) -> None:
        if path in active_set:
            start = active.index(path)
            cycle = (*active[start:], path)
            msg = f"Circular tsconfig references chain: {' -> '.join(cycle)}"
            for node in cycle[:-1]:
                cycle_msgs.setdefault(node, []).append(msg)
            return
        if path in visited:
            return
        cfg = configs.get(path)
        if cfg is None:
            return
        visited.add(path)
        active.append(path)
        active_set.add(path)
        for ref in cfg.references:
            _dfs(ref)
        active.pop()
        active_set.remove(path)

    for path in sorted(configs):
        _dfs(path)

    for node, msgs in cycle_msgs.items():
        cfg = configs[node]
        configs[node] = cfg.model_copy(
            update={
                "understood": False,
                "errors": tuple(dict.fromkeys((*cfg.errors, *msgs))),
            }
        )
        global_errors.extend(msgs)


def _parse_raw_config(
    cfg_path: str,
    raw_bytes: bytes,
    available_paths: Mapping[str, bytes],
    resolve_extends: Any,
) -> _RawMergedConfig:
    """Decode, strip JSONC, parse, and merge `extends` for one tsconfig file."""
    base_dir = _dir_of(cfg_path)
    errors: list[str] = []
    warnings: list[str] = []

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return _RawMergedConfig(
            base_url=None,
            paths=None,
            paths_owner_dir=None,
            files=None,
            include=None,
            exclude=None,
            references=(),
            extends=(),
            errors=(f"{cfg_path}: invalid UTF-8 encoding: {exc}",),
            warnings=(),
        )

    try:
        cleaned = strip_jsonc(text)
        data = json.loads(cleaned)
    except (ValueError, json.JSONDecodeError) as exc:
        return _RawMergedConfig(
            base_url=None,
            paths=None,
            paths_owner_dir=None,
            files=None,
            include=None,
            exclude=None,
            references=(),
            extends=(),
            errors=(f"{cfg_path}: invalid JSON/JSONC: {exc}",),
            warnings=(),
        )

    if not isinstance(data, dict):
        return _RawMergedConfig(
            base_url=None,
            paths=None,
            paths_owner_dir=None,
            files=None,
            include=None,
            exclude=None,
            references=(),
            extends=(),
            errors=(f"{cfg_path}: top-level tsconfig value must be a JSON object",),
            warnings=(),
        )

    # Parse `extends` (string or TS 5+ array of strings).
    raw_extends = data.get("extends")
    extends_list: list[str] = []
    if raw_extends is not None:
        if isinstance(raw_extends, str):
            extends_list = [raw_extends]
        elif isinstance(raw_extends, list) and all(isinstance(x, str) for x in raw_extends):
            extends_list = list(raw_extends)
        else:
            errors.append(f"{cfg_path}: 'extends' must be a string or array of strings")

    merged_base_url: str | None = None
    merged_paths: tuple[tuple[str, tuple[str, ...]], ...] | None = None
    merged_paths_owner: str | None = None
    merged_files: tuple[str, ...] | None = None
    merged_include: tuple[str, ...] | None = None
    merged_exclude: tuple[str, ...] | None = None

    for ext in extends_list:
        resolved_ext = _resolve_extends_target(base_dir, ext, available_paths)
        if resolved_ext is None:
            if ext.startswith(("./", "../")) or ext in (".", ".."):
                errors.append(f"{cfg_path}: extended config {ext!r} could not be resolved inside repository")
            else:
                errors.append(
                    f"{cfg_path}: package extends {ext!r} is not supported (node_modules is not inspected)"
                )
            continue
        parent: _RawMergedConfig = resolve_extends(resolved_ext)
        errors.extend(parent.errors)
        warnings.extend(parent.warnings)
        if parent.base_url is not None:
            merged_base_url = parent.base_url
        if parent.paths is not None:
            merged_paths = parent.paths
            merged_paths_owner = parent.paths_owner_dir
        if parent.files is not None:
            merged_files = parent.files
        if parent.include is not None:
            merged_include = parent.include
        if parent.exclude is not None:
            merged_exclude = parent.exclude

    # Parse `compilerOptions`.
    raw_compiler = data.get("compilerOptions")
    if raw_compiler is not None and not isinstance(raw_compiler, dict):
        errors.append(f"{cfg_path}: 'compilerOptions' must be a JSON object")
        raw_compiler = None

    if raw_compiler is not None:
        raw_base_url = raw_compiler.get("baseUrl")
        if raw_base_url is not None:
            if not isinstance(raw_base_url, str) or not raw_base_url.strip():
                errors.append(f"{cfg_path}: 'compilerOptions.baseUrl' must be a non-empty string")
            else:
                joined_base = _join_posix_path(base_dir, raw_base_url)
                if joined_base is None:
                    errors.append(
                        f"{cfg_path}: 'compilerOptions.baseUrl' ({raw_base_url!r}) escapes repository root"
                    )
                else:
                    merged_base_url = joined_base

        raw_paths = raw_compiler.get("paths")
        if raw_paths is not None:
            if not isinstance(raw_paths, dict):
                errors.append(f"{cfg_path}: 'compilerOptions.paths' must be a JSON object")
            else:
                parsed_paths: list[tuple[str, tuple[str, ...]]] = []
                paths_ok = True
                for pat, targets in raw_paths.items():
                    if (
                        not isinstance(pat, str)
                        or not isinstance(targets, list)
                        or not all(isinstance(t, str) for t in targets)
                    ):
                        errors.append(
                            f"{cfg_path}: 'compilerOptions.paths[{pat!r}]' must map string to array of strings"
                        )
                        paths_ok = False
                        continue
                    parsed_paths.append((pat, tuple(targets)))
                if paths_ok:
                    merged_paths = tuple(parsed_paths)
                    merged_paths_owner = base_dir

    # Parse `files`.
    raw_files = data.get("files")
    if raw_files is not None:
        if not isinstance(raw_files, list) or not all(isinstance(x, str) for x in raw_files):
            errors.append(f"{cfg_path}: 'files' must be an array of strings")
        else:
            norm_files: list[str] = []
            for entry in raw_files:
                joined = _join_posix_path(base_dir, entry)
                if joined is not None:
                    norm_files.append(joined)
            merged_files = tuple(norm_files)

    # Parse `include`.
    raw_include = data.get("include")
    if raw_include is not None:
        if not isinstance(raw_include, list) or not all(isinstance(x, str) for x in raw_include):
            errors.append(f"{cfg_path}: 'include' must be an array of strings")
        else:
            merged_include = tuple(_anchor_pattern(base_dir, pat) for pat in raw_include)

    # Parse `exclude`.
    raw_exclude = data.get("exclude")
    if raw_exclude is not None:
        if not isinstance(raw_exclude, list) or not all(isinstance(x, str) for x in raw_exclude):
            errors.append(f"{cfg_path}: 'exclude' must be an array of strings")
        else:
            merged_exclude = tuple(_anchor_pattern(base_dir, pat) for pat in raw_exclude)

    # Parse `references`.
    raw_refs = data.get("references")
    references: list[str] = []
    if raw_refs is not None:
        if not isinstance(raw_refs, list):
            errors.append(f"{cfg_path}: 'references' must be an array of objects with 'path'")
        else:
            for item in raw_refs:
                if not isinstance(item, dict) or not isinstance(item.get("path"), str):
                    errors.append(f"{cfg_path}: each entry in 'references' must have a string 'path'")
                    continue
                ref_raw = item["path"]
                resolved_ref = _resolve_reference_target(base_dir, ref_raw, available_paths)
                if resolved_ref is None:
                    errors.append(
                        f"{cfg_path}: reference {ref_raw!r} could not be resolved inside repository"
                    )
                else:
                    references.append(resolved_ref)

    return _RawMergedConfig(
        base_url=merged_base_url,
        paths=merged_paths,
        paths_owner_dir=merged_paths_owner,
        files=merged_files,
        include=merged_include,
        exclude=merged_exclude,
        references=tuple(dict.fromkeys(references)),
        extends=tuple(extends_list),
        errors=tuple(dict.fromkeys(errors)),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def _resolve_extends_target(
    base_dir: str,
    specifier: str,
    available_paths: Mapping[str, bytes],
) -> str | None:
    if not (specifier.startswith(("./", "../")) or specifier in (".", "..")):
        return None
    joined = _join_posix_path(base_dir, specifier)
    if joined is None:
        return None
    candidates = [joined]
    if not joined.endswith(".json"):
        candidates.append(f"{joined}.json")
    candidates.append(f"{joined}/tsconfig.json" if joined != "." else "tsconfig.json")
    candidates.append(f"{joined}/jsconfig.json" if joined != "." else "jsconfig.json")
    for cand in candidates:
        if cand in available_paths:
            return cand
    return None


def _resolve_reference_target(
    base_dir: str,
    specifier: str,
    available_paths: Mapping[str, bytes],
) -> str | None:
    joined = _join_posix_path(base_dir, specifier)
    if joined is None:
        return None
    if joined in available_paths:
        return joined
    if not joined.endswith(".json"):
        for name in ("tsconfig.json", "jsconfig.json"):
            nested = name if joined == "." else f"{joined}/{name}"
            if nested in available_paths:
                return nested
        as_json = f"{joined}.json"
        if as_json in available_paths:
            return as_json
    return None


def _dir_of(rel_path: str) -> str:
    parent = PurePosixPath(rel_path).parent.as_posix()
    return parent or "."


def _ancestor_dirs(rel_path: str) -> set[str]:
    dirs: set[str] = set()
    curr = PurePosixPath(rel_path).parent
    while True:
        posix = curr.as_posix()
        dirs.add(posix or ".")
        if posix in ("", "."):
            break
        curr = curr.parent
    return dirs


def _normalize_rel_path(path: str) -> str | None:
    """Normalize a relative POSIX path, returning None if absolute or escaping root."""
    if not path or "\\" in path:
        return None
    if path.startswith("/"):
        return None
    parts: list[str] = []
    for seg in path.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if not parts:
                return None
            parts.pop()
        else:
            parts.append(seg)
    return "/".join(parts) if parts else "."


def _join_posix_path(base_dir: str, rel: str) -> str | None:
    """Join a relative path onto `base_dir` without touching the filesystem."""
    rel_clean = rel.replace("\\", "/")
    if rel_clean.startswith("/"):
        return None
    if base_dir in ("", "."):
        return _normalize_rel_path(rel_clean)
    return _normalize_rel_path(f"{base_dir}/{rel_clean}")


def _anchor_pattern(base_dir: str, pattern: str) -> str:
    """Anchor a tsconfig `include`/`exclude` glob pattern to `base_dir`."""
    pat = pattern.replace("\\", "/").rstrip("/")
    while pat.startswith("./"):
        pat = pat[2:]
    if not pat:
        pat = "**/*"
    if base_dir not in ("", "."):
        combined = f"{base_dir}/{pat}"
    else:
        combined = pat

    # Collapse '.' and '..' segments while preserving glob segments.
    parts: list[str] = []
    for seg in combined.split("/"):
        if seg in ("", "."):
            continue
        if seg == "..":
            if parts:
                parts.pop()
            else:
                # Pattern escapes repo root; keep leading '..' so it won't falsely match.
                parts.append(seg)
        else:
            parts.append(seg)
    normalized = "/".join(parts) if parts else "**/*"

    # In TypeScript, a pattern with no glob chars and no file extension matches as a directory.
    last_seg = normalized.rsplit("/", 1)[-1]
    has_glob = any(ch in _GLOB_META_CHARS for ch in normalized)
    if not has_glob and "." not in last_seg:
        return f"{normalized}/**/*"
    return normalized


@lru_cache(maxsize=512)
def _compile_ts_pattern(pattern: str) -> re.Pattern[str]:
    """Compile an anchored tsconfig glob pattern to regex."""
    segments = pattern.split("/")
    regex: list[str] = [r"\A"]
    last_idx = len(segments) - 1
    for idx, seg in enumerate(segments):
        if seg == "**":
            if idx == 0 and last_idx == 0:
                regex.append(r"[^/]+(?:/[^/]+)*")
            elif idx == 0:
                regex.append(r"(?:[^/]+/)*")
            elif idx == last_idx:
                regex.append(r"/[^/]+(?:/[^/]+)*")
            else:
                regex.append(r"/(?:[^/]+/)*")
            continue

        if idx > 0 and segments[idx - 1] != "**":
            regex.append(r"/")

        for ch in seg:
            if ch == "*":
                regex.append(r"[^/]*")
            elif ch == "?":
                regex.append(r"[^/]")
            else:
                regex.append(re.escape(ch))

    regex.append(r"\Z")
    return re.compile("".join(regex))


def _match_ts_pattern(rel_path: str, pattern: str) -> bool:
    return _compile_ts_pattern(pattern).match(rel_path) is not None
