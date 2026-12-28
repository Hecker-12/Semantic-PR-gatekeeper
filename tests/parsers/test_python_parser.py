"""Unit tests for the Tree-sitter Python parser and Pydantic models."""

from __future__ import annotations

import hashlib
import warnings
from pathlib import Path, PurePosixPath, PureWindowsPath

import pytest
from pydantic import ValidationError

from gatekeeper.parsers import (
    Definition,
    DynamicImport,
    ImportedName,
    ImportStatement,
    module_name_from_path,
    parse_file,
    parse_source,
)

DEFAULT_PATH = PurePosixPath("pkg/mod.py")


def test_plain_dotted_aliased_and_comma_imports() -> None:
    source = b"""\
import os
import os.path
import numpy as np
import sys, json as js, urllib.request as req
"""
    parsed = parse_source(source, DEFAULT_PATH)

    assert not parsed.has_syntax_errors
    assert parsed.imports == (
        ImportStatement(
            kind="import",
            module="",
            level=0,
            names=(ImportedName(name="os", alias=None),),
            is_wildcard=False,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="import",
            module="",
            level=0,
            names=(ImportedName(name="os.path", alias=None),),
            is_wildcard=False,
            start_line=2,
            end_line=2,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="import",
            module="",
            level=0,
            names=(ImportedName(name="numpy", alias="np"),),
            is_wildcard=False,
            start_line=3,
            end_line=3,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="import",
            module="",
            level=0,
            names=(
                ImportedName(name="sys", alias=None),
                ImportedName(name="json", alias="js"),
                ImportedName(name="urllib.request", alias="req"),
            ),
            is_wildcard=False,
            start_line=4,
            end_line=4,
            type_checking_only=False,
            function_local=False,
        ),
    )


def test_from_relative_parenthesized_wildcard_and_future_imports() -> None:
    source = b"""\
from __future__ import annotations, division
from pkg.sub import item as alias_item
from . import sibling
from .sub import leaf
from ..up import up_sym
from ...top.deep import (
    first,
    second as two,
)
from ... import *
"""
    parsed = parse_source(source, DEFAULT_PATH)

    assert not parsed.has_syntax_errors
    assert parsed.imports == (
        ImportStatement(
            kind="from",
            module="__future__",
            level=0,
            names=(
                ImportedName(name="annotations", alias=None),
                ImportedName(name="division", alias=None),
            ),
            is_wildcard=False,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="from",
            module="pkg.sub",
            level=0,
            names=(ImportedName(name="item", alias="alias_item"),),
            is_wildcard=False,
            start_line=2,
            end_line=2,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="from",
            module="",
            level=1,
            names=(ImportedName(name="sibling", alias=None),),
            is_wildcard=False,
            start_line=3,
            end_line=3,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="from",
            module="sub",
            level=1,
            names=(ImportedName(name="leaf", alias=None),),
            is_wildcard=False,
            start_line=4,
            end_line=4,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="from",
            module="up",
            level=2,
            names=(ImportedName(name="up_sym", alias=None),),
            is_wildcard=False,
            start_line=5,
            end_line=5,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="from",
            module="top.deep",
            level=3,
            names=(
                ImportedName(name="first", alias=None),
                ImportedName(name="second", alias="two"),
            ),
            is_wildcard=False,
            start_line=6,
            end_line=9,
            type_checking_only=False,
            function_local=False,
        ),
        ImportStatement(
            kind="from",
            module="",
            level=3,
            names=(),
            is_wildcard=True,
            start_line=10,
            end_line=10,
            type_checking_only=False,
            function_local=False,
        ),
    )


def test_type_checking_and_else_elif_branches() -> None:
    source = b"""\
from typing import TYPE_CHECKING
import typing

if TYPE_CHECKING:
    import only_tc
elif TYPE_CHECKING:
    import in_elif
else:
    import in_else

if typing.TYPE_CHECKING:
    if True:
        from mod import nested_tc
else:
    from mod import not_tc
"""
    parsed = parse_source(source, DEFAULT_PATH)

    by_name = {stmt.names[0].name: stmt for stmt in parsed.imports}
    assert by_name["only_tc"].type_checking_only is True
    assert by_name["in_elif"].type_checking_only is False
    assert by_name["in_else"].type_checking_only is False
    assert by_name["nested_tc"].type_checking_only is True
    assert by_name["not_tc"].type_checking_only is False


