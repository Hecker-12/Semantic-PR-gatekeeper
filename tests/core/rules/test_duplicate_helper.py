"""Tests for Phase 2A deterministic `duplicate_helper` detection."""

from __future__ import annotations

import subprocess
from pathlib import Path, PurePosixPath

import pytest
from typer.testing import CliRunner

import gatekeeper.cli.main as cli_main
from gatekeeper.core.check import run_check
from gatekeeper.core.config import parse_config
from gatekeeper.core.graph import resolve_imports
from gatekeeper.core.rules import evaluate
from gatekeeper.parsers import parse_source

runner = CliRunner()

DUP_ARCH_YAML = """\
version: "1.0"
language: "python"
source_roots: ["."]

layers:
  utils:
    paths: ["utils/**"]
  services:
    paths: ["services/**"]

rules:
  - id: "no-duplicate-helpers"
    check: "duplicate_helper"
    description: "Flag structurally identical helpers."
    similarity_threshold: 0.85
    severity: "warning"
"""


def _pf(rel_path: str, code: str):
    return parse_source(code.encode("utf-8"), PurePosixPath(rel_path))


def _eval_files(files: list[tuple[str, str]], yaml_text: str = DUP_ARCH_YAML):
    cfg = parse_config(yaml_text)
    parsed = [_pf(path, code) for path, code in files]
    resolution = resolve_imports(parsed, cfg.source_roots)
    return evaluate(cfg, parsed, resolution)


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        shell=False,
        check=True,
    )
    return proc.stdout.strip()


def _commit_files(repo: Path, files: dict[str, str], message: str) -> None:
    for rel, content in files.items():
        dest = repo / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)


def _init_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    _commit_files(repo, files, "initial")
    return repo


def test_matches_renamed_copy_ignoring_formatting_comments_docstrings_and_quotes() -> None:
    src_a = '''\
def compute_score(items, factor):
    """Original docstring."""
    # Step 1
    total = 0
    for item in items:
        total += item * factor + 1000
    label = "done"
    return (label, total)
'''
    src_b = '''\
def   calc_points(  values ,  scale ):
    """Completely different doc."""
    acc=0 # init
    for val in values:
        # accumulate
        acc += (val * scale) + 1_000
    tag = 'done'
    return (tag, acc)
'''
    result = _eval_files([("utils/a.py", src_a), ("services/b.py", src_b)])

    assert result.passed is True
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.rule_id == "no-duplicate-helpers"
    assert finding.severity == "warning"
    assert finding.path == "utils/a.py"
    assert finding.line == 1
    assert finding.related == ("services/b.py",)
    assert "calc_points" in finding.message
    assert "services/b.py:1" in finding.message
    assert "similarity_threshold" in finding.message
    assert "unused" in finding.message


def test_matches_same_file_duplicate_naming_earlier_definition() -> None:
    src = """\
def first_helper(items, factor):
    total = 0
    for item in items:
        total += item * factor
    return total

def second_helper(values, multiplier):
    acc = 0
    for val in values:
        acc += val * multiplier
    return acc
"""
    result = _eval_files([("utils/math_ops.py", src)])
    assert result.passed is True
    assert len(result.findings) == 1
    assert result.findings[0].path == "utils/math_ops.py"
    assert result.findings[0].line == 7
    assert "first_helper" in result.findings[0].message
    assert "utils/math_ops.py:1" in result.findings[0].message


def test_matches_direct_self_recursive_renamed_copy() -> None:
    src_a = """\
def walk_tree(node, acc):
    if node is None:
        return acc
    next_acc = acc + node.value
    return walk_tree(node.next, next_acc)
"""
    src_b = """\
def traverse(curr, total):
    if curr is None:
        return total
    updated = total + curr.value
    return traverse(curr.next, updated)
"""
    result = _eval_files([("utils/a.py", src_a), ("utils/b.py", src_b)])
    assert result.passed is True
    assert len(result.findings) == 1
    assert result.findings[0].path == "utils/b.py"
    assert "walk_tree" in result.findings[0].message


