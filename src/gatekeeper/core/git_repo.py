"""Safe, read-only Git object access for `gatekeeper check --base`."""

from __future__ import annotations

import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


class GitRepoError(Exception):
    """Raised when git is unavailable or repository refs/objects cannot be read."""


@dataclass(frozen=True)
class GitTreeEntry:
    """A single entry parsed from `git ls-tree -r -z`."""

    mode: str
    obj_type: str
    sha: str
    path: str

    @property
    def is_submodule(self) -> bool:
        """Return True for gitlink/submodule entries."""
        return self.mode == "160000" or self.obj_type == "commit"

    @property
    def is_symlink(self) -> bool:
        """Return True for symbolic link entries."""
        return self.mode == "120000"

    @property
    def is_regular_file(self) -> bool:
        """Return True for regular blob file entries (excluding symlinks and submodules)."""
        return self.obj_type == "blob" and self.mode != "120000"


@dataclass
class BaseHeadDiff:
    """Read-only merge-base vs HEAD view encapsulating git plumbing and blob caching."""

    root: Path
    base_sha: str
    head_sha: str
    merge_base_sha: str
    base_entries: tuple[GitTreeEntry, ...]
    head_entries: tuple[GitTreeEntry, ...]
    base_by_path: dict[str, GitTreeEntry]
    head_by_path: dict[str, GitTreeEntry]
    _blob_cache: dict[str, bytes] = field(default_factory=dict, repr=False)

    def _table(self, side: Literal["base", "head"]) -> dict[str, GitTreeEntry]:
        return self.base_by_path if side == "base" else self.head_by_path

    def _ensure_cached(self, entries: Iterable[GitTreeEntry]) -> None:
        missing_shas = [
            entry.sha for entry in entries if entry.sha not in self._blob_cache
        ]
        if missing_shas:
            self._blob_cache.update(read_blobs(self.root, missing_shas))

    def read_file(self, side: Literal["base", "head"], path: str) -> bytes:
        """Read a single regular-file blob from `side` using the internal SHA cache."""
        entry = self._table(side)[path]
        self._ensure_cached((entry,))
        return self._blob_cache[entry.sha]

    def read_paths(
        self,
        side: Literal["base", "head"],
        paths: Iterable[str],
    ) -> dict[str, bytes]:
        """Batch-read blobs by repo-relative path from `side` using the internal SHA cache."""
        table = self._table(side)
        path_list = list(dict.fromkeys(paths))
        self._ensure_cached(table[p] for p in path_list)
        return {p: self._blob_cache[table[p].sha] for p in path_list}

    def read_both(
        self,
        base_paths: Iterable[str],
        head_paths: Iterable[str],
    ) -> tuple[dict[str, bytes], dict[str, bytes]]:
        """Batch-read blobs for both sides in at most one `git cat-file --batch` call."""
        base_list = list(dict.fromkeys(base_paths))
        head_list = list(dict.fromkeys(head_paths))
        entries = [
            *(self.base_by_path[p] for p in base_list),
            *(self.head_by_path[p] for p in head_list),
        ]
        self._ensure_cached(entries)
        base_map = {p: self._blob_cache[self.base_by_path[p].sha] for p in base_list}
        head_map = {p: self._blob_cache[self.head_by_path[p].sha] for p in head_list}
        return base_map, head_map

    def changed_files(self) -> tuple[tuple[str, Literal["added", "modified", "deleted"]], ...]:
        """List files changed between merge-base and HEAD without rename tracking."""
        return list_changed_files(self.root, self.merge_base_sha, self.head_sha)

    def read_diffs(self, paths: Sequence[str], *, context_lines: int = 3) -> dict[str, str]:
        """Read unified diffs strictly for the given literal paths between merge-base and HEAD."""
        return read_unified_diff(
            self.root,
            self.merge_base_sha,
            self.head_sha,
            paths,
            context_lines=context_lines,
        )


