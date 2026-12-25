"""Pydantic v2 data models for resolved Python module import graphs."""

from __future__ import annotations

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


class UnresolvedImport(_GraphModel):
    """An import statement that could not be unambiguously resolved to a single file."""

    source: str
    line: int = Field(ge=1)
    requested: str
    reason: str
    suggested_source_root: str | None = None


class ResolutionResult(_GraphModel):
    """Deterministic resolution output of edges and unresolved imports."""

    edges: tuple[ImportEdge, ...]
    unresolved: tuple[UnresolvedImport, ...]