def test_type_checking_aliases() -> None:
    source = b"""\
import importlib
import other as o
import typing as t
from typing import TYPE_CHECKING as TC

if t.TYPE_CHECKING:
    from .core import Context
    dyn_in_t = importlib.import_module("lazy_mod")
elif t.TYPE_CHECKING:
    import elif_t
else:
    import else_t

if TC:
    import alias_tc
    dyn_in_alias = importlib.import_module("lazy_alias")

if o.TYPE_CHECKING:
    import fake_obj_tc

if UNRELATED:
    import fake_ident_tc
"""
    parsed = parse_source(source, DEFAULT_PATH)

    by_name = {stmt.names[0].name: stmt for stmt in parsed.imports}
    assert by_name["Context"].type_checking_only is True
    assert by_name["alias_tc"].type_checking_only is True
    assert by_name["elif_t"].type_checking_only is False
    assert by_name["else_t"].type_checking_only is False
    assert by_name["fake_obj_tc"].type_checking_only is False
    assert by_name["fake_ident_tc"].type_checking_only is False

    dyn_by_mod = {d.target: d for d in parsed.dynamic_imports}
    assert dyn_by_mod["lazy_mod"].type_checking_only is True
    assert dyn_by_mod["lazy_alias"].type_checking_only is True


def test_function_vs_class_scope_and_default_arg_decorator_lambda() -> None:
    source = b"""\
import importlib

class TopClass:
    import class_level_imp
    x = importlib.import_module("in_class_body")

@dec(importlib.import_module("in_decorator"))
def top_fn(default=importlib.import_module("in_default")):
    import fn_local_imp
    class LocalClass:
        import inside_fn_class
    fn = lambda a=importlib.import_module("in_lambda_default"): importlib.import_module("in_lambda_body")
    return fn

top_lambda = lambda a=importlib.import_module("top_lambda_default"): importlib.import_module("top_lambda_body")
"""
    parsed = parse_source(source, DEFAULT_PATH)

    imp_flags = {stmt.names[0].name: stmt.function_local for stmt in parsed.imports}
    assert imp_flags["class_level_imp"] is False
    assert imp_flags["fn_local_imp"] is True
    assert imp_flags["inside_fn_class"] is True

    dyn_flags = {d.target: d.function_local for d in parsed.dynamic_imports}
    assert dyn_flags == {
        "in_class_body": False,
        "in_decorator": False,
        "in_default": False,
        "in_lambda_default": True,  # enclosed by outer top_fn body
        "in_lambda_body": True,
        "top_lambda_default": False,
        "top_lambda_body": True,
    }


def test_dynamic_imports_aliases_unaliased_and_ignored_calls() -> None:
    source = b"""\
import importlib
import importlib as imp
from importlib import import_module
from importlib import import_module as im

a = __import__("pkg.one")
b = importlib.import_module("pkg.two")
c = imp.import_module("pkg.three")
d = import_module("pkg.four")
e = im("pkg.five")
f = importlib.import_module(dynamic_name)
g = importlib.import_module(f"pkg.{part}")
h = getattr(mod, "attr")
"""
    parsed = parse_source(source, DEFAULT_PATH)

    assert parsed.dynamic_imports == (
        DynamicImport(
            callee="__import__",
            target="pkg.one",
            line=6,
            type_checking_only=False,
            function_local=False,
        ),
        DynamicImport(
            callee="importlib.import_module",
            target="pkg.two",
            line=7,
            type_checking_only=False,
            function_local=False,
        ),
        DynamicImport(
            callee="imp.import_module",
            target="pkg.three",
            line=8,
            type_checking_only=False,
            function_local=False,
        ),
        DynamicImport(
            callee="import_module",
            target="pkg.four",
            line=9,
            type_checking_only=False,
            function_local=False,
        ),
        DynamicImport(
            callee="im",
            target="pkg.five",
            line=10,
            type_checking_only=False,
            function_local=False,
        ),
        DynamicImport(
            callee="importlib.import_module",
            target=None,
            line=11,
            type_checking_only=False,
            function_local=False,
        ),
        DynamicImport(
            callee="importlib.import_module",
            target=None,
            line=12,
            type_checking_only=False,
            function_local=False,
        ),
    )


