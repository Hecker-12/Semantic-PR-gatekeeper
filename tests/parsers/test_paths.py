"""Unit tests for pure POSIX path, glob, and TS/JS extension helpers."""

from __future__ import annotations

import pytest

from gatekeeper.parsers.paths import (
    TS_JS_CHECKED_EXTS,
    TS_JS_UNCHECKED_CODE_EXTS,
    TS_JS_UNSUPPORTED_EXTS,
    compile_anchored_glob,
    dir_of_posix,
    is_ts_js_checked_path,
    join_posix_path,
    normalize_posix_path,
    normalize_strict_rel_path,
    ts_js_suffix,
)
from gatekeeper.parsers.ts_js_parser import TS_JS_EXTENSIONS


class TestDirOfPosix:
    @pytest.mark.parametrize(
        ("rel_path", "expected"),
        [
            ("a.ts", "."),
            ("src/a.ts", "src"),
            ("src/core/app.ts", "src/core"),
            (".", "."),
            ("", "."),
        ],
    )
    def test_dir_of_posix(self, rel_path: str, expected: str) -> None:
        assert dir_of_posix(rel_path) == expected


class TestNormalizePosixPath:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("", (".", False)),
            (".", (".", False)),
            ("./a/./b", ("a/b", False)),
            ("a//b/", ("a/b", False)),
            ("a/b/../c", ("a/c", False)),
            ("a/..", (".", False)),
            ("..", (None, True)),
            ("a/../../b", (None, True)),
            ("/a/b", ("a/b", False)),
            (r"a\b", (r"a\b", False)),
        ],
    )
    def test_normalize_posix_path(self, raw: str, expected: tuple[str | None, bool]) -> None:
        assert normalize_posix_path(raw) == expected


class TestNormalizeStrictRelPath:
    @pytest.mark.parametrize(
        ("raw", "expected"),
        [
            ("", None),
            (r"src\index.ts", None),
            ("/src/index.ts", None),
            ("..", None),
            ("src/../../outside.ts", None),
            (".", "."),
            ("src/..", "."),
            ("./src/./a/../index.ts", "src/index.ts"),
            ("src//index.ts", "src/index.ts"),
        ],
    )
    def test_normalize_strict_rel_path(self, raw: str, expected: str | None) -> None:
        assert normalize_strict_rel_path(raw) == expected


class TestJoinPosixPath:
    def test_join_relative_and_root_base(self) -> None:
        assert join_posix_path("", "src/a.ts") == ("src/a.ts", False)
        assert join_posix_path(".", "./src/a.ts") == ("src/a.ts", False)
        assert join_posix_path("src/core", "../ui/btn.tsx") == ("src/ui/btn.tsx", False)
        assert join_posix_path("src", "../../escape.ts") == (None, True)

    def test_leading_slash_flag(self) -> None:
        assert join_posix_path("src", "/assets/logo.svg") == ("assets/logo.svg", False)
        assert join_posix_path("src", "/assets/logo.svg", allow_leading_slash=False) == (
            None,
            False,
        )


class TestCompileAnchoredGlob:
    def test_matches_star_star_positions(self) -> None:
        assert compile_anchored_glob("**").match("a") is not None
        assert compile_anchored_glob("**").match("a/b/c") is not None
        assert compile_anchored_glob("**").match("") is None

        leading = compile_anchored_glob("**/*.ts")
        assert leading.match("a.ts") is not None
        assert leading.match("src/sub/a.ts") is not None
        assert leading.match("src/a.js") is None

        trailing = compile_anchored_glob("src/**")
        assert trailing.match("src") is None
        assert trailing.match("src/") is None
        assert trailing.match("src/a.ts") is not None
        assert trailing.match("src/sub/a.ts") is not None

        middle = compile_anchored_glob("src/**/a.ts")
        assert middle.match("src/a.ts") is not None
        assert middle.match("src/x/y/a.ts") is not None
        assert middle.match("other/a.ts") is None

    def test_collapses_consecutive_double_stars(self) -> None:
        pattern = compile_anchored_glob("src/**/**/a.ts")
        assert pattern.match("src/a.ts") is not None
        assert pattern.match("src/x/a.ts") is not None
        assert pattern.match("src/x/y/a.ts") is not None

    def test_single_segment_wildcards_and_escaping(self) -> None:
        pattern = compile_anchored_glob("src/file(1)+?.ts")
        assert pattern.match("src/file(1)+a.ts") is not None
        assert pattern.match("src/file(1)+/.ts") is None
        assert pattern.match("src/file(1)+aXts") is None
        assert compile_anchored_glob("src/*.ts").match("src/sub/a.ts") is None

    def test_caches_compiled_patterns(self) -> None:
        assert compile_anchored_glob("src/**/*.ts") is compile_anchored_glob("src/**/*.ts")

    def test_empty_pattern_matches_only_empty_string(self) -> None:
        empty = compile_anchored_glob("")
        assert empty.match("") is not None
        assert empty.match("a") is None


class TestTsJsExtensions:
    def test_extension_constants_stay_consistent(self) -> None:
        assert TS_JS_CHECKED_EXTS == (".ts", ".tsx", ".js", ".jsx")
        assert TS_JS_EXTENSIONS == frozenset(TS_JS_CHECKED_EXTS)
        assert TS_JS_UNCHECKED_CODE_EXTS == (".d.ts", *TS_JS_UNSUPPORTED_EXTS)

    @pytest.mark.parametrize(
        ("rel_path", "expected"),
        [
            ("src/app.ts", True),
            ("src/App.TSX", True),
            ("src/index.js", True),
            ("src/view.jsx", True),
            ("src/vite-env.d.ts", False),
            ("src/types.D.TS", False),
            ("src/config.mts", False),
            ("src/mod.py", False),
        ],
    )
    def test_is_ts_js_checked_path(self, rel_path: str, expected: bool) -> None:
        assert is_ts_js_checked_path(rel_path) is expected

    @pytest.mark.parametrize(
        ("path", "expected"),
        [
            ("src/types.d.ts", ".d.ts"),
            ("src/types.D.TS", ".d.ts"),
            ("src/app.TS", ".ts"),
            ("src/cfg.mts", ".mts"),
            ("Makefile", ""),
        ],
    )
    def test_ts_js_suffix(self, path: str, expected: str) -> None:
        assert ts_js_suffix(path) == expected