def open_base_head_diff(root: Path, base: str) -> BaseHeadDiff:
    """Validate `base`, resolve merge-base(<base>, HEAD), and load both git trees."""
    validate_git_ref(base)
    ensure_repo_top_level(root)
    base_sha = resolve_commit(root, base)
    head_sha = resolve_commit(root, "HEAD")
    merge_base_sha = find_merge_base(root, base_sha, head_sha)
    base_entries = list_tree_entries(root, merge_base_sha)
    head_entries = list_tree_entries(root, head_sha)
    return BaseHeadDiff(
        root=root,
        base_sha=base_sha,
        head_sha=head_sha,
        merge_base_sha=merge_base_sha,
        base_entries=base_entries,
        head_entries=head_entries,
        base_by_path={entry.path: entry for entry in base_entries},
        head_by_path={entry.path: entry for entry in head_entries},
    )


def validate_git_ref(ref: str) -> str:
    """Validate that a user-supplied git ref is non-empty and cannot act as a CLI flag."""
    if not ref or not ref.strip():
        raise GitRepoError("Base ref must be a non-empty string.")
    if ref.startswith("-"):
        raise GitRepoError(f"Invalid base ref {ref!r}: refs starting with '-' are rejected.")
    if "\x00" in ref:
        raise GitRepoError("Invalid base ref: contains null byte.")
    return ref


def _run_git(root: Path, args: list[str], *, stdin_bytes: bytes | None = None) -> bytes:
    """Execute a git subcommand without a shell and return raw stdout bytes."""
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), *args],
            input=stdin_bytes,
            capture_output=True,
            shell=False,
            check=False,
        )
    except FileNotFoundError as exc:
        raise GitRepoError("git executable was not found in PATH.") from exc
    except OSError as exc:
        raise GitRepoError(f"Failed to invoke git: {exc}") from exc

    if proc.returncode != 0:
        stderr_msg = proc.stderr.decode("utf-8", errors="replace").strip()
        raise GitRepoError(
            stderr_msg or f"git command {' '.join(args)} failed with code {proc.returncode}"
        )
    return proc.stdout


def ensure_repo_top_level(root: Path) -> None:
    """Verify that `root` is the top-level directory of a git working tree."""
    in_tree = _run_git(root, ["rev-parse", "--is-inside-work-tree"]).decode(
        "utf-8", errors="replace"
    ).strip()
    if in_tree != "true":
        raise GitRepoError(f"Path {root} is not inside a git work tree.")

    top_level_raw = _run_git(root, ["rev-parse", "--show-toplevel"]).decode(
        "utf-8", errors="replace"
    ).strip()
    if Path(top_level_raw).resolve() != root.resolve():
        raise GitRepoError(
            f"When --base is specified, --path ({root}) must be the repository top level ({top_level_raw})."
        )