def test_unrelated_local_import_module_not_flagged() -> None:
    source = b"""\
def import_module(name: str) -> str:
    return name

result = import_module("not_a_dynamic_import")
"""
    parsed = parse_source(source, DEFAULT_PATH)

    assert parsed.dynamic_imports == ()
    assert len(parsed.definitions) == 1


def test_imports_inside_strings_and_comments_ignored() -> None:
    source = b'''\
# import os
# from pkg import bad
"""
import fake_module
from importlib import import_module
import_module("fake")
"""
text = "import also_fake; __import__('nope')"
'''
    parsed = parse_source(source, DEFAULT_PATH)

    assert parsed.imports == ()
    assert parsed.dynamic_imports == ()
    assert parsed.definitions == ()
    assert not parsed.has_syntax_errors


def test_decorated_async_and_nested_definitions() -> None:
    source = b"""\
@dataclass
@track("cls")
class Outer(BaseA, pkg.BaseB, metaclass=Meta):
    @property
    def prop(self) -> int:
        return 1

    async def handle(self) -> None:
        def inner_helper() -> None:
            class LocalModel(ModelBase):
                def save(self) -> None:
                    pass
"""
    parsed = parse_source(source, DEFAULT_PATH)

    assert parsed.definitions == (
        Definition(
            kind="class",
            name="Outer",
            qualname="Outer",
            start_line=1,
            def_line=3,
            end_line=12,
            is_async=False,
            decorators=("dataclass", 'track("cls")'),
            bases=("BaseA", "pkg.BaseB"),
        ),
        Definition(
            kind="function",
            name="prop",
            qualname="Outer.prop",
            start_line=4,
            def_line=5,
            end_line=6,
            is_async=False,
            decorators=("property",),
            bases=(),
        ),
        Definition(
            kind="function",
            name="handle",
            qualname="Outer.handle",
            start_line=8,
            def_line=8,
            end_line=12,
            is_async=True,
            decorators=(),
            bases=(),
        ),
        Definition(
            kind="function",
            name="inner_helper",
            qualname="Outer.handle.<locals>.inner_helper",
            start_line=9,
            def_line=9,
            end_line=12,
            is_async=False,
            decorators=(),
            bases=(),
        ),
        Definition(
            kind="class",
            name="LocalModel",
            qualname="Outer.handle.<locals>.inner_helper.<locals>.LocalModel",
            start_line=10,
            def_line=10,
            end_line=12,
            is_async=False,
            decorators=(),
            bases=("ModelBase",),
        ),
        Definition(
            kind="function",
            name="save",
            qualname="Outer.handle.<locals>.inner_helper.<locals>.LocalModel.save",
            start_line=11,
            def_line=11,
            end_line=12,
            is_async=False,
            decorators=(),
            bases=(),
        ),
    )


def test_syntax_errors_return_partial_results() -> None:
    source = b"""\
import os

def broken(:
    import sys

x = )
"""
    parsed = parse_source(source, DEFAULT_PATH)

    assert parsed.has_syntax_errors is True
    assert parsed.error_lines == (3, 6)
    imported = [stmt.names[0].name for stmt in parsed.imports]
    assert "os" in imported
    assert "sys" in imported
    assert parsed.definitions[0].name == "broken"


def test_bom_and_crlf_normalization_hash() -> None:
    lf_bytes = b"import os\n\ndef run() -> None:\n    pass\n"
    crlf_with_bom = b"\xef\xbb\xbfimport os\r\n\r\ndef run() -> None:\r\n    pass\r\n"

    parsed_lf = parse_source(lf_bytes, DEFAULT_PATH)
    parsed_crlf = parse_source(crlf_with_bom, DEFAULT_PATH)

    expected_hash = hashlib.sha256(lf_bytes).hexdigest()
    assert parsed_lf.content_hash == expected_hash
    assert parsed_crlf.content_hash == expected_hash
    assert parsed_lf.imports == parsed_crlf.imports
    assert parsed_lf.definitions == parsed_crlf.definitions


