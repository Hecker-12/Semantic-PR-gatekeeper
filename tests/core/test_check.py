"""Tests for Phase 1E `core.check` discovery and orchestration."""

from __future__ import annotations

from pathlib import Path

import pytest

from gatekeeper.core.check import CheckError, run_check

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = REPO_ROOT / "fixtures" / "sample_repo"

CLEAN_CONFIG = """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  api:
    paths: ["routes/**"]
  services:
    paths: ["services/**"]
rules:
  - id: "no-api-to-services"
    check: "forbidden_import"
    description: "No API -> services"
    from_layer: "api"
    forbid_import: ["services"]
    severity: "blocking"
"""


def test_run_check_sample_repo() -> None:
    result = run_check(FIXTURE_ROOT)

    assert result.files_checked == 7
    assert result.warnings == ()
    assert result.evaluation.passed is False
    assert [(f.rule_id, f.severity, f.path, f.line) for f in result.evaluation.findings] == [
        ("no-api-to-db", "blocking", "routes/bad_checkout.py", 3),
        ("no-circular-imports", "blocking", "services/a.py", 3),
    ]


def test_run_check_clean_repo_and_explicit_config(tmp_path: Path) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")

    custom_cfg = tmp_path / "custom.yaml"
    custom_cfg.write_text(CLEAN_CONFIG, encoding="utf-8")

    result = run_check(tmp_path, config_path=custom_cfg)
    assert result.files_checked == 2
    assert result.evaluation.passed is True
    assert result.evaluation.findings == ()
    assert result.warnings == ()