def test_recursive_call_does_not_match_call_to_different_function() -> None:
    src_a = """\
def walk_tree(node, acc):
    if node is None:
        return acc
    next_acc = acc + node.value
    return walk_tree(node.next, next_acc)
"""
    src_b = """\
def traverse(curr, total):
    if curr is None:
        return total
    updated = total + curr.value
    return other_walker(curr.next, updated)
"""
    result = _eval_files([("utils/a.py", src_a), ("utils/b.py", src_b)])
    assert result.findings == ()


def test_matches_comprehension_and_fstring_with_renamed_locals() -> None:
    src_a = """\
def format_items(items, prefix):
    filtered = [x.strip() for x in items if x]
    joined = ",".join(filtered)
    return f"{prefix}:{joined}"
"""
    src_b = """\
def render_entries(entries, head):
    cleaned = [entry.strip() for entry in entries if entry]
    combined = ','.join(cleaned)
    return f'{head}:{combined}'
"""
    result = _eval_files([("utils/a.py", src_a), ("utils/b.py", src_b)])
    assert len(result.findings) == 1


@pytest.mark.parametrize(
    ("label", "code_a", "code_b"),
    [
        (
            "inconsistent_param_rename",
            """\
def f(a, b):
    x = a + b
    y = x * 2
    return y
""",
            """\
def g(p, q):
    x = q + p
    y = x * 2
    return y
""",
        ),
        (
            "changed_int_literal",
            """\
def f(items):
    total = 0
    for item in items:
        total += item + 1
    return total
""",
            """\
def g(items):
    total = 0
    for item in items:
        total += item + 2
    return total
""",
        ),
        (
            "int_vs_float_literal",
            """\
def f(items):
    total = 0
    for item in items:
        total += item + 1
    return total
""",
            """\
def g(items):
    total = 0
    for item in items:
        total += item + 1.0
    return total
""",
        ),
        (
            "bool_vs_int_literal",
            """\
def f(items):
    flag = True
    for item in items:
        flag = flag or bool(item)
    return flag
""",
            """\
def g(items):
    flag = 1
    for item in items:
        flag = flag or bool(item)
    return flag
""",
        ),
        (
            "changed_string_literal",
            """\
def f(name):
    cleaned = name.strip()
    label = f"{cleaned}:ok"
    return label + "!"
""",
            """\
def g(name):
    cleaned = name.strip()
    label = f"{cleaned}:err"
    return label + "!"
""",
        ),
        (
            "changed_operator",
            """\
def f(a, b):
    x = a + b
    y = x * 2
    return y
""",
            """\
def g(a, b):
    x = a - b
    y = x * 2
    return y
""",
        ),
        (
            "changed_augmented_operator",
            """\
def f(items):
    total = 0
    for item in items:
        total += item
    return total
""",
            """\
def g(items):
    total = 0
    for item in items:
        total -= item
    return total
""",
        ),
        (
            "changed_called_function",
            """\
def f(items):
    a = normalize_a(items)
    b = validate(a)
    return persist(b)
""",
            """\
def g(items):
    a = normalize_b(items)
    b = validate(a)
    return persist(b)
""",
        ),
        (
            "changed_attribute",
            """\
def f(obj):
    a = obj.first
    b = obj.second
    return a + b
""",
            """\
def g(obj):
    a = obj.first
    b = obj.third
    return a + b
""",
        ),
        (
            "changed_keyword_argument",
            """\
def f(value):
    a = transform(mode=value)
    b = check(a)
    return b
""",
            """\
def g(value):
    a = transform(kind=value)
    b = check(a)
    return b
""",
        ),
        (
            "async_vs_sync",
            """\
def f(items):
    total = 0
    for item in items:
        total += item
    return total
""",
            """\
async def g(items):
    total = 0
    for item in items:
        total += item
    return total
""",
        ),
        (
            "changed_global_name",
            """\
def f(value):
    global COUNTER_A
    COUNTER_A += value
    return COUNTER_A
""",
            """\
def g(value):
    global COUNTER_B
    COUNTER_B += value
    return COUNTER_B
""",
        ),
        (
            "changed_local_import",
            """\
def f(raw):
    import json
    data = json.loads(raw)
    return data
""",
            """\
def g(raw):
    import yaml
    data = yaml.loads(raw)
    return data
""",
        ),
        # 5 pairs that collided under the Tree-sitter fingerprinter (must NOT match):
        (
            "slice_lower_vs_upper",
            """\
def f(x):
    a = x[1:]
    b = len(a)
    return b
""",
            """\
def g(x):
    a = x[:1]
    b = len(a)
    return b
""",
        ),
        (
            "slice_step_vs_upper",
            """\
def f(x):
    a = x[::2]
    b = len(a)
    return b
""",
            """\
def g(x):
    a = x[:2]
    b = len(a)
    return b
""",
        ),
        (
            "fstring_format_spec",
            """\
def f(x):
    a = f"{x:>9}"
    b = len(a)
    return b
""",
            """\
def g(x):
    a = f"{x:<9}"
    b = len(a)
    return b
""",
        ),
        (
            "match_positive_vs_negative_literal",
            """\
def f(x):
    match x:
        case 1 | 2:
            a = 1
            return a
""",
            """\
def g(x):
    match x:
        case -1 | 2:
            a = 1
            return a
""",
        ),
        # 10 regression pairs that must continue NOT matching after ast rewrite:
        (
            "in_vs_not_in",
            """\
def f(x, items):
    flag = x in items
    out = bool(flag)
    return out
""",
            """\
def g(x, items):
    flag = x not in items
    out = bool(flag)
    return out
""",
        ),
        (
            "is_vs_is_not",
            """\
def f(x, y):
    flag = x is y
    out = bool(flag)
    return out
""",
            """\
def g(x, y):
    flag = x is not y
    out = bool(flag)
    return out
""",
        ),
        (
            "and_vs_or",
            """\
def f(x, y):
    flag = x and y
    out = bool(flag)
    return out
""",
            """\
def g(x, y):
    flag = x or y
    out = bool(flag)
    return out
""",
        ),
        (
            "yield_vs_yield_from",
            """\
def f(items):
    count = 0
    for item in items:
        count += 1
        yield item
""",
            """\
def g(items):
    count = 0
    for item in items:
        count += 1
        yield from item
""",
        ),
        (
            "break_vs_continue",
            """\
def f(items):
    for item in items:
        if item:
            break
    return len(items)
""",
            """\
def g(items):
    for item in items:
        if item:
            continue
    return len(items)
""",
        ),
        (
            "list_vs_tuple",
            """\
def f(x, y):
    seq = [x, y]
    size = len(seq)
    return size
""",
            """\
def g(x, y):
    seq = (x, y)
    size = len(seq)
    return size
""",
        ),
        (
            "star_vs_double_star_call",
            """\
def f(x):
    res = h(*x)
    out = process(res)
    return out
""",
            """\
def g(x):
    res = h(**x)
    out = process(res)
    return out
""",
        ),
        (
            "singleton_tuple_vs_value",
            """\
def f(x):
    y = x,
    z = process(y)
    return z
""",
            """\
def g(x):
    y = x
    z = process(y)
    return z
""",
        ),
        (
            "except_vs_except_star",
            """\
def f(fn):
    try:
        return fn()
    except ValueError:
        return 0
""",
            """\
def g(fn):
    try:
        return fn()
    except* ValueError:
        return 0
""",
        ),
        (
            "kwonly_vs_posonly_params",
            """\
def f(*, x):
    a = x + 1
    b = a * 2
    return b
""",
            """\
def g(x, /):
    a = x + 1
    b = a * 2
    return b
""",
        ),
    ],
)
def test_structural_differences_do_not_match(
    label: str,
    code_a: str,
    code_b: str,
) -> None:
    result = _eval_files([("utils/a.py", code_a), ("utils/b.py", code_b)])
    assert result.findings == (), f"Unexpected match for case {label!r}: {result.findings}"