def test_module_name_and_cross_platform_paths(tmp_path: Path) -> None:
    assert module_name_from_path(PurePosixPath("a/b.py")) == "a.b"
    assert module_name_from_path(PureWindowsPath("a\\b.py")) == "a.b"
    assert module_name_from_path(PureWindowsPath("Pkg\\SubMod\\__init__.py")) == "Pkg.SubMod"
    assert module_name_from_path(PurePosixPath("a/__init__.py")) == "a"
    assert module_name_from_path(PurePosixPath("namespace/leaf.py")) == "namespace.leaf"
    assert module_name_from_path(PurePosixPath("__init__.py")) is None
    assert module_name_from_path(PurePosixPath("a/readme.md")) is None
    assert module_name_from_path(PurePosixPath("not-a-pkg/mod.py")) is None

    with pytest.raises(ValueError):
        module_name_from_path(PurePosixPath("/abs/path.py"))
    with pytest.raises(ValueError):
        module_name_from_path(PureWindowsPath("C:\\abs\\path.py"))

    parsed_win = parse_source(b"x = 1\n", PureWindowsPath("Pkg\\Sub\\Item.py"))
    assert parsed_win.path == "Pkg/Sub/Item.py"
    assert parsed_win.module == "Pkg.Sub.Item"
    assert parsed_win.is_package is False

    pkg_dir = tmp_path / "pkg"
    pkg_dir.mkdir()
    init_file = pkg_dir / "__init__.py"
    init_file.write_text("import json\n", encoding="utf-8")

    parsed_pkg = parse_file(init_file, tmp_path)
    assert parsed_pkg.path == "pkg/__init__.py"
    assert parsed_pkg.module == "pkg"
    assert parsed_pkg.is_package is True
    assert parsed_pkg.imports[0].names == (ImportedName(name="json", alias=None),)


def test_model_validators_and_immutability() -> None:
    valid = ImportStatement(
        kind="import",
        module="",
        level=0,
        names=(ImportedName(name="os", alias=None),),
        is_wildcard=False,
        start_line=1,
        end_line=1,
        type_checking_only=False,
        function_local=False,
    )
    with pytest.raises(ValidationError):
        valid.module = "other"  # type: ignore[misc]

    with pytest.raises(ValidationError):
        ImportedName(name="os", extra_field="bad")  # type: ignore[call-arg]

    # level > 0 requires kind="from"
    with pytest.raises(ValidationError):
        ImportStatement(
            kind="import",
            module="",
            level=1,
            names=(ImportedName(name="os"),),
            is_wildcard=False,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        )

    # negative level rejected
    with pytest.raises(ValidationError):
        ImportStatement(
            kind="from",
            module="pkg",
            level=-1,
            names=(ImportedName(name="x"),),
            is_wildcard=False,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        )

    # is_wildcard requires kind="from"
    with pytest.raises(ValidationError):
        ImportStatement(
            kind="import",
            module="",
            level=0,
            names=(),
            is_wildcard=True,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        )

    # is_wildcard=True requires empty names
    with pytest.raises(ValidationError):
        ImportStatement(
            kind="from",
            module="pkg",
            level=0,
            names=(ImportedName(name="*"),),
            is_wildcard=True,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        )

    # is_wildcard=False requires non-empty names
    with pytest.raises(ValidationError):
        ImportStatement(
            kind="from",
            module="pkg",
            level=0,
            names=(),
            is_wildcard=False,
            start_line=1,
            end_line=1,
            type_checking_only=False,
            function_local=False,
        )


