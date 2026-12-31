"""Pydantic v2 data models for resolved Python module import graphs."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _GraphModel(BaseModel):
    """Base model enforcing immutability and strict schema validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class ImportEdge(_GraphModel):
    """A resolved static import edge between two repository files."""

    source: str
    target: str
    line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    type_checking_only: bool
    function_local: bool


UnresolvedReason = Literal[
    "alias_config_error",
    "ambiguous_module",
    "excluded_import",
    "missing_module",
    "outside_source_roots",
    "possible_missing_alias",
    "possible_missing_source_root",
    "relative_above_root",
    "tsconfig_error",
    "unchecked_extension",
    "undeclared_dependency",
    "unresolved_subpath_import",
    "workspace_package_unresolved",
]


class UnresolvedImport(_GraphModel):
    """An import statement that could not be unambiguously resolved to a single file."""

    source: str
    line: int = Field(ge=1)
    requested: str
    reason: UnresolvedReason
    suggested_source_root: str | None = None
    target_path: str | None = None
    detail: str | None = None


class ResolutionResult(_GraphModel):
    """Deterministic resolution output of edges, unresolved imports, and asset counts."""

    edges: tuple[ImportEdge, ...]
    unresolved: tuple[UnresolvedImport, ...]
    asset_imports: int = Field(default=0, ge=0)


class FileBlastRadius(_GraphModel):
    """Advisory count of files importing a changed `.py` file."""

    path: str
    change: Literal["added", "modified", "deleted"]
    direct_dependents: int = Field(ge=0)
    transitive_dependents: int = Field(ge=0)
