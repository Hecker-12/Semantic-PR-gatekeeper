"""Tests for Phase 1C architecture.yaml parsing and validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from gatekeeper.core.config import (
    ArchitectureConfig,
    CircularDependencyRule,
    ConfigError,
    DuplicateHelperRule,
    ForbiddenImportRule,
    LayerConfig,
    is_excluded,
    layer_of,
    parse_config,
    validate_exclude_layer_overlap,
    validate_layers,
    validate_source_roots,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = REPO_ROOT / "fixtures" / "sample_repo"

BASE_YAML = """\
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
    description: "API cannot import DB"
    from_layer: "api"
    forbid_import: ["repositories"]
    severity: "blocking"

  - id: "no-cycles"
    check: "circular_dependency"
    description: "No circular imports"
    severity: "blocking"

  - id: "no-dupes"
    check: "duplicate_helper"
    description: "Warn on duplicate helpers"
    similarity_threshold: 0.85
    severity: "warning"
"""


def test_parse_valid_config_and_frozen_models() -> None:
    cfg = parse_config(BASE_YAML)

    assert isinstance(cfg, ArchitectureConfig)
    assert cfg.version == "1.0"
    assert cfg.language == "python"
    assert cfg.source_roots == (".",)
    assert cfg.layers["api"] == LayerConfig(paths=("routes/**",))
    assert isinstance(cfg.rules[0], ForbiddenImportRule)
    assert isinstance(cfg.rules[1], CircularDependencyRule)
    assert isinstance(cfg.rules[2], DuplicateHelperRule)

    with pytest.raises(Exception):
        cfg.version = "2.0"  # type: ignore[misc]


def test_sample_repo_fixture_config_validates() -> None:
    config_text = (FIXTURE_ROOT / "architecture.yaml").read_text(encoding="utf-8")
    cfg = parse_config(config_text)
    py_paths = [
        p.relative_to(FIXTURE_ROOT).as_posix()
        for p in sorted(FIXTURE_ROOT.rglob("*.py"))
    ]

    validate_source_roots(cfg, py_paths)
    validate_layers(cfg, py_paths)

    assert layer_of("routes/orders.py", cfg) == "api"
    assert layer_of("routes/bad_checkout.py", cfg) == "api"
    assert layer_of("services/order_service.py", cfg) == "services"
    assert layer_of("repositories/db.py", cfg) == "repositories"
    assert layer_of("utils/pricing.py", cfg) == "utils"


def test_repo_root_architecture_config_validates_against_src() -> None:
    from gatekeeper.core.graph import resolve_imports
    from gatekeeper.core.rules import evaluate
    from gatekeeper.parsers import parse_file

    config_text = (REPO_ROOT / "architecture.yaml").read_text(encoding="utf-8")
    cfg = parse_config(config_text)
    src_py = sorted((REPO_ROOT / "src").rglob("*.py"))
    src_rel_paths = [p.relative_to(REPO_ROOT).as_posix() for p in src_py]

    validate_source_roots(cfg, src_rel_paths)
    validate_layers(cfg, src_rel_paths)

    parsed_files = [parse_file(p, REPO_ROOT) for p in src_py]
    resolution = resolve_imports(parsed_files, cfg.source_roots)
    evaluation = evaluate(cfg, parsed_files, resolution)

    assert evaluation.passed is True
    assert evaluation.findings == ()
    assert cfg.exclude == ("fixtures/**",)

    fixture_py = sorted((REPO_ROOT / "fixtures").rglob("*.py"))
    assert fixture_py
    for path in fixture_py:
        rel = path.relative_to(REPO_ROOT).as_posix()
        assert is_excluded(rel, cfg) is True
        validate_exclude_layer_overlap(rel, cfg)


@pytest.mark.parametrize(
    "bad_yaml",
    [
        "version: [\n",
        "just a string",
        "",
        "version: '1.0'\nversion: '1.0'\nlanguage: 'python'\nsource_roots: ['.']\nlayers: {}\nrules: []\n",
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  api:
    paths: ["routes/**"]
  api:
    paths: ["other/**"]
rules: []
""",
    ],
)
def test_reject_invalid_and_duplicate_yaml(bad_yaml: str) -> None:
    with pytest.raises(ConfigError):
        parse_config(bad_yaml)