def test_ast_parse_catches_indentation_error_and_preserves_partial_results() -> None:
    parsed = parse_source(b"def f():\nimport a\n", DEFAULT_PATH)

    assert parsed.has_syntax_errors is True
    assert 2 in parsed.error_lines
    assert [d.name for d in parsed.definitions] == ["f"]
    assert parsed.imports[0].names == (ImportedName(name="a", alias=None),)

    with warnings.catch_warnings(record=True) as recorded:
        warnings.simplefilter("always")
        warn_parsed = parse_source(b'pattern = "\\d+"\n', DEFAULT_PATH)

    assert not warn_parsed.has_syntax_errors
    assert not any(issubclass(w.category, SyntaxWarning) for w in recorded)

    null_parsed = parse_source(b"\x00x = 1\n", DEFAULT_PATH)
    assert null_parsed.has_syntax_errors is True


def test_dotted_names_and_spaced_relative_dots() -> None:
    source = b"""\
from a . b import c
import a . b
from . . import x
from . . a . b import c as d
"""
    parsed = parse_source(source, DEFAULT_PATH)

    assert not parsed.has_syntax_errors
    assert [(s.kind, s.module, s.level, s.names) for s in parsed.imports] == [
        ("from", "a.b", 0, (ImportedName(name="c", alias=None),)),
        ("import", "", 0, (ImportedName(name="a.b", alias=None),)),
        ("from", "", 2, (ImportedName(name="x", alias=None),)),
        ("from", "a.b", 2, (ImportedName(name="c", alias="d"),)),
    ]