def test_discovery_skip_rules_and_layered_pyvenv_exception(tmp_path: Path) -> None:
    # Configure layered_venv under services/** so it is NOT skipped despite pyvenv.cfg.
    (tmp_path / "architecture.yaml").write_text(
        CLEAN_CONFIG.replace('paths: ["services/**"]', 'paths: ["services/**", "layered_venv/**"]'),
        encoding="utf-8",
    )
    (tmp_path / "routes").mkdir()
    (tmp_path / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / ".dotfile.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "build").mkdir()
    (tmp_path / "build" / "gen.py").write_text("x = 1\n", encoding="utf-8")

    # Skipped directories
    for skipped_dir in (".git", ".venv", "__pycache__", "node_modules"):
        d = tmp_path / skipped_dir
        d.mkdir()
        (d / "ignored.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / ".venv" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")

    # Unlayered pyvenv.cfg -> skipped with warning
    unlayered = tmp_path / "unlayered_venv"
    unlayered.mkdir()
    (unlayered / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    (unlayered / "ignored.py").write_text("def broken(:\n", encoding="utf-8")

    # Layered pyvenv.cfg -> kept!
    layered = tmp_path / "layered_venv"
    layered.mkdir()
    (layered / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    (layered / "svc.py").write_text("z = 3\n", encoding="utf-8")

    result = run_check(tmp_path)

    # routes/ok.py, .dotfile.py, build/gen.py, layered_venv/svc.py -> 4 files
    assert result.files_checked == 4
    assert result.evaluation.passed is True
    assert result.warnings == ("Skipped virtualenv directory: unlayered_venv",)


def test_discovery_pyvenv_nested_glob_keeps_matching_files(tmp_path: Path) -> None:
    (tmp_path / "architecture.yaml").write_text(
        CLEAN_CONFIG.replace('paths: ["routes/**"]', 'paths: ["app/*/routes/**"]'),
        encoding="utf-8",
    )
    (tmp_path / "app" / "shop" / "routes").mkdir(parents=True)
    (tmp_path / "app" / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    (tmp_path / "app" / "shop" / "routes" / "x.py").write_text(
        "from services import svc\n",
        encoding="utf-8",
    )
    (tmp_path / "services").mkdir()
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")

    result = run_check(tmp_path)

    assert result.files_checked == 2
    assert result.warnings == ()
    assert result.evaluation.passed is False
    assert [(f.rule_id, f.path, f.line) for f in result.evaluation.findings] == [
        ("no-api-to-services", "app/shop/routes/x.py", 1),
    ]


def test_discovery_pyvenv_layer_of_conflict_raises_check_error(tmp_path: Path) -> None:
    (tmp_path / "architecture.yaml").write_text(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  a:
    paths: ["env/**"]
  b:
    paths: ["env/**"]
rules: []
""",
        encoding="utf-8",
    )
    env = tmp_path / "env"
    env.mkdir()
    (env / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    (env / "mod.py").write_text("x = 1\n", encoding="utf-8")

    with pytest.raises(CheckError, match="multiple layers"):
        run_check(tmp_path)


def test_discovery_skips_directory_symlink_with_warning(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "routes").mkdir(parents=True)
    (repo / "services").mkdir()
    (repo / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (repo / "architecture.yaml").write_text(CLEAN_CONFIG, encoding="utf-8")

    outside_dir = tmp_path / "outside_dir"
    outside_dir.mkdir()
    (outside_dir / "bad.py").write_text("def broken(:\n", encoding="utf-8")

    link_dir = repo / "linked_dir"
    try:
        link_dir.symlink_to(outside_dir, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted on this Windows environment")

    result = run_check(repo)
    assert result.files_checked == 2
    assert result.evaluation.passed is True
    assert result.warnings == ("Skipped symlinked directory: linked_dir",)


def test_discovery_collects_py_file_symlink_and_rejects_outside_root(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "routes").mkdir(parents=True)
    (repo / "services").mkdir()
    (repo / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (repo / "architecture.yaml").write_text(CLEAN_CONFIG, encoding="utf-8")

    outside_file = tmp_path / "secret.py"
    outside_file.write_text("SECRET = 1\n", encoding="utf-8")
    link_file = repo / "routes" / "escaped.py"

    try:
        link_file.symlink_to(outside_file)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted on this Windows environment")

    with pytest.raises(CheckError, match="Failed to parse"):
        run_check(repo)


def test_run_check_raises_check_error_for_missing_invalid_or_unreadable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Missing root directory
    with pytest.raises(CheckError):
        run_check(tmp_path / "nonexistent")

    # Missing config file
    repo = tmp_path / "repo"
    repo.mkdir()
    with pytest.raises(CheckError):
        run_check(repo)

    # Invalid YAML config
    (repo / "architecture.yaml").write_text("version: [\n", encoding="utf-8")
    with pytest.raises(CheckError):
        run_check(repo)

    # Source root validation failure (empty repo)
    (repo / "architecture.yaml").write_text(CLEAN_CONFIG, encoding="utf-8")
    with pytest.raises(CheckError):
        run_check(repo)

    # Unreadable .py file during parse_file
    (repo / "routes").mkdir()
    (repo / "services").mkdir()
    target_py = repo / "routes" / "ok.py"
    target_py.write_text("x = 1\n", encoding="utf-8")
    (repo / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")

    orig_read_bytes = Path.read_bytes

    def fail_read(self: Path) -> bytes:
        if self.name == "ok.py":
            raise PermissionError("access denied")
        return orig_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", fail_read)
    with pytest.raises(CheckError, match="Failed to parse"):
        run_check(repo)


def test_run_check_end_to_end_possible_missing_source_root(tmp_path: Path) -> None:
    app_dir = tmp_path / "backend" / "app"
    app_dir.mkdir(parents=True)
    (app_dir / "__init__.py").write_text("", encoding="utf-8")
    (app_dir / "crud.py").write_text("def save(): pass\n", encoding="utf-8")
    (app_dir / "routes.py").write_text("from app import crud\n", encoding="utf-8")

    cfg_template = """\
version: "1.0"
language: "python"
source_roots: {roots}
layers:
  app:
    paths: ["backend/app/**"]
rules: []
"""
    (tmp_path / "architecture.yaml").write_text(
        cfg_template.format(roots='["."]'),
        encoding="utf-8",
    )
    wrong = run_check(tmp_path)
    assert wrong.evaluation.passed is False
    assert any(
        f.rule_id == "possible-missing-source-root" and "backend" in f.message
        for f in wrong.evaluation.findings
    )

    (tmp_path / "architecture.yaml").write_text(
        cfg_template.format(roots='["backend"]'),
        encoding="utf-8",
    )
    ok = run_check(tmp_path)
    assert ok.evaluation.passed is True
    assert not any(f.rule_id == "possible-missing-source-root" for f in ok.evaluation.findings)


def test_excluded_files_are_not_parsed_or_checked(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import gatekeeper.core.check as check_mod

    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "fixtures" / "nested").mkdir(parents=True)
    (tmp_path / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "fixtures" / "broken.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "fixtures" / "nested" / "bad.py").write_text(
        "from services import svc\n",
        encoding="utf-8",
    )
    (tmp_path / "architecture.yaml").write_text(
        CLEAN_CONFIG + 'exclude: ["fixtures/**"]\n',
        encoding="utf-8",
    )

    parsed_paths: list[str] = []
    parser = check_mod.get_parser("python")
    orig_parse_file = parser.parse_file

    def spy_parse_file(py_path: Path, root: Path):  # type: ignore[no-untyped-def]
        parsed_paths.append(py_path.relative_to(root).as_posix())
        return orig_parse_file(py_path, root)

    monkeypatch.setattr(parser, "parse_file", spy_parse_file)

    result = run_check(tmp_path)
    assert result.files_checked == 2
    assert result.files_excluded == 2
    assert result.evaluation.passed is True
    assert result.evaluation.findings == ()
    assert parsed_paths == ["routes/ok.py", "services/svc.py"]


def test_excluded_file_matching_layer_raises_check_error(tmp_path: Path) -> None:
    (tmp_path / "routes" / "legacy").mkdir(parents=True)
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "legacy" / "old.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "architecture.yaml").write_text(
        CLEAN_CONFIG + 'exclude: ["routes/legacy/**"]\n',
        encoding="utf-8",
    )

    with pytest.raises(CheckError, match="exclude"):
        run_check(tmp_path)


def test_excluded_pyvenv_counts_files_and_detects_overlap(tmp_path: Path) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")

    venv = tmp_path / "vendor_venv"
    venv.mkdir()
    (venv / "pyvenv.cfg").write_text("home = x\n", encoding="utf-8")
    (venv / "ignored.py").write_text("def broken(:\n", encoding="utf-8")

    (tmp_path / "architecture.yaml").write_text(
        CLEAN_CONFIG + 'exclude: ["vendor_venv/**"]\n',
        encoding="utf-8",
    )

    result = run_check(tmp_path)
    assert result.files_checked == 2
    assert result.files_excluded == 1
    assert result.warnings == ()
    assert result.evaluation.passed is True

    # Adding a layer matching the same file inside pyvenv.cfg must raise CheckError.
    (tmp_path / "architecture.yaml").write_text(
        CLEAN_CONFIG.replace('paths: ["services/**"]', 'paths: ["services/**", "vendor_venv/**"]')
        + 'exclude: ["vendor_venv/**"]\n',
        encoding="utf-8",
    )
    with pytest.raises(CheckError, match="exclude"):
        run_check(tmp_path)


def test_importing_excluded_file_is_blocking(tmp_path: Path) -> None:
    (tmp_path / "routes").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "legacy" / "pkg").mkdir(parents=True)
    (tmp_path / "legacy" / "secret.py").write_text("def broken(:\n", encoding="utf-8")
    (tmp_path / "legacy" / "pkg" / "__init__.py").write_text("VAL = 1\n", encoding="utf-8")
    (tmp_path / "routes" / "ok.py").write_text(
        "import legacy.secret\n"
        "from legacy import secret\n"
        "from legacy.pkg import helper\n",
        encoding="utf-8",
    )
    (tmp_path / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (tmp_path / "services" / "hidden.py").write_text("z = 3\n", encoding="utf-8")
    (tmp_path / "services" / "caller.py").write_text(
        "from . import hidden\n",
        encoding="utf-8",
    )
    (tmp_path / "architecture.yaml").write_text(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
exclude: ["legacy/**", "services/hidden.py"]
layers:
  api:
    paths: ["routes/**"]
  services:
    paths: ["services/svc.py", "services/caller.py"]
rules: []
""",
        encoding="utf-8",
    )

    result = run_check(tmp_path)
    assert result.files_checked == 3
    assert result.files_excluded == 3
    assert result.evaluation.passed is False
    assert [(f.rule_id, f.severity, f.path, f.line, f.related) for f in result.evaluation.findings] == [
        ("excluded-import", "blocking", "routes/ok.py", 1, ("legacy/secret.py",)),
        ("excluded-import", "blocking", "routes/ok.py", 2, ("legacy/secret.py",)),
        ("excluded-import", "blocking", "routes/ok.py", 3, ("legacy/pkg/__init__.py",)),
        ("excluded-import", "blocking", "services/caller.py", 1, ("services/hidden.py",)),
    ]


def test_excluded_cross_root_shadowing(tmp_path: Path) -> None:
    (tmp_path / "root_a").mkdir()
    (tmp_path / "root_b").mkdir()
    (tmp_path / "root_a" / "util.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "root_b" / "util.py").write_text("x = 2\n", encoding="utf-8")
    (tmp_path / "root_b" / "only_excluded.py").write_text("x = 3\n", encoding="utf-8")
    (tmp_path / "root_a" / "main.py").write_text(
        "import util\nimport only_excluded\n",
        encoding="utf-8",
    )
    (tmp_path / "root_b" / "other.py").write_text("import util\n", encoding="utf-8")
    (tmp_path / "architecture.yaml").write_text(
        """\
version: "1.0"
language: "python"
source_roots: ["root_a", "root_b"]
exclude: ["root_b/util.py", "root_b/only_excluded.py"]
layers:
  a:
    paths: ["root_a/**"]
  b:
    paths: ["root_b/other.py"]
rules: []
""",
        encoding="utf-8",
    )

    result = run_check(tmp_path)
    assert result.files_checked == 3
    assert result.files_excluded == 2
    assert result.evaluation.passed is False
    excluded_findings = [f for f in result.evaluation.findings if f.rule_id == "excluded-import"]
    assert [(f.severity, f.path, f.line, f.related) for f in excluded_findings] == [
        ("blocking", "root_a/main.py", 2, ("root_b/only_excluded.py",)),
        ("blocking", "root_b/other.py", 1, ("root_b/util.py",)),
    ]


def test_excluded_file_not_suggested_as_missing_source_root(tmp_path: Path) -> None:
    (tmp_path / "src" / "app").mkdir(parents=True)
    (tmp_path / "src" / "app" / "main.py").write_text(
        "from utils import pricing\n",
        encoding="utf-8",
    )
    (tmp_path / "fixtures" / "sample_repo" / "utils").mkdir(parents=True)
    (tmp_path / "fixtures" / "sample_repo" / "utils" / "pricing.py").write_text(
        "PRICE = 1\n",
        encoding="utf-8",
    )
    (tmp_path / "architecture.yaml").write_text(
        """\
version: "1.0"
language: "python"
source_roots: ["src"]
exclude: ["fixtures/**"]
layers:
  app:
    paths: ["src/app/**"]
rules: []
""",
        encoding="utf-8",
    )

    result = run_check(tmp_path)
    assert result.files_checked == 1
    assert result.files_excluded == 1
    assert result.evaluation.passed is True
    assert not any(
        f.rule_id == "possible-missing-source-root" for f in result.evaluation.findings
    )


def test_excluded_symlink_py_file_is_not_parsed(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "routes").mkdir(parents=True)
    (repo / "services").mkdir()
    (repo / "fixtures").mkdir()
    (repo / "routes" / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "services" / "svc.py").write_text("y = 2\n", encoding="utf-8")
    (repo / "architecture.yaml").write_text(
        CLEAN_CONFIG + 'exclude: ["fixtures/**"]\n',
        encoding="utf-8",
    )

    outside_file = tmp_path / "secret.py"
    outside_file.write_text("SECRET = 1\n", encoding="utf-8")
    link_file = repo / "fixtures" / "escaped.py"
    try:
        link_file.symlink_to(outside_file)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted on this Windows environment")

    result = run_check(repo)
    assert result.files_checked == 2
    assert result.files_excluded == 1
    assert result.evaluation.passed is True


def test_src_importing_outside_root_excluded_file_is_blocking(tmp_path: Path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "fixtures" / "h").mkdir(parents=True)
    (tmp_path / "fixtures" / "h" / "bridge.py").write_text("SECRET = 1\n", encoding="utf-8")
    (tmp_path / "src" / "app.py").write_text(
        "import fixtures.h.bridge\nfrom fixtures.h import bridge\n",
        encoding="utf-8",
    )
    (tmp_path / "architecture.yaml").write_text(
        """\
version: "1.0"
language: "python"
source_roots: ["src"]
exclude: ["fixtures/**"]
layers:
  app:
    paths: ["src/**"]
rules: []
""",
        encoding="utf-8",
    )

    result = run_check(tmp_path)
    assert result.files_checked == 1
    assert result.files_excluded == 1
    assert result.evaluation.passed is False
    assert [(f.rule_id, f.severity, f.path, f.line, f.related) for f in result.evaluation.findings] == [
        ("excluded-import", "blocking", "src/app.py", 1, ("fixtures/h/bridge.py",)),
        ("excluded-import", "blocking", "src/app.py", 2, ("fixtures/h/bridge.py",)),
    ]
