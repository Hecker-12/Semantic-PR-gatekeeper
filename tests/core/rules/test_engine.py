"""Tests for Phase 1D architectural rule engine evaluation."""

from __future__ import annotations

import sys
from pathlib import Path, PurePosixPath

import pytest
from pydantic import ValidationError

from gatekeeper.core.config import ConfigError, parse_config
from gatekeeper.core.graph import resolve_imports
from gatekeeper.core.rules import EvaluationResult, Finding, evaluate
from gatekeeper.parsers import ParsedFile, parse_file, parse_source

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURE_ROOT = REPO_ROOT / "fixtures" / "sample_repo"

STANDARD_CONFIG_YAML = """\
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
    description: "API routes cannot directly import repositories"
    from_layer: "api"
    forbid_import: ["repositories"]
    severity: "blocking"

  - id: "no-cycles"
    check: "circular_dependency"
    description: "No circular dependencies"
    severity: "blocking"
"""


def _pf(rel_path: str, code: str):
    return parse_source(code.encode("utf-8"), PurePosixPath(rel_path))


def test_rules_models_are_frozen_and_forbid_extras() -> None:
    finding = Finding(
        rule_id="r1",
        severity="warning",
        message="msg",
        path="a.py",
        line=1,
        related=("b.py",),
    )
    with pytest.raises(ValidationError):
        finding.severity = "blocking"  # type: ignore[misc]
    with pytest.raises(ValidationError):
        Finding(
            rule_id="r1",
            severity="warning",
            message="msg",
            path="a.py",
            extra=True,  # type: ignore[call-arg]
        )

    res = EvaluationResult(findings=(finding,), passed=True)
    with pytest.raises(ValidationError):
        res.passed = False  # type: ignore[misc]


def test_passing_architecture_produces_no_findings() -> None:
    cfg = parse_config(STANDARD_CONFIG_YAML)
    files = [
        _pf("routes/orders.py", "from services import order_service\n"),
        _pf("services/order_service.py", "from repositories import db\n"),
        _pf("repositories/db.py", "x = 1\n"),
    ]
    resolution = resolve_imports(files, cfg.source_roots)

    result = evaluate(cfg, files, resolution)

    assert result == EvaluationResult(findings=(), passed=True)


def test_no_configured_rules_runs_no_layer_or_cycle_checks() -> None:
    cfg = parse_config(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  api:
    paths: ["routes/**"]
  repositories:
    paths: ["repositories/**"]
rules: []
"""
    )
    files = [
        _pf("routes/bad.py", "from repositories import db\nfrom services import a\n"),
        _pf("repositories/db.py", ""),
        _pf("services/a.py", "from services import b\n"),
        _pf("services/b.py", "from services import a\n"),
    ]
    resolution = resolve_imports(files, cfg.source_roots)

    result = evaluate(cfg, files, resolution)
    assert result == EvaluationResult(findings=(), passed=True)


def test_forbidden_import_direct_type_checking_function_local_and_multi_target_line() -> None:
    cfg = parse_config(
        """\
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
  - id: "block-api-db"
    check: "forbidden_import"
    description: "No API -> DB"
    from_layer: "api"
    forbid_import: ["repositories"]
    severity: "blocking"
  - id: "audit-api-db"
    check: "forbidden_import"
    description: "Secondary rule also runs"
    from_layer: "api"
    forbid_import: ["repositories"]
    severity: "warning"
"""
    )
    files = [
        _pf(
            "routes/views.py",
            (
                "from typing import TYPE_CHECKING\n"
                "from repositories import db, cache\n"
                "if TYPE_CHECKING:\n"
                "    import repositories.tc_only\n"
                "def handler():\n"
                "    import repositories.fn_local\n"
            ),
        ),
        _pf("routes/transitive.py", "from services import svc\n"),
        _pf("services/svc.py", "from repositories import db\n"),
        _pf("repositories/__init__.py", ""),
        _pf("repositories/db.py", ""),
        _pf("repositories/cache.py", ""),
        _pf("repositories/tc_only.py", ""),
        _pf("repositories/fn_local.py", ""),
    ]
    resolution = resolve_imports(files, cfg.source_roots)
    result = evaluate(cfg, files, resolution)

    assert result.passed is False
    # routes/transitive.py -> services/svc.py -> repositories/db.py is NOT flagged.
    assert not any(f.path == "routes/transitive.py" for f in result.findings)

    block_findings = [f for f in result.findings if f.rule_id == "block-api-db"]
    audit_findings = [f for f in result.findings if f.rule_id == "audit-api-db"]

    assert [(f.path, f.line, f.related, f.severity) for f in block_findings] == [
        ("routes/views.py", 2, ("repositories/cache.py",), "blocking"),
        ("routes/views.py", 2, ("repositories/db.py",), "blocking"),
        ("routes/views.py", 4, ("repositories/tc_only.py",), "blocking"),
        ("routes/views.py", 6, ("repositories/fn_local.py",), "blocking"),
    ]
    assert len(audit_findings) == 4
    assert all(f.severity == "warning" for f in audit_findings)


def test_warning_rules_keep_passed_true() -> None:
    cfg = parse_config(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  api:
    paths: ["routes/**"]
  repositories:
    paths: ["repositories/**"]
rules:
  - id: "warn-api-db"
    check: "forbidden_import"
    description: "Warn API -> DB"
    from_layer: "api"
    forbid_import: ["repositories"]
    severity: "warning"
  - id: "warn-cycles"
    check: "circular_dependency"
    description: "Warn on cycles"
    severity: "warning"
"""
    )
    files = [
        _pf("routes/a.py", "from repositories import db\n"),
        _pf("repositories/db.py", ""),
        _pf("services/x.py", "from services import y\n"),
        _pf("services/y.py", "from services import x\n"),
    ]
    resolution = resolve_imports(files, cfg.source_roots)
    result = evaluate(cfg, files, resolution)

    assert result.passed is True
    assert [(f.rule_id, f.severity) for f in result.findings] == [
        ("warn-api-db", "warning"),
        ("warn-cycles", "warning"),
    ]