def test_relative_import_levels_do_not_match() -> None:
    result = _eval_files(
        [
            ("utils/__init__.py", ""),
            ("utils/pkg/__init__.py", ""),
            ("utils/pkg/z.py", "def z(x):\n    return x\n"),
            ("utils/pkg/sub/__init__.py", ""),
            ("utils/pkg/sub/z.py", "def z(x):\n    return x\n"),
            (
                "utils/pkg/sub/a.py",
                "def f(x):\n    from . import z\n    a = z(x)\n    return a\n",
            ),
            (
                "utils/pkg/sub/b.py",
                "def g(x):\n    from .. import z\n    a = z(x)\n    return a\n",
            ),
        ]
    )
    assert result.findings == ()


def test_skips_trivial_functions_and_dunder_methods() -> None:
    src_a = """\
class Alpha:
    def __init__(self, first, second, third):
        self.first = first
        self.second = second
        self.third = third
        self.ready = True

    def __repr__(self):
        parts = [str(self.first), str(self.second)]
        joined = ",".join(parts)
        return f"Alpha({joined})"

def small_two_stmt(items):
    total = sum(items)
    return total * 2
"""
    src_b = """\
class Beta:
    def __init__(self, a, b, c):
        self.first = a
        self.second = b
        self.third = c
        self.ready = True

    def __repr__(self):
        chunks = [str(self.first), str(self.second)]
        text = ",".join(chunks)
        return f"Alpha({text})"

def other_two_stmt(values):
    acc = sum(values)
    return acc * 2
"""
    result = _eval_files([("utils/a.py", src_a), ("utils/b.py", src_b)])
    assert result.findings == ()


