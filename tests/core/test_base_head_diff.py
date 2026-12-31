"""Unit tests for `GitTreeEntry` classification and `BaseHeadDiff`."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

import gatekeeper.core.git_repo as git_repo
from gatekeeper.core.git_repo import GitRepoError, GitTreeEntry, open_base_head_diff


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        shell=False,
    )


def _init_two_branch_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "same.py").write_text("y = 2\n", encoding="utf-8")
    (repo / "a[b].py").write_text("z = 1\n", encoding="utf-8")
    (repo / "ab.py").write_text("w = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")

    _git(repo, "checkout", "-b", "feature")
    (repo / "a.py").write_text("x = 99\n", encoding="utf-8")
    (repo / "a[b].py").write_text("z = 2\n", encoding="utf-8")
    (repo / "ab.py").write_text("w = 2\n", encoding="utf-8")
    (repo / "added.py").write_text("k = 3\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "feature changes")
    return repo


class TestGitTreeEntryClassification:
    def test_regular_file(self) -> None:
        entry = GitTreeEntry(mode="100644", obj_type="blob", sha="abc", path="a.py")
        assert entry.is_regular_file is True
        assert entry.is_symlink is False
        assert entry.is_submodule is False

    def test_symlink(self) -> None:
        entry = GitTreeEntry(mode="120000", obj_type="blob", sha="abc", path="link.py")
        assert entry.is_regular_file is False
        assert entry.is_symlink is True
        assert entry.is_submodule is False

    def test_submodule_by_mode_or_obj_type(self) -> None:
        by_mode = GitTreeEntry(mode="160000", obj_type="tree", sha="abc", path="sub")
        by_type = GitTreeEntry(mode="040000", obj_type="commit", sha="abc", path="sub")
        for entry in (by_mode, by_type):
            assert entry.is_regular_file is False
            assert entry.is_symlink is False
            assert entry.is_submodule is True


class TestBaseHeadDiff:
    def test_read_both_batches_and_caches_blobs(
        self,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        repo = _init_two_branch_repo(tmp_path)
        diff = open_base_head_diff(repo, "main")

        cat_file_calls = 0
        real_run_git = git_repo._run_git

        def spy_run_git(root: Path, args: list[str], *, stdin_bytes: bytes | None = None) -> bytes:
            nonlocal cat_file_calls
            if args[:2] == ["cat-file", "--batch"]:
                cat_file_calls += 1
            return real_run_git(root, args, stdin_bytes=stdin_bytes)

        monkeypatch.setattr(git_repo, "_run_git", spy_run_git)

        base_map, head_map = diff.read_both(("a.py", "same.py"), ("a.py", "same.py"))
        assert cat_file_calls == 1
        assert base_map["a.py"] == b"x = 1\n"
        assert head_map["a.py"] == b"x = 99\n"
        assert base_map["same.py"] == head_map["same.py"] == b"y = 2\n"

        # Repeated reads hit the internal SHA cache with zero extra git calls.
        assert diff.read_file("head", "a.py") == b"x = 99\n"
        assert diff.read_paths("base", ("same.py", "a.py")) == {
            "same.py": b"y = 2\n",
            "a.py": b"x = 1\n",
        }
        assert cat_file_calls == 1

        # Reading a brand-new uncached path fetches once.
        assert diff.read_file("head", "added.py") == b"k = 3\n"
        assert cat_file_calls == 2

    def test_changed_files_and_literal_diffs(self, tmp_path: Path) -> None:
        repo = _init_two_branch_repo(tmp_path)
        diff = open_base_head_diff(repo, "main")
        assert diff.changed_files() == (
            ("a.py", "modified"),
            ("a[b].py", "modified"),
            ("ab.py", "modified"),
            ("added.py", "added"),
        )
        diffs = diff.read_diffs(["a[b].py"])
        assert list(diffs.keys()) == ["a[b].py"]
        assert "+z = 2" in diffs["a[b].py"]
        assert "w = 2" not in diffs["a[b].py"]

    def test_rejects_invalid_ref_and_non_top_level(self, tmp_path: Path) -> None:
        repo = _init_two_branch_repo(tmp_path)
        sub = repo / "sub"
        sub.mkdir()
        with pytest.raises(GitRepoError):
            open_base_head_diff(repo, "-bad-ref")
        with pytest.raises(GitRepoError):
            open_base_head_diff(sub, "main")
        with pytest.raises(GitRepoError):
            open_base_head_diff(tmp_path, "main")