def test_layer_of_config_error_propagates() -> None:
    cfg = parse_config(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers:
  api:
    paths: ["routes/**"]
  admin:
    paths: ["routes/admin/**"]
  repositories:
    paths: ["repositories/**"]
rules:
  - id: "no-api-db"
    check: "forbidden_import"
    description: "No API -> DB"
    from_layer: "api"
    forbid_import: ["repositories"]
    severity: "blocking"
"""
    )
    files = [
        _pf("routes/admin/panel.py", "from repositories import db\n"),
        _pf("repositories/db.py", ""),
    ]
    resolution = resolve_imports(files, cfg.source_roots)

    with pytest.raises(ConfigError, match="multiple layers"):
        evaluate(cfg, files, resolution)


def test_circular_dependency_exempt_three_file_and_two_separate_cycles() -> None:
    cfg = parse_config(STANDARD_CONFIG_YAML)
    files = [
        # Exempt cycle: one edge is type_checking_only, another is function_local
        _pf(
            "exempt_tc/a.py",
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    from exempt_tc import b\n",
        ),
        _pf("exempt_tc/b.py", "from exempt_tc import a\n"),
        _pf("exempt_fn/a.py", "def f():\n    from exempt_fn import b\n"),
        _pf("exempt_fn/b.py", "from exempt_fn import a\n"),
        # 3-file real cycle
        _pf("c3/a.py", "import c3.b\n"),
        _pf("c3/b.py", "import c3.c\n"),
        _pf("c3/c.py", "import c3.a\n"),
        # 2-file separate real cycle
        _pf("c2/x.py", "import c2.y\n"),
        _pf("c2/y.py", "import c2.x\n"),
    ]
    resolution = resolve_imports(files, cfg.source_roots)
    result = evaluate(cfg, files, resolution)

    assert result.passed is False
    cycle_findings = [f for f in result.findings if f.rule_id == "no-cycles"]
    assert len(cycle_findings) == 2

    c2_finding, c3_finding = cycle_findings
    assert c2_finding.path == "c2/x.py"
    assert c2_finding.line == 1
    assert c2_finding.related == ("c2/x.py", "c2/y.py", "c2/x.py")
    assert "2 files" in c2_finding.message

    assert c3_finding.path == "c3/a.py"
    assert c3_finding.line == 1
    assert c3_finding.related == ("c3/a.py", "c3/b.py", "c3/c.py", "c3/a.py")
    assert "3 files" in c3_finding.message


def test_builtin_findings_syntax_unresolved_dynamic_and_sorting_with_none_lines() -> None:
    cfg = parse_config(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers: {}
rules: []
"""
    )
    lineless_err = ParsedFile(
        path="a_err.py",
        module="a_err",
        is_package=False,
        content_hash="0" * 64,
        imports=(),
        dynamic_imports=(),
        definitions=(),
        has_syntax_errors=True,
        error_lines=(),
    )
    files = [
        lineless_err,  # same path as a_err.py below, exercising line=None vs line=1 sort
        _pf("a_err.py", "def f(:\n    pass\n"),  # syntax error with line=1
        _pf("dyn.py", "import importlib\nimportlib.import_module('mod')\n"),
        _pf("pkg/u.py", "from . import missing\n"),
    ]
    resolution = resolve_imports(files, cfg.source_roots)
    result = evaluate(cfg, files, resolution)

    assert result.passed is False
    assert [(f.rule_id, f.severity, f.path, f.line) for f in result.findings] == [
        ("dynamic-import", "warning", "dyn.py", 2),
        ("syntax-error", "blocking", "a_err.py", 1),
        ("syntax-error", "blocking", "a_err.py", None),
        ("unresolved-import", "warning", "pkg/u.py", 1),
    ]

    unresolved_finding = [f for f in result.findings if f.rule_id == "unresolved-import"][0]
    assert "pkg.missing" in unresolved_finding.message
    assert "missing_module" in unresolved_finding.message


