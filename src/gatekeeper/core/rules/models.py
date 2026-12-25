"""Pydantic v2 data models for architectural rule evaluation findings."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _RulesModel(BaseModel):
    """Base model enforcing immutability and strict schema validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Finding(_RulesModel):
    """A single rule violation, cycle, or built-in diagnostic finding."""

    rule_id: str
    severity: Literal["blocking", "warning"]
    message: str
    path: str
    line: int | None = Field(default=None, ge=1)
    related: tuple[str, ...] = ()


class EvaluationResult(_RulesModel):
    """Deterministically sorted rule evaluation output and pass/fail status."""

    findings: tuple[Finding, ...]
    passed: bool