def test_similarity_threshold_values_remain_valid_and_cli_exits_0(tmp_path: Path) -> None:
    for threshold in (0.0, 0.85, 1.0):
        yaml_text = DUP_ARCH_YAML.replace("0.85", str(threshold))
        cfg = parse_config(yaml_text)
        assert cfg.rules[0].similarity_threshold == threshold  # type: ignore[union-attr]

    (tmp_path / "utils").mkdir()
    (tmp_path / "services").mkdir()
    (tmp_path / "architecture.yaml").write_text(DUP_ARCH_YAML, encoding="utf-8")
    (tmp_path / "utils" / "a.py").write_text(
        "def f(xs):\n    t = 0\n    for x in xs:\n        t += x\n    return t\n",
        encoding="utf-8",
    )
    (tmp_path / "services" / "b.py").write_text(
        "def g(ys):\n    s = 0\n    for y in ys:\n        s += y\n    return s\n",
        encoding="utf-8",
    )
    res = runner.invoke(cli_main.app, ["check", "--path", str(tmp_path)])
    assert res.exit_code == 0
    assert "no-duplicate-helpers" in res.output
    assert "PASSED:" in res.output
    assert "0 blocking, 1 warning" in res.output


def test_base_diff_hides_preexisting_shifted_and_moved_code_and_flags_new_copies(
    tmp_path: Path,
) -> None:
    helper_orig = """\
def sum_scaled(items, factor):
    total = 0
    for item in items:
        total += item * factor
    return total
"""
    helper_dup = """\
def accum_scaled(values, mult):
    acc = 0
    for val in values:
        acc += val * mult
    return acc
"""
    helper_renamed_moved = """\
def moved_helper(nums, rate):
    running = 0
    for num in nums:
        running += num * rate
    return running
"""
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": DUP_ARCH_YAML,
            "utils/a.py": helper_orig,
            "services/b.py": helper_dup,
        },
    )
    _git(repo, "checkout", "-b", "feature")

    # 1. Pre-existing duplicate pair unchanged -> hidden.
    unchanged = run_check(repo, base="main")
    assert unchanged.evaluation.findings == ()
    assert unchanged.preexisting_hidden == 1

    # 2. Shift lines in utils/a.py -> still hidden.
    _commit_files(repo, {"utils/a.py": "\n" * 8 + helper_orig}, "shift lines")
    shifted = run_check(repo, base="main")
    assert shifted.evaluation.findings == ()
    assert shifted.preexisting_hidden == 1

    # 3. Move & rename services/b.py -> services/moved.py -> still hidden (net 0 new copies).
    (repo / "services" / "b.py").unlink()
    _git(repo, "add", "-A")
    _commit_files(repo, {"services/moved.py": helper_renamed_moved}, "move and rename")
    moved = run_check(repo, base="main")
    assert moved.evaluation.findings == ()
    assert moved.preexisting_hidden == 1

    # 4. Add a genuinely new 3rd copy (distinct path & name) -> reported, naming existing helper.
    helper_third = """\
def third_scaled_copy(entries, weight):
    subtotal = 0
    for entry in entries:
        subtotal += entry * weight
    return subtotal
"""
    _commit_files(repo, {"services/z_copy.py": helper_third}, "add new copy")
    added = run_check(repo, base="main")
    assert added.evaluation.passed is True
    assert added.preexisting_hidden == 1
    assert len(added.evaluation.findings) == 1
    f = added.evaluation.findings[0]
    assert f.rule_id == "no-duplicate-helpers"
    assert f.severity == "warning"
    assert f.path == "services/z_copy.py"
    assert f.line == 1
    assert "moved_helper" in f.message
    assert "services/moved.py:1" in f.message