@pytest.mark.parametrize(
    "loader_failure_yaml",
    [
        "version: 2026-13-45\n",
        "a: " + "[" * 5000 + "]" * 5000 + "\n",
    ],
)
def test_reject_yaml_loader_value_and_recursion_errors(loader_failure_yaml: str) -> None:
    with pytest.raises(ConfigError):
        parse_config(loader_failure_yaml)


@pytest.mark.parametrize(
    "bad_yaml",
    [
        # Unknown top-level field
        BASE_YAML + "extra_top: true\n",
        # Wrong version / language
        BASE_YAML.replace('version: "1.0"', 'version: "2.0"'),
        BASE_YAML.replace('version: "1.0"', "version: 1.0"),
        BASE_YAML.replace('language: "python"', 'language: "go"'),
        # Empty source_roots or empty layer paths
        BASE_YAML.replace('source_roots: ["."]', "source_roots: []"),
        BASE_YAML.replace('paths: ["routes/**"]', "paths: []"),
        # Empty forbid_import
        BASE_YAML.replace('forbid_import: ["repositories"]', "forbid_import: []"),
        # Duplicate rule IDs
        BASE_YAML.replace('id: "no-cycles"', 'id: "no-api-to-db"'),
        # Undefined layer in from_layer and forbid_import
        BASE_YAML.replace('from_layer: "api"', 'from_layer: "ghost"'),
        BASE_YAML.replace('forbid_import: ["repositories"]', 'forbid_import: ["ghost"]'),
        # duplicate_helper must be warning
        BASE_YAML.replace(
            'similarity_threshold: 0.85\n    severity: "warning"',
            'similarity_threshold: 0.85\n    severity: "blocking"',
        ),
        # similarity_threshold bounds
        BASE_YAML.replace("similarity_threshold: 0.85", "similarity_threshold: 1.2"),
        BASE_YAML.replace("similarity_threshold: 0.85", "similarity_threshold: -0.1"),
        # Invalid discriminator / unknown rule check
        BASE_YAML.replace('check: "circular_dependency"', 'check: "unknown_rule"'),
        # Extra field inside rule
        BASE_YAML.replace(
            'check: "circular_dependency"',
            'check: "circular_dependency"\n    unknown_field: 1',
        ),
    ],
)
def test_reject_schema_and_semantic_errors(bad_yaml: str) -> None:
    with pytest.raises(ConfigError):
        parse_config(bad_yaml)


@pytest.mark.parametrize(
    "bad_source_root",
    [
        "/abs/src",
        "C:/repo/src",
        "C:\\repo\\src",
        "../outside",
        "src/../outside",
        "src\\nested",
        "",
    ],
)
def test_reject_unsafe_source_roots(bad_source_root: str) -> None:
    quoted = bad_source_root.replace("\\", "\\\\")
    bad_yaml = BASE_YAML.replace('source_roots: ["."]', f'source_roots: ["{quoted}"]')

    with pytest.raises(ConfigError):
        parse_config(bad_yaml)


@pytest.mark.parametrize(
    "bad_glob",
    [
        "/routes/**",
        "C:/routes/**",
        "../routes/**",
        "routes/../other/**",
        "routes\\**",
        "routes/[ab].py",
        "routes/foo[1].py",
        "./routes/**",
        "routes/./x.py",
        "routes/**foo.py",
        "routes**/x.py",
        "routes/",
        "",
    ],
)
def test_reject_unsafe_and_unsupported_globs(bad_glob: str) -> None:
    quoted = bad_glob.replace("\\", "\\\\")
    bad_yaml = BASE_YAML.replace('paths: ["routes/**"]', f'paths: ["{quoted}"]')
    with pytest.raises(ConfigError):
        parse_config(bad_yaml)


def test_glob_semantics_anchored_case_sensitive_and_star_boundaries() -> None:
    cfg = parse_config(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  routes:
    paths: ["routes/**"]
  direct_services:
    paths: ["services/*.py"]
  deep_handlers:
    paths: ["app/**/handler?.py"]
rules: []
"""
    )

    assert layer_of("routes/x.py", cfg) == "routes"
    assert layer_of("routes/a/b/x.py", cfg) == "routes"
    assert layer_of("src/routes/x.py", cfg) is None
    assert layer_of("Routes/x.py", cfg) is None
    assert layer_of("routes", cfg) is None

    assert layer_of("services/a.py", cfg) == "direct_services"
    assert layer_of("services/sub/a.py", cfg) is None

    assert layer_of("app/handler1.py", cfg) == "deep_handlers"
    assert layer_of("app/x/y/handlerA.py", cfg) == "deep_handlers"
    assert layer_of("app/handler12.py", cfg) is None
    assert layer_of("app/handler/.py", cfg) is None


def test_layer_of_rejects_ambiguous_multi_layer_match() -> None:
    cfg = parse_config(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  api:
    paths: ["routes/**"]
  special:
    paths: ["routes/admin/**"]
rules: []
"""
    )

    assert layer_of("routes/public.py", cfg) == "api"
    with pytest.raises(ConfigError, match="multiple layers"):
        layer_of("routes/admin/users.py", cfg)


