"""Safe, read-only Git object access for `gatekeeper check --base`."""

from __future__ import annotations

import subprocess
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path


class GitRepoError(Exception):
    """Raised when git is unavailable or repository refs/objects cannot be read."""


@dataclass(frozen=True)
class GitTreeEntry:
    """A single entry parsed from `git ls-tree -r -z`."""

    mode: str
    obj_type: str
    sha: str
    path: str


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