def test_base_diff_flags_new_copy_of_unique_base_helper_and_two_new_copies(
    tmp_path: Path,
) -> None:
    base_unique = """\
def calc_tax(items, rate):
    total = 0
    for item in items:
        total += item * rate
    return total
"""
    brand_new = """\
def make_key(parts, sep):
    cleaned = [p.strip() for p in parts if p]
    joined = sep.join(cleaned)
    return joined.lower()
"""
    brand_new_copy = """\
def build_slug(tokens, delim):
    trimmed = [t.strip() for t in tokens if t]
    merged = delim.join(trimmed)
    return merged.lower()
"""
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": DUP_ARCH_YAML,
            "utils/tax.py": "\n\n" + base_unique,
            "services/edit_me.py": "def placeholder(x):\n    y = x + 1\n    z = y * 2\n    return z\n",
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(
        repo,
        {
            # Existing unique function edited to duplicate utils/tax.py:3
            "services/edit_me.py": base_unique.replace("calc_tax", "recomputed_tax"),
            # Two brand-new identical helpers added in the same PR
            "services/new_a.py": brand_new,
            "services/new_b.py": brand_new_copy,
        },
        "add duplicate via edit and two new identical helpers",
    )

    res = run_check(repo, base="main")
    assert res.evaluation.passed is True
    assert res.preexisting_hidden == 0
    assert [(f.path, f.line) for f in res.evaluation.findings] == [
        ("services/edit_me.py", 1),
        ("services/new_b.py", 1),
    ]
    assert "calc_tax" in res.evaluation.findings[0].message
    assert "utils/tax.py:3" in res.evaluation.findings[0].message
    assert "make_key" in res.evaluation.findings[1].message
    assert "services/new_a.py:1" in res.evaluation.findings[1].message


def test_suppresses_nested_duplicates_inside_reported_outer_copy() -> None:
    src_a = """\
def filter_nodes(nodes, ignored):
    def filter_iter(items):
        def iterate(node):
            seen = set()
            for neighbor in items(node):
                if neighbor not in ignored and neighbor not in seen:
                    seen.add(neighbor)
                    yield neighbor
        wrapped = iterate
        return wrapped
    result = filter_iter(nodes)
    return result
"""
    src_b = """\
def prune_vertices(vertices, ignored):
    def wrap_iter(source):
        def step(vertex):
            visited = set()
            for nxt in source(vertex):
                if nxt not in ignored and nxt not in visited:
                    visited.add(nxt)
                    yield nxt
        fn = step
        return fn
    out = wrap_iter(vertices)
    return out
"""
    result = _eval_files([("utils/a.py", src_a), ("utils/b.py", src_b)])
    assert result.passed is True
    assert [(f.path, f.line) for f in result.findings] == [("utils/b.py", 1)]
    assert "filter_nodes" in result.findings[0].message
    assert "utils/a.py:1" in result.findings[0].message


