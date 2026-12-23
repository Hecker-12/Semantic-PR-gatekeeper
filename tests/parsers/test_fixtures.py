"""Fixture tests verifying exact parsed output for fixtures/sample_repo/."""

from __future__ import annotations

from pathlib import Path

from gatekeeper.parsers import (
    Definition,
    ImportedName,
    ImportStatement,
    parse_file,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_ROOT = REPO_ROOT / "fixtures" / "sample_repo"

EXPECTED_FILES: dict[str, tuple[str, tuple[ImportStatement, ...], tuple[Definition, ...]]] = {
    "repositories/db.py": (
        "repositories.db",
        (),
        (
            Definition(
                kind="function",
                name="save_order",
                qualname="save_order",
                start_line=4,
                def_line=4,
                end_line=6,
                is_async=False,
                decorators=(),
                bases=(),
            ),
        ),
    ),
    "routes/bad_checkout.py": (
        "routes.bad_checkout",
        (
            ImportStatement(
                kind="from",
                module="repositories.db",
                level=0,
                names=(ImportedName(name="save_order", alias=None),),
                is_wildcard=False,
                start_line=3,
                end_line=3,
                type_checking_only=False,
                function_local=False,
            ),
            ImportStatement(
                kind="from",
                module="utils.pricing",
                level=0,
                names=(ImportedName(name="calculate_total", alias=None),),
                is_wildcard=False,
                start_line=4,
                end_line=4,
                type_checking_only=False,
                function_local=False,
            ),
        ),
        (
            Definition(
                kind="function",
                name="checkout",
                qualname="checkout",
                start_line=7,
                def_line=7,
                end_line=10,
                is_async=False,
                decorators=(),
                bases=(),
            ),
        ),
    ),
    "routes/orders.py": (
        "routes.orders",
        (
            ImportStatement(
                kind="from",
                module="services.order_service",
                level=0,
                names=(ImportedName(name="create_order", alias=None),),
                is_wildcard=False,
                start_line=3,
                end_line=3,
                type_checking_only=False,
                function_local=False,
            ),
            ImportStatement(
                kind="from",
                module="utils.pricing",
                level=0,
                names=(ImportedName(name="calculate_total", alias=None),),
                is_wildcard=False,
                start_line=4,
                end_line=4,
                type_checking_only=False,
                function_local=False,
            ),
        ),
        (
            Definition(
                kind="function",
                name="post_order",
                qualname="post_order",
                start_line=7,
                def_line=7,
                end_line=10,
                is_async=False,
                decorators=(),
                bases=(),
            ),
        ),
    ),
    "services/a.py": (
        "services.a",
        (
            ImportStatement(
                kind="from",
                module="services.b",
                level=0,
                names=(ImportedName(name="helper_b", alias=None),),
                is_wildcard=False,
                start_line=3,
                end_line=3,
                type_checking_only=False,
                function_local=False,
            ),
        ),
        (
            Definition(
                kind="function",
                name="helper_a",
                qualname="helper_a",
                start_line=6,
                def_line=6,
                end_line=8,
                is_async=False,
                decorators=(),
                bases=(),
            ),
        ),
    ),
    "services/b.py": (
        "services.b",
        (
            ImportStatement(
                kind="from",
                module="services.a",
                level=0,
                names=(ImportedName(name="helper_a", alias=None),),
                is_wildcard=False,
                start_line=3,
                end_line=3,
                type_checking_only=False,
                function_local=False,
            ),
        ),
        (
            Definition(
                kind="function",
                name="helper_b",
                qualname="helper_b",
                start_line=6,
                def_line=6,
                end_line=8,
                is_async=False,
                decorators=(),
                bases=(),
            ),
        ),
    ),
    "services/order_service.py": (
        "services.order_service",
        (
            ImportStatement(
                kind="from",
                module="repositories.db",
                level=0,
                names=(ImportedName(name="save_order", alias=None),),
                is_wildcard=False,
                start_line=3,
                end_line=3,
                type_checking_only=False,
                function_local=False,
            ),
            ImportStatement(
                kind="from",
                module="utils.pricing",
                level=0,
                names=(ImportedName(name="calculate_total", alias=None),),
                is_wildcard=False,
                start_line=4,
                end_line=4,
                type_checking_only=False,
                function_local=False,
            ),
        ),
        (
            Definition(
                kind="function",
                name="create_order",
                qualname="create_order",
                start_line=7,
                def_line=7,
                end_line=10,
                is_async=False,
                decorators=(),
                bases=(),
            ),
        ),
    ),
    "utils/pricing.py": (
        "utils.pricing",
        (),
        (
            Definition(
                kind="function",
                name="calculate_total",
                qualname="calculate_total",
                start_line=4,
                def_line=4,
                end_line=7,
                is_async=False,
                decorators=(),
                bases=(),
            ),
        ),
    ),
}


def test_sample_repo_contains_expected_python_files() -> None:
    actual_paths = {p.relative_to(FIXTURE_ROOT).as_posix() for p in FIXTURE_ROOT.rglob("*.py")}
    assert actual_paths == set(EXPECTED_FILES)


def test_sample_repo_exact_parse_results() -> None:
    for py_path in sorted(FIXTURE_ROOT.rglob("*.py")):
        rel_str = py_path.relative_to(FIXTURE_ROOT).as_posix()
        expected_module, expected_imports, expected_defs = EXPECTED_FILES[rel_str]

        parsed = parse_file(py_path, FIXTURE_ROOT)

        assert parsed.path == rel_str
        assert parsed.module == expected_module
        assert parsed.is_package is False
        assert parsed.imports == expected_imports
        assert parsed.dynamic_imports == ()
        assert parsed.definitions == expected_defs
        assert parsed.has_syntax_errors is False
        assert parsed.error_lines == ()