def test_parse_file_rejects_parent_escape(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n", encoding="utf-8")

    with pytest.raises(ValueError):
        parse_file(repo / ".." / "outside.py", repo)


def test_parse_file_rejects_symlink_escape(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n", encoding="utf-8")
    link = repo / "escaped.py"

    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted on this Windows environment")

    with pytest.raises(ValueError):
        parse_file(link, repo)


def test_global_declaration_qualname() -> None:
    source = b"""\
def outer():
    global g_fn, GCls

    def g_fn():
        def inner():
            pass

    class GCls:
        def method(self):
            def inner2():
                pass

    def local_fn():
        def deep_local():
            pass
"""
    parsed = parse_source(source, DEFAULT_PATH)

    assert [(d.name, d.qualname) for d in parsed.definitions] == [
        ("outer", "outer"),
        ("g_fn", "g_fn"),
        ("inner", "g_fn.<locals>.inner"),
        ("GCls", "GCls"),
        ("method", "GCls.method"),
        ("inner2", "GCls.method.<locals>.inner2"),
        ("local_fn", "outer.<locals>.local_fn"),
        ("deep_local", "outer.<locals>.local_fn.<locals>.deep_local"),
    ]


def test_root_init_is_package_true() -> None:
    root_init = parse_source(b"x = 1\n", PurePosixPath("__init__.py"))
    assert root_init.module is None
    assert root_init.is_package is True

    bad_dir_init = parse_source(b"x = 1\n", PurePosixPath("bad-pkg/__init__.py"))
    assert bad_dir_init.module is None
    assert bad_dir_init.is_package is True


def test_probe_b_class_inside_function_method_qualname() -> None:
    parsed = parse_source(
        b"def f():\n    class C:\n        def m(self): pass\n",
        DEFAULT_PATH,
    )

    assert not parsed.has_syntax_errors
    assert [(d.name, d.qualname) for d in parsed.definitions] == [
        ("f", "f"),
        ("C", "f.<locals>.C"),
        ("m", "f.<locals>.C.m"),
    ]


def test_probe_c_nested_function_default_inside_outer_function() -> None:
    parsed = parse_source(
        b"def o():\n    def i(x=__import__('a')): pass\n",
        DEFAULT_PATH,
    )

    assert not parsed.has_syntax_errors
    assert parsed.dynamic_imports == (
        DynamicImport(
            callee="__import__",
            target="a",
            line=2,
            type_checking_only=False,
            function_local=True,
        ),
    )


def test_probe_e_function_inside_type_checking() -> None:
    parsed = parse_source(
        b"if TYPE_CHECKING:\n    def f():\n        import a\n",
        DEFAULT_PATH,
    )

    assert not parsed.has_syntax_errors
    assert parsed.imports == (
        ImportStatement(
            kind="import",
            module="",
            level=0,
            names=(ImportedName(name="a", alias=None),),
            is_wildcard=False,
            start_line=3,
            end_line=3,
            type_checking_only=True,
            function_local=True,
        ),
    )


def test_probe_f_fstring_and_bytes_dynamic_import_targets() -> None:
    parsed = parse_source(
        b"__import__(f'a{b}')\n__import__(b'a')\n",
        DEFAULT_PATH,
    )

    assert not parsed.has_syntax_errors
    assert parsed.dynamic_imports == (
        DynamicImport(
            callee="__import__",
            target=None,
            line=1,
            type_checking_only=False,
            function_local=False,
        ),
        DynamicImport(
            callee="__import__",
            target=None,
            line=2,
            type_checking_only=False,
            function_local=False,
        ),
    )


def test_probe_g_keyword_arg_dynamic_import_target() -> None:
    parsed = parse_source(
        b"import importlib\nimportlib.import_module(name='a')\n",
        DEFAULT_PATH,
    )

    assert not parsed.has_syntax_errors
    assert parsed.dynamic_imports == (
        DynamicImport(
            callee="importlib.import_module",
            target=None,
            line=2,
            type_checking_only=False,
            function_local=False,
        ),
    )


def test_lone_cr_normalized_before_hashing_and_parsing() -> None:
    cr_source = b"# note\rimport os\r"
    lf_source = b"# note\nimport os\n"

    parsed = parse_source(cr_source, DEFAULT_PATH)
    parsed_lf = parse_source(lf_source, DEFAULT_PATH)

    assert not parsed.has_syntax_errors
    assert parsed.content_hash == parsed_lf.content_hash
    assert parsed.imports == (
        ImportStatement(
            kind="import",
            module="",
            level=0,
            names=(ImportedName(name="os", alias=None),),
            is_wildcard=False,
            start_line=2,
            end_line=2,
            type_checking_only=False,
            function_local=False,
        ),
    )


def test_non_utf8_encoding_cookie_flagged() -> None:
    parsed = parse_source(b"# coding: utf-7\n#+AAo-import os\n", DEFAULT_PATH)

    assert parsed.has_syntax_errors is True
    assert 1 in parsed.error_lines


def test_nfkc_normalization_for_identifiers() -> None:
    source = (
        "# \uff49\uff4d\uff50\uff4f\uff52\uff54 test\n"
        "import \uff4fs\n"
        "from \uff49\uff4d\uff50\uff4f\uff52\uff54\uff4c\uff49\uff42 import \uff49\uff4d\uff50\uff4f\uff52\uff54_\uff4d\uff4f\uff44\uff55\uff4c\uff45 as \uff49\uff4d\n"
        "def \uff46\uff4e():\n"
        "    return \uff49\uff4d('pkg')\n"
    ).encode("utf-8")

    parsed = parse_source(source, DEFAULT_PATH)

    assert not parsed.has_syntax_errors
    assert parsed.imports[0].names == (ImportedName(name="os", alias=None),)
    assert parsed.imports[1].module == "importlib"
    assert parsed.imports[1].names == (ImportedName(name="import_module", alias="im"),)
    assert parsed.definitions[0].name == "fn"
    assert parsed.definitions[0].qualname == "fn"
    assert parsed.dynamic_imports == (
        DynamicImport(
            callee="im",
            target="pkg",
            line=5,
            type_checking_only=False,
            function_local=True,
        ),
    )


def test_parse_file_preserves_in_repo_symlink_path(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    routes = repo / "routes"
    services = repo / "services"
    routes.mkdir(parents=True)
    services.mkdir(parents=True)

    target = services / "y.py"
    target.write_text("import json\n", encoding="utf-8")
    link = routes / "x.py"

    try:
        link.symlink_to(Path("..") / "services" / "y.py")
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation is not permitted on this Windows environment")

    parsed = parse_file(link, repo)
    assert parsed.path == "routes/x.py"
    assert parsed.module == "routes.x"
    assert parsed.imports[0].names == (ImportedName(name="json", alias=None),)
