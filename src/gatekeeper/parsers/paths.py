"""Pure POSIX path, anchored glob, and TS/JS extension helpers.

Shared across `parsers/` and `core/` with zero parser, Pydantic, or YAML
dependencies. All operations are deterministic and filesystem-free.
"""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import PurePosixPath

TS_JS_CHECKED_EXTS: tuple[str, ...] = (".ts", ".tsx", ".js", ".jsx")
TS_JS_UNSUPPORTED_EXTS: tuple[str, ...] = (".mjs", ".cjs", ".mts", ".cts")
TS_JS_UNCHECKED_CODE_EXTS: tuple[str, ...] = (".d.ts", *TS_JS_UNSUPPORTED_EXTS)


def dir_of_posix(rel_path: str) -> str:
    """Return the POSIX parent directory of `rel_path`, or `'.'` at repo root."""
    parent = PurePosixPath(rel_path).parent.as_posix()
    return parent or "."


def normalize_posix_path(path: str) -> tuple[str | None, bool]:
    """Normalize a POSIX path without filesystem access.

    Returns `(normalized_path, escaped_root)`. `normalized_path` is `None` when
    `..` traversal escapes above the repository root.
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


def normalize_strict_rel_path(path: str) -> str | None:
    """Normalize a repo-relative POSIX path, rejecting empty, `\\`, leading `/`, or escapes."""
    if not path or "\\" in path or path.startswith("/"):
        return None
    normalized, _ = normalize_posix_path(path)
    return normalized


def join_posix_path(
    base_dir: str,
    rel: str,
    *,
    allow_leading_slash: bool = True,
) -> tuple[str | None, bool]:
    """Join `rel` onto repo-relative POSIX `base_dir` case-sensitively."""
    if rel.startswith("/"):
        if not allow_leading_slash:
            return None, False
        return normalize_posix_path(rel.lstrip("/"))
    if base_dir in ("", "."):
        return normalize_posix_path(rel)
    return normalize_posix_path(f"{base_dir}/{rel}")


def _compile_glob_segment(segment: str) -> str:
    """Translate a single non-'**' glob segment into regex matching within one segment."""
    parts: list[str] = []
    for ch in segment:
        if ch == "*":
            parts.append(r"[^/]*")
        elif ch == "?":
            parts.append(r"[^/]")
        else:
            parts.append(re.escape(ch))
    return "".join(parts)


@lru_cache(maxsize=512)
def compile_anchored_glob(pattern: str) -> re.Pattern[str]:
    """Compile an anchored POSIX glob pattern into a regex (collapsing consecutive `**`)."""
    raw_segments = pattern.split("/")
    collapsed: list[str] = []
    for seg in raw_segments:
        if seg == "**" and collapsed and collapsed[-1] == "**":
            continue
        collapsed.append(seg)

    if collapsed == ["**"]:
        return re.compile(r"\A[^/]+(?:/[^/]+)*\Z")

    regex_parts: list[str] = [r"\A"]
    last_idx = len(collapsed) - 1
    for idx, seg in enumerate(collapsed):
        if seg == "**":
            if idx == 0:
                regex_parts.append(r"(?:[^/]+/)*")
            elif idx == last_idx:
                regex_parts.append(r"/[^/]+(?:/[^/]+)*")
            else:
                regex_parts.append(r"/(?:[^/]+/)*")
        else:
            if idx > 0 and collapsed[idx - 1] != "**":
                regex_parts.append(r"/")
            regex_parts.append(_compile_glob_segment(seg))

    regex_parts.append(r"\Z")
    return re.compile("".join(regex_parts))


def is_ts_js_checked_path(rel_path: str) -> bool:
    """Return True for `.ts`, `.tsx`, `.js`, `.jsx` paths excluding `.d.ts` declarations."""
    lower = rel_path.lower()
    return lower.endswith(TS_JS_CHECKED_EXTS) and not lower.endswith(".d.ts")


def ts_js_suffix(path: str) -> str:
    """Return lowercased suffix, recognizing `.d.ts` before `.ts`."""
    lower = path.lower()
    if lower.endswith(".d.ts"):
        return ".d.ts"
    return PurePosixPath(path).suffix.lower()