def test_validate_source_roots_rejects_empty_root() -> None:
    cfg = parse_config(BASE_YAML.replace('source_roots: ["."]', 'source_roots: ["src", "lib"]'))

    validate_source_roots(cfg, ["src/app.py", "lib/util.py", "README.md"])

    with pytest.raises(ConfigError, match="lib"):
        validate_source_roots(cfg, ["src/app.py", "lib/README.md"])


def test_validate_layers_checks_forbidden_import_layers() -> None:
    cfg = parse_config(BASE_YAML)

    validate_layers(
        cfg,
        ["routes/orders.py", "repositories/db.py", "README.md"],
    )

    # services is not referenced by any forbidden_import rule, so missing services is ok,
    # while missing repositories (forbid_import target) or api (from_layer) fails.
    with pytest.raises(ConfigError, match="repositories"):
        validate_layers(cfg, ["routes/orders.py", "services/a.py"])

    with pytest.raises(ConfigError, match="api"):
        validate_layers(cfg, ["repositories/db.py"])


def test_exclude_optional_empty_and_glob_semantics() -> None:
    default_cfg = parse_config(BASE_YAML)
    assert default_cfg.exclude == ()
    assert is_excluded("fixtures/a.py", default_cfg) is False

    empty_cfg = parse_config(BASE_YAML + "exclude: []\n")
    assert empty_cfg.exclude == ()

    cfg = parse_config(BASE_YAML + 'exclude: ["fixtures/**", "generated/*.py", "tmp/**/bad?.py"]\n')
    assert cfg.exclude == ("fixtures/**", "generated/*.py", "tmp/**/bad?.py")
    assert is_excluded("fixtures/a.py", cfg) is True
    assert is_excluded("fixtures/sub/b.py", cfg) is True
    assert is_excluded("src/fixtures/a.py", cfg) is False
    assert is_excluded("Fixtures/a.py", cfg) is False
    assert is_excluded("generated/x.py", cfg) is True
    assert is_excluded("generated/sub/x.py", cfg) is False
    assert is_excluded("tmp/bad1.py", cfg) is True
    assert is_excluded("tmp/a/b/badZ.py", cfg) is True
    assert is_excluded("tmp/bad12.py", cfg) is False


@pytest.mark.parametrize(
    "bad_glob",
    [
        "/fixtures/**",
        "C:/fixtures/**",
        "../fixtures/**",
        "fixtures/../other/**",
        "fixtures\\**",
        "fixtures/[ab].py",
        "fixtures/foo[1].py",
        "./fixtures/**",
        "fixtures/./x.py",
        "fixtures/**foo.py",
        "fixtures**/x.py",
        "fixtures/",
        "",
    ],
)
def test_reject_unsafe_and_unsupported_exclude_globs(bad_glob: str) -> None:
    quoted = bad_glob.replace("\\", "\\\\")
    bad_yaml = BASE_YAML + f'exclude: ["{quoted}"]\n'
    with pytest.raises(ConfigError):
        parse_config(bad_yaml)


def test_validate_exclude_layer_overlap() -> None:
    cfg = parse_config(BASE_YAML + 'exclude: ["routes/legacy/**", "fixtures/**"]\n')

    validate_exclude_layer_overlap("fixtures/sample.py", cfg)
    validate_exclude_layer_overlap("routes/orders.py", cfg)
    validate_exclude_layer_overlap("other/file.py", cfg)

    with pytest.raises(ConfigError, match="exclude.*layer|layer.*exclude"):
        validate_exclude_layer_overlap("routes/legacy/old.py", cfg)

    multi_cfg = parse_config(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
exclude: ["routes/admin/**"]
layers:
  api:
    paths: ["routes/**"]
  special:
    paths: ["routes/admin/**"]
rules: []
"""
    )
    with pytest.raises(ConfigError, match="multiple layers"):
        validate_exclude_layer_overlap("routes/admin/users.py", multi_cfg)
