"""Integration tests for `gatekeeper check --base <ref>` using temporary git repos."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

import gatekeeper.cli.main as cli_main
from gatekeeper.core.check import CheckError, run_check
from gatekeeper.core.graph import FileBlastRadius

runner = CliRunner()

STANDARD_ARCH = """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  api:
    paths: ["routes/**"]
  services:
    paths: ["services/**"]
  repositories:
    paths: ["repositories/**"]
rules:
  - id: "no-api-to-db"
    check: "forbidden_import"
    description: "No API -> repositories"
    from_layer: "api"
    forbid_import: ["repositories"]
    severity: "blocking"
  - id: "no-cycles"
    check: "circular_dependency"
    description: "No cycles"
    severity: "blocking"
"""


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        shell=False,
        check=True,
    )
    return proc.stdout.strip()


def _init_repo(tmp_path: Path, files: dict[str, str], branch: str = "main") -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    _git(repo, "init", "-b", branch)
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    _commit_files(repo, files, "initial commit")
    return repo


def _commit_files(repo: Path, files: dict[str, str], message: str) -> str:
    for rel, content in files.items():
        dest = repo / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def test_base_diff_hides_moved_lines_and_counts_duplicate_violations(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "def save(): pass\n",
            "routes/views.py": "from repositories import db\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")

    # Move pre-existing violation down by 5 lines -> must be hidden.
    _commit_files(
        repo,
        {"routes/views.py": "\n" * 5 + "from repositories import db\n"},
        "move line",
    )
    moved_res = run_check(repo, base="main")
    assert moved_res.evaluation.passed is True
    assert moved_res.evaluation.findings == ()
    assert moved_res.preexisting_hidden == 1

    # Add a second identical violation in the same file -> reported as new.
    _commit_files(
        repo,
        {
            "routes/views.py": (
                "\n" * 5
                + "from repositories import db\n"
                + "from repositories import db\n"
            )
        },
        "add duplicate violation",
    )
    dup_res = run_check(repo, base="main")
    assert dup_res.evaluation.passed is False
    assert dup_res.preexisting_hidden == 1
    assert [(f.rule_id, f.path, f.line) for f in dup_res.evaluation.findings] == [
        ("no-api-to-db", "routes/views.py", 7),
    ]


def test_base_diff_ignores_uncommitted_working_tree_changes(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "def save(): pass\n",
            "routes/ok.py": "x = 1\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(repo, {"routes/ok.py": "x = 2\n"}, "clean change")

    # Dirty tracked file, untracked broken file, and dirty config must all be ignored.
    (repo / "routes" / "ok.py").write_text("from repositories import db\n", encoding="utf-8")
    (repo / "routes" / "dirty_untracked.py").write_text("def broken(:\n", encoding="utf-8")
    (repo / "architecture.yaml").write_text("invalid: [\n", encoding="utf-8")

    result = run_check(repo, base="main")
    assert result.evaluation.passed is True
    assert result.evaluation.findings == ()
    assert result.preexisting_hidden == 0


def test_base_diff_cycle_unchanged_hidden_and_grown_to_three_files_reported(
    tmp_path: Path,
) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "x = 1\n",
            "routes/ok.py": "x = 1\n",
            "services/a.py": "from services import b\n",
            "services/b.py": "from services import a\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")

    # Unchanged cycle with moved lines is hidden.
    _commit_files(repo, {"services/a.py": "\n\nfrom services import b\n"}, "shift line")
    hidden_res = run_check(repo, base="main")
    assert hidden_res.evaluation.passed is True
    assert hidden_res.evaluation.findings == ()
    assert hidden_res.preexisting_hidden == 1

    # Grow 2-file cycle (a <-> b) into 3-file cycle via new edges b -> c (line 4) and c -> a.
    _commit_files(
        repo,
        {
            "services/b.py": "\n\nfrom services import a\nfrom services import c\n",
            "services/c.py": "from services import a\n",
        },
        "grow cycle to 3 files",
    )
    grown_res = run_check(repo, base="main")
    assert grown_res.evaluation.passed is False
    assert grown_res.preexisting_hidden == 0
    assert len(grown_res.evaluation.findings) == 1

    cycle_finding = grown_res.evaluation.findings[0]
    assert cycle_finding.rule_id == "no-cycles"
    assert cycle_finding.severity == "blocking"
    assert cycle_finding.path == "services/b.py"
    assert cycle_finding.line == 4
    assert cycle_finding.related == (
        "services/b.py",
        "services/c.py",
        "services/a.py",
        "services/b.py",
    )
    assert "3 files" in cycle_finding.message


def test_base_diff_syntax_error_only_hidden_when_file_unchanged(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "x = 1\n",
            "routes/bad.py": "def broken(:\n    pass\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")

    # Unchanged broken file -> hidden.
    _commit_files(repo, {"routes/good.py": "x = 1\n"}, "unrelated change")
    unchanged_res = run_check(repo, base="main")
    assert unchanged_res.evaluation.passed is True
    assert unchanged_res.preexisting_hidden == 1

    # Modified broken file -> always reported, never hidden.
    _commit_files(repo, {"routes/bad.py": "def still_broken(:\n    return 1\n"}, "edit bad")
    edited_res = run_check(repo, base="main")
    assert edited_res.evaluation.passed is False
    assert edited_res.preexisting_hidden == 0
    assert [(f.rule_id, f.severity, f.path) for f in edited_res.evaluation.findings] == [
        ("syntax-error", "blocking", "routes/bad.py"),
    ]


def test_base_diff_validates_roots_and_layers_on_head_only(tmp_path: Path) -> None:
    # At merge-base, repositories/ has no .py file yet even though no-api-to-db references it.
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "routes/ok.py": "x = 1\n",
            "services/svc.py": "y = 2\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(repo, {"repositories/db.py": "z = 3\n"}, "add first repository file")

    result = run_check(repo, base="main")
    assert result.evaluation.passed is True
    assert result.evaluation.findings == ()


def test_base_diff_config_in_repo_and_external_config(tmp_path: Path) -> None:
    # Missing architecture.yaml in base -> CheckError.
    repo_no_cfg = _init_repo(
        tmp_path / "missing_cfg",
        {"routes/ok.py": "x = 1\n", "repositories/db.py": "y = 2\n"},
    )
    _git(repo_no_cfg, "checkout", "-b", "feature")
    _commit_files(repo_no_cfg, {"architecture.yaml": STANDARD_ARCH}, "add config in HEAD only")
    with pytest.raises(CheckError, match="merge-base"):
        run_check(repo_no_cfg, base="main")

    # Config edited in HEAD emits warning and still enforces merge-base rules.
    repo_changed = _init_repo(
        tmp_path / "changed_cfg",
        {
            "architecture.yaml": STANDARD_ARCH,
            "routes/ok.py": "x = 1\n",
            "repositories/db.py": "y = 2\n",
        },
    )
    _git(repo_changed, "checkout", "-b", "feature")
    weakened_cfg = STANDARD_ARCH.replace('severity: "blocking"', 'severity: "warning"', 1)
    _commit_files(
        repo_changed,
        {
            "architecture.yaml": weakened_cfg,
            "routes/ok.py": "from repositories import db\n",
        },
        "weaken rule and violate it",
    )
    res_changed = run_check(repo_changed, base="main")
    assert res_changed.evaluation.passed is False
    assert [(f.rule_id, f.severity) for f in res_changed.evaluation.findings] == [
        ("architecture-config-changed", "warning"),
        ("no-api-to-db", "blocking"),
    ]

    # External --config outside repo is trusted from disk with no config-changed warning.
    ext_cfg = tmp_path / "external_arch.yaml"
    ext_cfg.write_text(STANDARD_ARCH, encoding="utf-8")
    res_ext = run_check(repo_changed, config_path=ext_cfg, base="main")
    assert res_ext.evaluation.passed is False
    assert [(f.rule_id, f.severity) for f in res_ext.evaluation.findings] == [
        ("no-api-to-db", "blocking"),
    ]


def test_base_diff_git_tree_skip_rules_submodule_and_py_symlink(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "x = 1\n",
            "routes/ok.py": "x = 1\n",
            ".hidden/broken.py": "def broken(:\n",
            "__pycache__/cached.py": "def broken(:\n",
            "node_modules/mod.py": "def broken(:\n",
            "venv/pyvenv.cfg": "home = x\n",
            "venv/broken.py": "def broken(:\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    head_sha = _commit_files(repo, {"routes/new.py": "y = 2\n"}, "clean feature commit")

    # Stage a git submodule entry (mode 160000) directly in git index without needing remote clone.
    _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{head_sha},vendor/sub")
    _git(repo, "commit", "-m", "add submodule entry")

    sub_res = run_check(repo, base="main")
    assert sub_res.evaluation.passed is True
    assert "Skipped submodule directory (HEAD): vendor/sub" in sub_res.warnings
    assert "Skipped virtualenv directory (HEAD): venv" in sub_res.warnings

    # Stage a .py symlink (mode 120000) in git index -> must raise CheckError (exit 2).
    blob_sha = subprocess.run(
        ["git", "-C", str(repo), "hash-object", "-w", "--stdin"],
        input="../repositories/db.py",
        capture_output=True,
        text=True,
        shell=False,
        check=True,
    ).stdout.strip()
    _git(repo, "update-index", "--add", "--cacheinfo", f"120000,{blob_sha},routes/link.py")
    _git(repo, "commit", "-m", "add symlinked py")

    with pytest.raises(CheckError, match="120000"):
        run_check(repo, base="main")


def test_base_diff_rejects_bad_refs_subdir_orphan_and_missing_git(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "x = 1\n",
            "routes/ok.py": "x = 1\n",
        },
    )

    with pytest.raises(CheckError, match="top level"):
        run_check(repo / "routes", base="main")

    with pytest.raises(CheckError, match="starting with '-'"):
        run_check(repo, base="--cached")

    with pytest.raises(CheckError):
        run_check(repo, base="does-not-exist")

    # Orphan commit has no merge-base (same as shallow clone without common ancestor).
    _git(repo, "checkout", "--orphan", "unrelated")
    _commit_files(
        repo,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "x = 1\n",
            "routes/ok.py": "x = 1\n",
        },
        "orphan root",
    )
    with pytest.raises(CheckError):
        run_check(repo, base="main")

    # Missing git binary.
    def missing_git(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", missing_git)
    with pytest.raises(CheckError, match="git executable"):
        run_check(repo, base="main")


def test_base_diff_renamed_file_violations_appear_as_new(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "x = 1\n",
            "routes/old.py": "from repositories import db\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _git(repo, "mv", "routes/old.py", "routes/new.py")
    _git(repo, "commit", "-m", "rename route")

    res = run_check(repo, base="main")
    assert res.evaluation.passed is False
    assert [(f.rule_id, f.path, f.line) for f in res.evaluation.findings] == [
        ("no-api-to-db", "routes/new.py", 1),
    ]


def test_cli_base_flag_reports_hidden_count_and_exit_codes(tmp_path: Path) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "x = 1\n",
            "routes/existing.py": "from repositories import db\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(repo, {"routes/clean.py": "y = 2\n"}, "clean addition")

    pass_res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(repo), "--base", "main"],
    )
    assert pass_res.exit_code == 0
    assert "PASSED: 3 files checked, 0 blocking, 0 warning. (1 pre-existing findings hidden)" in pass_res.output

    _commit_files(repo, {"routes/clean.py": "from repositories import db\n"}, "new violation")
    fail_res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(repo), "--base", "main"],
    )
    assert fail_res.exit_code == 1
    assert "BLOCKING  no-api-to-db  routes/clean.py:1" in fail_res.output
    assert "1 pre-existing findings hidden" in fail_res.output

    bad_ref_res = runner.invoke(
        cli_main.app,
        ["check", "--path", str(repo), "--base", "-flag"],
    )
    assert bad_ref_res.exit_code == 2


def test_base_diff_blast_radius_with_deleted_file_and_updated_importers(
    tmp_path: Path,
) -> None:
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": STANDARD_ARCH,
            "repositories/db.py": "x = 1\n",
            "services/victim.py": "def legacy(): pass\n",
            "routes/caller.py": "from services import victim\n",
            "routes/outer.py": "from routes import caller\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")

    # Delete services/victim.py and update routes/caller.py so HEAD no longer imports victim.py.
    (repo / "services" / "victim.py").unlink()
    _git(repo, "rm", "services/victim.py")
    _commit_files(
        repo,
        {
            "routes/caller.py": "x = 2\n",
            "routes/fresh.py": "y = 3\n",
        },
        "delete victim and update caller",
    )

    res = run_check(repo, base="main")
    assert res.evaluation.passed is True
    assert res.blast_radius == (
        FileBlastRadius(
            path="services/victim.py",
            change="deleted",
            direct_dependents=1,
            transitive_dependents=2,
        ),
        FileBlastRadius(
            path="routes/caller.py",
            change="modified",
            direct_dependents=1,
            transitive_dependents=1,
        ),
        FileBlastRadius(
            path="routes/fresh.py",
            change="added",
            direct_dependents=0,
            transitive_dependents=0,
        ),
    )

    cli_with_base = runner.invoke(
        cli_main.app,
        ["check", "--path", str(repo), "--base", "main"],
    )
    assert cli_with_base.exit_code == 0
    assert "Blast radius (advisory;" in cli_with_base.output
    assert "services/victim.py (deleted): 1 direct, 2 transitive" in cli_with_base.output

    # Without --base, blast_radius is None and CLI output does not mention Blast radius.
    without_base = run_check(repo)
    assert without_base.blast_radius is None
    cli_without_base = runner.invoke(cli_main.app, ["check", "--path", str(repo)])
    assert cli_without_base.exit_code == 0
    assert "Blast radius" not in cli_without_base.output


def test_base_diff_excludes_files_without_reading_or_parsing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import gatekeeper.core.check as check_mod
    import gatekeeper.core.git_repo as git_repo_mod

    arch = STANDARD_ARCH + 'exclude: ["legacy/**"]\n'
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": arch,
            "routes/ok.py": "x = 1\n",
            "services/svc.py": "y = 2\n",
            "repositories/db.py": "z = 3\n",
            "legacy/bad.py": "def broken(:\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(repo, {"routes/ok.py": "x = 2\n"}, "update ok")

    bad_sha = _git(repo, "rev-parse", "HEAD:legacy/bad.py")
    read_sha_calls: list[str] = []
    parsed_paths: list[str] = []
    parser = check_mod.get_parser("python")
    orig_read_blobs = git_repo_mod.read_blobs
    orig_parse_source = parser.parse_source

    def spy_read_blobs(root: Path, shas):  # type: ignore[no-untyped-def]
        sha_list = list(shas)
        read_sha_calls.extend(sha_list)
        return orig_read_blobs(root, sha_list)

    def spy_parse_source(source: bytes, path):  # type: ignore[no-untyped-def]
        parsed_paths.append(path.as_posix())
        return orig_parse_source(source, path)

    monkeypatch.setattr(git_repo_mod, "read_blobs", spy_read_blobs)
    monkeypatch.setattr(parser, "parse_source", spy_parse_source)

    res = run_check(repo, base="main")
    assert res.evaluation.passed is True
    assert res.files_checked == 3
    assert res.files_excluded == 1
    assert bad_sha not in read_sha_calls
    assert "legacy/bad.py" not in parsed_paths


def test_base_diff_pr_adding_exclude_to_hide_violation_fails(tmp_path: Path) -> None:
    base_arch = STANDARD_ARCH + 'exclude: ["legacy/**"]\n'
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": base_arch,
            "routes/ok.py": "x = 1\n",
            "repositories/db.py": "def save(): pass\n",
            "legacy/old.py": "def broken(:\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")

    # PR tries to add repositories/** and routes/bad.py to exclude to hide a blocking violation.
    pr_arch = STANDARD_ARCH + 'exclude: ["legacy/**", "repositories/**", "routes/bad.py"]\n'
    _commit_files(
        repo,
        {
            "architecture.yaml": pr_arch,
            "routes/bad.py": "from repositories import db\n",
        },
        "try hiding violation via exclude",
    )

    res = run_check(repo, base="main")
    assert res.evaluation.passed is False
    # Only merge-base exclude (legacy/old.py) applies.
    assert res.files_excluded == 1
    assert [(f.rule_id, f.severity, f.path) for f in res.evaluation.findings] == [
        ("architecture-config-changed", "warning", "architecture.yaml"),
        ("no-api-to-db", "blocking", "routes/bad.py"),
    ]


def test_base_diff_new_import_of_excluded_file_blocks(tmp_path: Path) -> None:
    arch = STANDARD_ARCH + 'exclude: ["legacy/**"]\n'
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": arch,
            "routes/existing.py": "import legacy.secret\n",
            "routes/clean.py": "x = 1\n",
            "repositories/db.py": "def save(): pass\n",
            "legacy/secret.py": "SECRET = 1\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(
        repo,
        {"routes/clean.py": "from legacy import secret\n"},
        "import excluded file in PR",
    )

    res = run_check(repo, base="main")
    assert res.evaluation.passed is False
    assert res.files_excluded == 1
    assert res.preexisting_hidden == 1
    assert [(f.rule_id, f.severity, f.path, f.line, f.related) for f in res.evaluation.findings] == [
        ("excluded-import", "blocking", "routes/clean.py", 1, ("legacy/secret.py",)),
    ]


def test_base_diff_layer_exclude_overlap_raises_check_error(tmp_path: Path) -> None:
    arch = STANDARD_ARCH + 'exclude: ["routes/legacy/**"]\n'
    repo_head_overlap = _init_repo(
        tmp_path / "head_overlap",
        {
            "architecture.yaml": arch,
            "routes/ok.py": "x = 1\n",
            "repositories/db.py": "y = 2\n",
        },
    )
    _git(repo_head_overlap, "checkout", "-b", "feature")
    _commit_files(
        repo_head_overlap,
        {"routes/legacy/conflict.py": "z = 3\n"},
        "add overlapping file",
    )
    with pytest.raises(CheckError, match="exclude"):
        run_check(repo_head_overlap, base="main")

    repo_base_overlap = _init_repo(
        tmp_path / "base_overlap",
        {
            "architecture.yaml": arch,
            "routes/legacy/conflict.py": "z = 3\n",
            "repositories/db.py": "y = 2\n",
        },
    )
    _git(repo_base_overlap, "checkout", "-b", "feature")
    _commit_files(repo_base_overlap, {"routes/ok.py": "x = 1\n"}, "unrelated change")
    with pytest.raises(CheckError, match="exclude"):
        run_check(repo_base_overlap, base="main")
