"""Pydantic v2 data models for parsed Python source files."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _ParserModel(BaseModel):
    """Base model enforcing immutability and strict schema validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class ImportedName(_ParserModel):
    """A single imported symbol or module name with an optional local alias."""

    name: str
    alias: str | None = None


class ImportStatement(_ParserModel):
    """Structured representation of a source import, re-export, or require statement."""

    kind: Literal["import", "from", "export", "require", "dynamic_import"]
    module: str
    level: int = Field(default=0, ge=0)
    names: tuple[ImportedName, ...]
    is_wildcard: bool
    is_side_effect: bool = False
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    type_checking_only: bool
    function_local: bool

    @model_validator(mode="after")
    def _validate_import_invariants(self) -> ImportStatement:
        """Enforce consistency between kind, level, is_wildcard, is_side_effect, and names."""
        if self.kind != "from":
            if self.level > 0:
                raise ValueError("level > 0 is only valid when kind == 'from'")
        if self.kind not in ("from", "export") and self.is_wildcard:
            raise ValueError("is_wildcard is only valid when kind in ('from', 'export')")

        if self.is_side_effect:
            if self.kind != "import":
                raise ValueError("is_side_effect is only valid when kind == 'import'")
            if self.is_wildcard:
                raise ValueError("is_wildcard must be False when is_side_effect is True")
            if self.names:
                raise ValueError("names must be empty when is_side_effect is True")
            return self

        if self.kind in ("require", "dynamic_import"):
            if self.is_wildcard:
                raise ValueError(f"is_wildcard must be False when kind == {self.kind!r}")
            return self

        if self.is_wildcard and self.names:
            raise ValueError("names must be empty when is_wildcard is True")
        if not self.is_wildcard and not self.names:
            raise ValueError("names must be non-empty when is_wildcard is False")

        return self


class DynamicImport(_ParserModel):
    """A runtime dynamic import call detected in source code."""

    callee: str
    target: str | None = None
    line: int = Field(ge=1)
    type_checking_only: bool
    function_local: bool


class Definition(_ParserModel):
    """A class or function/method definition in source code."""

    kind: Literal["class", "function"]
    name: str
    qualname: str
    start_line: int = Field(ge=1)
    def_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    is_async: bool
    decorators: tuple[str, ...]
    bases: tuple[str, ...]


class FunctionFingerprint(_ParserModel):
    """Normalized structural AST fingerprint for a function or method definition."""

    qualname: str
    name: str
    def_line: int = Field(ge=1)
    is_async: bool
    fingerprint: str
    statement_count: int = Field(ge=0)
    body_node_count: int = Field(ge=0)


class SuppressionDirective(_ParserModel):
    """A `gatekeeper-ignore` inline suppression comment extracted from source code."""

    line: int = Field(ge=1)
    rule_id: str | None = None
    reason: str | None = None
    raw: str
    error: str | None = None

    @property
    def is_valid(self) -> bool:
        """Return True when the directive parsed cleanly with rule_id and reason."""
        return self.error is None

    @model_validator(mode="after")
    def _validate_directive_invariants(self) -> SuppressionDirective:
        if self.error is not None:
            if not self.error.strip():
                raise ValueError("error must be non-empty when provided")
            if self.rule_id is not None or self.reason is not None:
                raise ValueError("rule_id and reason must be None when error is set")
            return self
        if not self.rule_id or not self.rule_id.strip():
            raise ValueError("rule_id must be non-empty when error is None")
        if not self.reason or not self.reason.strip():
            raise ValueError("reason must be non-empty when error is None")
        return self


class ParsedFile(_ParserModel):
    """Complete deterministic parse output for a single source file."""

    path: str
    module: str | None
    is_package: bool
    content_hash: str
    imports: tuple[ImportStatement, ...]
    dynamic_imports: tuple[DynamicImport, ...]
    definitions: tuple[Definition, ...]
    has_syntax_errors: bool
    error_lines: tuple[int, ...]
    function_fingerprints: tuple[FunctionFingerprint, ...] = ()
    suppressions: tuple[SuppressionDirective, ...] = ()
    language: str = "python"