def test_reports_nested_duplicate_when_outer_functions_differ() -> None:
    src_a = """\
def outer_one(items, factor):
    def scale(values):
        total = 0
        for v in values:
            total += v * factor
        return total
    x = scale(items)
    return x + 1
"""
    src_b = """\
def outer_two(items, factor):
    def multiply_all(nums):
        acc = 0
        for n in nums:
            acc += n * factor
        return acc
    y = multiply_all(items)
    return y * 2
"""
    result = _eval_files([("utils/a.py", src_a), ("utils/b.py", src_b)])
    assert result.passed is True
    assert [(f.path, f.line) for f in result.findings] == [("utils/b.py", 2)]
    assert "outer_one.<locals>.scale" in result.findings[0].message
    assert "utils/a.py:2" in result.findings[0].message


def test_base_diff_suppresses_nested_duplicates_inside_new_outer_copy(
    tmp_path: Path,
) -> None:
    outer_orig = """\
def filter_nodes(nodes, ignored):
    def filter_iter(items):
        def iterate(node):
            seen = set()
            for neighbor in items(node):
                if neighbor not in ignored and neighbor not in seen:
                    seen.add(neighbor)
                    yield neighbor
        wrapped = iterate
        return wrapped
    result = filter_iter(nodes)
    return result
"""
    outer_copy = """\
def prune_vertices(vertices, ignored):
    def wrap_iter(source):
        def step(vertex):
            visited = set()
            for nxt in source(vertex):
                if nxt not in ignored and nxt not in visited:
                    visited.add(nxt)
                    yield nxt
        fn = step
        return fn
    out = wrap_iter(vertices)
    return out
"""
    repo = _init_repo(
        tmp_path,
        {
            "architecture.yaml": DUP_ARCH_YAML,
            "utils/a.py": outer_orig,
        },
    )
    _git(repo, "checkout", "-b", "feature")
    _commit_files(repo, {"services/b.py": outer_copy}, "add duplicated outer function")

    res = run_check(repo, base="main")
    assert res.evaluation.passed is True
    assert res.preexisting_hidden == 0
    assert [(f.path, f.line) for f in res.evaluation.findings] == [("services/b.py", 1)]
    assert "filter_nodes" in res.evaluation.findings[0].message
    assert "utils/a.py:1" in res.evaluation.findings[0].message


def test_skips_function_when_fingerprinting_raises_recursion_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ast as stdlib_ast

    real_dump = stdlib_ast.dump

    def boom_on_target(node: stdlib_ast.AST, *args, **kwargs) -> str:
        # Target only the function whose body contains the marker string "TRIGGER_DEPTH".
        if any(
            isinstance(n, stdlib_ast.Constant) and n.value == "TRIGGER_DEPTH"
            for n in stdlib_ast.walk(node)
        ):
            raise RecursionError("simulated maximum recursion depth exceeded")
        return real_dump(node, *args, **kwargs)

    monkeypatch.setattr(stdlib_ast, "dump", boom_on_target)

    src_a = """\
def too_deep(x):
    marker = "TRIGGER_DEPTH"
    val = x + 1
    return (marker, val)

def normal_helper(items, factor):
    total = 0
    for item in items:
        total += item * factor
    return total
"""
    src_b = """\
def copied_helper(values, scale):
    acc = 0
    for value in values:
        acc += value * scale
    return acc
"""
    result = _eval_files([("utils/a.py", src_a), ("utils/b.py", src_b)])
    assert result.passed is True
    assert [(f.path, f.line) for f in result.findings] == [("utils/b.py", 1)]
    assert "normal_helper" in result.findings[0].message
    assert "utils/a.py:6" in result.findings[0].message