def test_input_order_independence() -> None:
    cfg = parse_config(STANDARD_CONFIG_YAML)
    files = [
        _pf("routes/bad.py", "from repositories import db\n"),
        _pf("repositories/db.py", "importlib.import_module('x')\n"),
        _pf("services/a.py", "import services.b\nimport services.ghost\n"),
        _pf("services/b.py", "import services.a\n"),
        _pf("broken.py", "def f(:\n  pass\n"),
    ]
    res1 = resolve_imports(files, cfg.source_roots)
    res2 = resolve_imports(reversed(files), cfg.source_roots)

    eval1 = evaluate(cfg, files, res1)
    eval2 = evaluate(cfg, reversed(files), res2)
    assert eval1 == eval2


def test_sample_repo_exact_evaluation() -> None:
    config_text = (FIXTURE_ROOT / "architecture.yaml").read_text(encoding="utf-8")
    cfg = parse_config(config_text)
    parsed_files = [parse_file(p, FIXTURE_ROOT) for p in FIXTURE_ROOT.rglob("*.py")]
    resolution = resolve_imports(parsed_files, cfg.source_roots)

    result = evaluate(cfg, parsed_files, resolution)

    assert result.passed is False
    assert len(result.findings) == 2

    api_finding, cycle_finding = result.findings
    assert api_finding == Finding(
        rule_id="no-api-to-db",
        severity="blocking",
        message=(
            "Forbidden direct import from layer 'api' to layer 'repositories': "
            "routes/bad_checkout.py -> repositories/db.py"
        ),
        path="routes/bad_checkout.py",
        line=3,
        related=("repositories/db.py",),
    )
    assert cycle_finding == Finding(
        rule_id="no-circular-imports",
        severity="blocking",
        message=(
            "Circular dependency involving 2 files: "
            "services/a.py -> services/b.py -> services/a.py"
        ),
        path="services/a.py",
        line=3,
        related=("services/a.py", "services/b.py", "services/a.py"),
    )


def test_possible_missing_source_root_is_blocking_and_names_directory() -> None:
    base_cfg = """\
version: "1.0"
language: "python"
source_roots: ["."]
layers: {}
rules: []
"""
    files = [
        _pf("backend/app/__init__.py", ""),
        _pf("backend/app/crud.py", "def get(): pass\n"),
        _pf("backend/app/api.py", "from app import crud\n"),
    ]
    cfg_wrong = parse_config(base_cfg)
    res_wrong = evaluate(cfg_wrong, files, resolve_imports(files, cfg_wrong.source_roots))

    assert res_wrong.passed is False
    assert len(res_wrong.findings) == 1
    finding = res_wrong.findings[0]
    assert finding.rule_id == "possible-missing-source-root"
    assert finding.severity == "blocking"
    assert finding.path == "backend/app/api.py"
    assert finding.line == 1
    assert "backend" in finding.message

    cfg_ok = parse_config(base_cfg.replace('source_roots: ["."]', 'source_roots: ["backend"]'))
    res_ok = evaluate(cfg_ok, files, resolve_imports(files, cfg_ok.source_roots))
    assert res_ok.passed is True
    assert res_ok.findings == ()


def test_syntax_error_message_includes_python_version() -> None:
    cfg = parse_config(
        """\
version: "1.0"
language: "python"
source_roots: ["."]
layers: {}
rules: []
"""
    )
    files = [_pf("bad.py", "def broken(:\n    pass\n")]
    result = evaluate(cfg, files, resolve_imports(files, cfg.source_roots))

    expected_py = f"(checked with Python {sys.version_info.major}.{sys.version_info.minor})"
    assert result.passed is False
    assert result.findings[0].rule_id == "syntax-error"
    assert expected_py in result.findings[0].message
