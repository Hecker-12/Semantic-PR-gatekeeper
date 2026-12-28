"""External repository cloning, pinning, dataset loading, and temp worktree helpers."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from benchmarks.schemas import CaseMeta, RepoEntry, RepoManifest

BENCHMARKS_DIR = Path(__file__).resolve().parent
REPO_ROOT = BENCHMARKS_DIR.parent
DEFAULT_REPOS_DIR = Path.home() / ".cache" / "gatekeeper-benchmarks" / "repos"
DEFAULT_MANIFEST_PATH = BENCHMARKS_DIR / "repos.json"
DEFAULT_CASES_DIR = BENCHMARKS_DIR / "cases"


class BenchmarkRepoError(RuntimeError):
    """Raised when a pinned repository or patch cannot be prepared."""


def _run_git(
    args: list[str],
    *,
    cwd: Path | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd is not None else None,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if check and proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip()
        raise BenchmarkRepoError(f"git {' '.join(args)} failed ({proc.returncode}): {detail}")
    return proc


def load_manifest(manifest_path: Path = DEFAULT_MANIFEST_PATH) -> RepoManifest:
    """Load and strictly validate `benchmarks/repos.json`."""
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    return RepoManifest.model_validate(raw)


def load_cases(
    cases_dir: Path = DEFAULT_CASES_DIR,
    *,
    split: str = "all",
) -> tuple[CaseMeta, ...]:
    """Load and validate benchmark cases sorted by `case_id`."""
    if not cases_dir.exists():
        return ()
    cases: list[CaseMeta] = []
    for meta_path in sorted(cases_dir.glob("*/meta.json")):
        raw = json.loads(meta_path.read_text(encoding="utf-8"))
        meta = CaseMeta.model_validate(raw)
        patch_path = meta_path.parent / meta.patch_file
        if not patch_path.exists() or not patch_path.is_file():
            raise BenchmarkRepoError(f"Missing patch file for case {meta.case_id!r}: {patch_path}")
        if split == "all" or meta.split == split:
            cases.append(meta)
    cases.sort(key=lambda c: c.case_id)
    return tuple(cases)


def compute_dataset_hash(
    cases_dir: Path = DEFAULT_CASES_DIR,
    cases: tuple[CaseMeta, ...] | None = None,
) -> str:
    """Compute a deterministic SHA-256 hash over case metadata and patch bytes."""
    selected = cases if cases is not None else load_cases(cases_dir, split="all")
    hasher = hashlib.sha256()
    for meta in sorted(selected, key=lambda c: c.case_id):
        hasher.update(meta.case_id.encode("utf-8"))
        hasher.update(b"\0")
        canonical_meta = json.dumps(
            meta.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
        hasher.update(canonical_meta)
        hasher.update(b"\0")
        patch_path = cases_dir / meta.case_id / meta.patch_file
        hasher.update(patch_path.read_bytes().replace(b"\r\n", b"\n"))
        hasher.update(b"\n")
    return hasher.hexdigest()


def ensure_cloned_repo(entry: RepoEntry, repos_dir: Path = DEFAULT_REPOS_DIR) -> Path:
    """Ensure `entry` is cloned outside this repo tree and contains its pinned commit."""
    resolved_repos_dir = repos_dir.resolve()
    try:
        resolved_repos_dir.relative_to(REPO_ROOT.resolve())
    except ValueError:
        pass
    else:
        raise BenchmarkRepoError(
            f"External repos dir must be outside {REPO_ROOT}: {resolved_repos_dir}"
        )

    resolved_repos_dir.mkdir(parents=True, exist_ok=True)
    repo_dir = resolved_repos_dir / entry.id

    if not repo_dir.exists():
        _run_git(["clone", "--depth", "1", entry.url, str(repo_dir)])

    check = _run_git(["cat-file", "-e", f"{entry.commit}^{{commit}}"], cwd=repo_dir, check=False)
    if check.returncode != 0:
        _run_git(["fetch", "--depth", "1", "origin", entry.commit], cwd=repo_dir)
        check = _run_git(
            ["cat-file", "-e", f"{entry.commit}^{{commit}}"], cwd=repo_dir, check=False
        )
        if check.returncode != 0:
            raise BenchmarkRepoError(
                f"Pinned commit {entry.commit} not found in {repo_dir} ({entry.url})."
            )
    return repo_dir


@contextmanager
def prepare_case_worktree(
    repo_dir: Path,
    meta: CaseMeta,
    patch_path: Path,
) -> Iterator[Path]:
    """Create a temporary detached worktree at `base_commit`, apply and commit `patch_path`."""
    tmp_parent = Path(tempfile.mkdtemp(prefix=f"gk-bench-{meta.case_id}-"))
    worktree_dir = tmp_parent / "repo"
    added = False
    try:
        _run_git(
            ["worktree", "add", "--detach", str(worktree_dir), meta.base_commit],
            cwd=repo_dir,
        )
        added = True

        _run_git(
            ["apply", "--index", "--whitespace=nowarn", str(patch_path.resolve())],
            cwd=worktree_dir,
        )
        _run_git(
            [
                "-c",
                "user.name=Gatekeeper Benchmark",
                "-c",
                "user.email=benchmark@local.invalid",
                "commit",
                "--no-gpg-sign",
                "-m",
                meta.pr_title,
            ],
            cwd=worktree_dir,
        )
        yield worktree_dir
    finally:
        if added:
            _run_git(
                ["worktree", "remove", "--force", str(worktree_dir)],
                cwd=repo_dir,
                check=False,
            )
            _run_git(["worktree", "prune"], cwd=repo_dir, check=False)
        shutil.rmtree(tmp_parent, ignore_errors=True)


def extract_unified_diff(worktree_dir: Path, base_commit: str) -> str:
    """Return the unified diff between `base_commit` and `HEAD`."""
    proc = _run_git(
        ["diff", "--no-ext-diff", "--no-color", f"{base_commit}..HEAD"],
        cwd=worktree_dir,
    )
    return proc.stdout


def extract_changed_files_and_diffs(
    worktree_dir: Path,
    base_commit: str,
) -> tuple[tuple[tuple[str, str], ...], dict[str, str]]:
    """Return `((path, status), ...)` and per-file unified diffs between `base_commit` and `HEAD`."""
    status_proc = _run_git(
        ["diff", "--no-ext-diff", "--no-color", "--name-status", "--no-renames", f"{base_commit}..HEAD"],
        cwd=worktree_dir,
    )
    changed: list[tuple[str, str]] = []
    status_map = {"A": "added", "M": "modified", "D": "deleted", "T": "modified"}
    for line in status_proc.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        code = parts[0][:1]
        path = parts[-1].replace("\\", "/")
        changed.append((path, status_map.get(code, "modified")))

    file_diffs: dict[str, str] = {}
    for path, _ in changed:
        diff_proc = _run_git(
            ["diff", "--no-ext-diff", "--no-color", f"{base_commit}..HEAD", "--", f":(literal){path}"],
            cwd=worktree_dir,
        )
        file_diffs[path] = diff_proc.stdout

    return tuple(sorted(changed)), file_diffs