def resolve_commit(root: Path, ref: str) -> str:
    """Resolve a git ref safely to a commit SHA."""
    if ref != "HEAD":
        validate_git_ref(ref)
    out = _run_git(
        root,
        ["rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
    )
    sha = out.decode("ascii", errors="strict").strip()
    if not sha:
        raise GitRepoError(f"Could not resolve commit for ref {ref!r}.")
    return sha


def find_merge_base(root: Path, base_sha: str, head_sha: str) -> str:
    """Return the merge-base commit SHA between `base_sha` and `head_sha`."""
    out = _run_git(root, ["merge-base", base_sha, head_sha])
    sha = out.decode("ascii", errors="strict").strip()
    if not sha:
        raise GitRepoError(
            f"No merge-base found between {base_sha} and {head_sha} (shallow clone or unrelated histories)."
        )
    return sha


def list_tree_entries(root: Path, commit_sha: str) -> tuple[GitTreeEntry, ...]:
    """List recursive tree entries at `commit_sha` using `git ls-tree -r -z`."""
    raw = _run_git(root, ["ls-tree", "-r", "-z", commit_sha])
    entries: list[GitTreeEntry] = []
    for record in raw.split(b"\x00"):
        if not record:
            continue
        meta_bytes, sep, path_bytes = record.partition(b"\t")
        if not sep:
            raise GitRepoError("Malformed git ls-tree output record.")
        meta_parts = meta_bytes.decode("ascii", errors="strict").split(" ")
        if len(meta_parts) != 3:
            raise GitRepoError(f"Unexpected ls-tree metadata: {meta_bytes!r}")
        mode, obj_type, sha = meta_parts
        rel_path = path_bytes.decode("utf-8", errors="surrogateescape")
        entries.append(
            GitTreeEntry(mode=mode, obj_type=obj_type, sha=sha, path=rel_path)
        )
    return tuple(entries)


def read_blobs(root: Path, shas: Iterable[str]) -> dict[str, bytes]:
    """Batch-read blob objects by SHA using `git cat-file --batch`."""
    unique_shas = list(dict.fromkeys(shas))
    if not unique_shas:
        return {}

    stdin_payload = "".join(f"{sha}\n" for sha in unique_shas).encode("ascii")
    raw = _run_git(root, ["cat-file", "--batch"], stdin_bytes=stdin_payload)

    result: dict[str, bytes] = {}
    pos = 0
    for expected_sha in unique_shas:
        nl = raw.find(b"\n", pos)
        if nl == -1:
            raise GitRepoError(f"Truncated cat-file header for {expected_sha}.")
        header = raw[pos:nl].decode("ascii", errors="replace")
        if header.endswith(" missing"):
            raise GitRepoError(f"Missing git object: {header}")
        header_parts = header.split(" ")
        if len(header_parts) != 3:
            raise GitRepoError(f"Unexpected cat-file header: {header!r}")
        obj_sha, obj_type, size_str = header_parts
        if obj_type != "blob":
            raise GitRepoError(f"Expected blob object for {obj_sha}, got {obj_type!r}.")
        size = int(size_str)
        data_start = nl + 1
        data_end = data_start + size
        if data_end > len(raw):
            raise GitRepoError(f"Truncated blob payload for {obj_sha}.")
        result[obj_sha] = raw[data_start:data_end]
        pos = data_end + 1  # skip trailing newline separator

    return result


def _validate_commit_arg(commit: str) -> str:
    """Validate a commit SHA/ref passed to `git diff` cannot act as a CLI option."""
    if not commit or not commit.strip():
        raise GitRepoError("Commit ref must be a non-empty string.")
    if commit.startswith("-"):
        raise GitRepoError(f"Invalid commit ref {commit!r}: refs starting with '-' are rejected.")
    if "\x00" in commit:
        raise GitRepoError("Invalid commit ref: contains null byte.")
    return commit


def _run_git_literal(root: Path, args: list[str]) -> bytes:
    """Execute git with `--literal-pathspecs` so filenames are never treated as patterns."""
    return _run_git(root, ["--literal-pathspecs", *args])


def list_changed_files(
    root: Path,
    base_sha: str,
    head_sha: str,
) -> tuple[tuple[str, Literal["added", "modified", "deleted"]], ...]:
    """List all changed files between two commits without rename tracking."""
    base = _validate_commit_arg(base_sha)
    head = _validate_commit_arg(head_sha)
    raw = _run_git_literal(
        root,
        ["diff", "--name-status", "-z", "--no-renames", "--no-ext-diff", "--no-textconv", base, head],
    )
    tokens = raw.split(b"\x00")
    changes: list[tuple[str, Literal["added", "modified", "deleted"]]] = []
    idx = 0
    while idx < len(tokens):
        status_bytes = tokens[idx]
        if not status_bytes:
            idx += 1
            continue
        if idx + 1 >= len(tokens):
            raise GitRepoError("Malformed git diff --name-status output.")
        status_code = status_bytes.decode("ascii", errors="replace")[:1]
        path = tokens[idx + 1].decode("utf-8", errors="surrogateescape")
        if status_code == "A":
            change: Literal["added", "modified", "deleted"] = "added"
        elif status_code == "D":
            change = "deleted"
        else:
            change = "modified"
        changes.append((path, change))
        idx += 2

    changes.sort(key=lambda item: item[0])
    return tuple(changes)


def _split_diff_by_file(diff_text: str, expected_paths: Sequence[str]) -> dict[str, str]:
    """Split a `git diff --no-renames` stream into per-file sections."""
    if not diff_text:
        return {}
    if len(expected_paths) == 1:
        return {expected_paths[0]: diff_text}

    result: dict[str, str] = {}
    expected_set = set(expected_paths)
    current_path: str | None = None
    current_lines: list[str] = []

    def _flush() -> None:
        nonlocal current_path, current_lines
        if current_path is not None and current_lines:
            result[current_path] = "".join(current_lines)
        current_path = None
        current_lines = []

    for line in diff_text.splitlines(keepends=True):
        if line.startswith("diff --git "):
            _flush()
            payload = line[len("diff --git ") :].rstrip("\r\n")
            matched_path: str | None = None
            if payload.startswith("a/"):
                rest = payload[2:]
                sep_idx = rest.find(" b/")
                if sep_idx != -1:
                    left = rest[:sep_idx]
                    right = rest[sep_idx + 3 :]
                    if left == right and left in expected_set:
                        matched_path = left
            current_path = matched_path
            if current_path is not None:
                current_lines = [line]
        elif current_path is not None:
            current_lines.append(line)

    _flush()
    return result


def _is_tricky_diff_path(path: str) -> bool:
    """Return True if a path could make `diff --git a/X b/X` header parsing ambiguous."""
    return (
        "\n" in path
        or "\r" in path
        or " b/" in path
        or '"' in path
        or path.startswith(" ")
        or path.endswith(" ")
    )


def read_unified_diff(
    root: Path,
    base_sha: str,
    head_sha: str,
    paths: Sequence[str],
    *,
    context_lines: int = 3,
) -> dict[str, str]:
    """Read unified diffs strictly for the given literal paths.

    Uses `--literal-pathspecs` so glob/magic syntax in filenames can never pull
    in unintended (e.g., sensitive) files.
    """
    if not paths:
        return {}
    base = _validate_commit_arg(base_sha)
    head = _validate_commit_arg(head_sha)
    if context_lines < 0:
        raise GitRepoError("context_lines must be non-negative.")

    base_args = [
        "-c",
        "core.quotepath=false",
        "diff",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--no-color",
        f"-U{context_lines}",
        base,
        head,
        "--",
    ]

    unique_paths = list(dict.fromkeys(paths))
    simple_paths: list[str] = []
    single_paths: list[str] = []
    for p in unique_paths:
        if _is_tricky_diff_path(p):
            single_paths.append(p)
        else:
            simple_paths.append(p)

    diffs: dict[str, str] = {}

    # Batch simple paths while staying well under Windows CreateProcess limits.
    batch: list[str] = []
    batch_chars = 0
    for path in simple_paths:
        path_len = len(path) + 4
        if batch and (len(batch) >= 40 or batch_chars + path_len > 8_000):
            raw = _run_git_literal(root, [*base_args, *batch])
            parsed = _split_diff_by_file(raw.decode("utf-8", errors="replace"), batch)
            diffs.update(parsed)
            batch = []
            batch_chars = 0
        batch.append(path)
        batch_chars += path_len

    if batch:
        raw = _run_git_literal(root, [*base_args, *batch])
        parsed = _split_diff_by_file(raw.decode("utf-8", errors="replace"), batch)
        diffs.update(parsed)

    for path in single_paths:
        raw = _run_git_literal(root, [*base_args, path])
        text = raw.decode("utf-8", errors="replace")
        if text:
            diffs[path] = text

    return diffs
