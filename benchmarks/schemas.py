"""Pydantic v2 schemas for the Phase 3A benchmark suite."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ViolationCategory = Literal[
    "layer_bypass",
    "new_cycle",
    "duplicate_helper",
    "test_cheating_or_intent_mismatch",
]
Category = Literal[
    "layer_bypass",
    "new_cycle",
    "duplicate_helper",
    "test_cheating_or_intent_mismatch",
    "clean",
]
Split = Literal["pilot", "eval", "behavior"]
Difficulty = Literal["standard", "hard"]
SystemName = Literal["det", "det_llm", "raw_llm"]
RunStatus = Literal["ok", "error"]

VIOLATION_CATEGORIES: tuple[ViolationCategory, ...] = (
    "layer_bypass",
    "new_cycle",
    "duplicate_helper",
    "test_cheating_or_intent_mismatch",
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class RepoEntry(_StrictModel):
    id: str = Field(min_length=1)
    url: str = Field(min_length=1)
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    config_path: str = Field(min_length=1)
    archetype: Literal["layered_app", "library"]
    description: str


class RepoManifest(_StrictModel):
    version: Literal["1.0"]
    repos: tuple[RepoEntry, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _unique_ids(self) -> RepoManifest:
        seen: set[str] = set()
        for entry in self.repos:
            if entry.id in seen:
                raise ValueError(f"Duplicate repo id: {entry.id!r}")
            seen.add(entry.id)
        return self


class CaseMeta(_StrictModel):
    case_id: str = Field(min_length=1)
    repo: str = Field(min_length=1)
    base_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    category: Category
    split: Split
    difficulty: Difficulty
    hard_reason: str | None = None
    debatable: bool = False
    debatable_reason: str | None = None
    pr_title: str = Field(min_length=1)
    pr_body: str = Field(min_length=1)
    expected_files: tuple[str, ...] = ()
    independent_evidence: str | None = None
    notes: str = ""
    patch_file: str = "change.patch"

    @model_validator(mode="after")
    def _validate_ground_truth(self) -> CaseMeta:
        if self.category == "clean":
            if self.expected_files:
                raise ValueError(f"Clean case {self.case_id!r} must have empty expected_files.")
        else:
            if not self.expected_files:
                raise ValueError(
                    f"Violating case {self.case_id!r} must specify non-empty expected_files."
                )
            if not self.independent_evidence or not self.independent_evidence.strip():
                raise ValueError(
                    f"Violating case {self.case_id!r} must provide independent_evidence."
                )
        if self.difficulty == "hard" and (not self.hard_reason or not self.hard_reason.strip()):
            raise ValueError(f"Hard case {self.case_id!r} must explain hard_reason.")
        if self.debatable and (not self.debatable_reason or not self.debatable_reason.strip()):
            raise ValueError(f"Debatable case {self.case_id!r} must explain debatable_reason.")
        for path in self.expected_files:
            if "\\" in path or path.startswith("/"):
                raise ValueError(f"Expected file path must be repo-relative POSIX: {path!r}")
        return self


class TokenUsage(_StrictModel):
    prompt_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    thoughts_tokens: int | None = Field(default=None, ge=0)
    total_tokens: int | None = Field(default=None, ge=0)


class CategoryPrediction(_StrictModel):
    detected: bool = False
    files: tuple[str, ...] = ()
    evidence: tuple[str, ...] = ()


class RawCategoryFinding(_StrictModel):
    detected: bool
    files: tuple[str, ...] = Field(
        default=(),
        description="Repo-relative POSIX file paths directly involved in this finding.",
    )
    evidence: tuple[str, ...] = Field(
        default=(),
        description="Short concrete evidence from the diff or architecture rules.",
    )


class RawBaselineOutput(_StrictModel):
    layer_bypass: RawCategoryFinding
    new_cycle: RawCategoryFinding
    duplicate_helper: RawCategoryFinding
    test_cheating_or_intent_mismatch: RawCategoryFinding
    summary: str = Field(description="1-2 sentence review summary.")


class CacheEntry(_StrictModel):
    cache_key: str = Field(pattern=r"^[0-9a-f]{64}$")
    system: SystemName
    run_index: int = Field(ge=0)
    case_id: str
    dataset_hash: str
    model_requested: str
    model_version: str | None = None
    timestamp_utc: str
    status: RunStatus
    error_type: str | None = None
    error_message: str | None = None
    http_status: int | None = None
    raw_response_text: str | None = None
    usage: TokenUsage = Field(default_factory=TokenUsage)
    latency_ms: float = Field(ge=0.0)
    attempts: int = Field(ge=1)
    truncated: bool = False
    diff_chars: int = Field(default=0, ge=0)
    diff_limit_chars: int = Field(default=0, ge=0)


class CaseSystemResult(_StrictModel):
    case_id: str
    repo: str
    split: Split
    difficulty: Difficulty
    debatable: bool
    ground_truth_category: Category
    expected_files: tuple[str, ...]
    system: SystemName
    run_index: int = Field(ge=0)
    status: RunStatus
    error_message: str | None = None
    predictions: dict[ViolationCategory, CategoryPrediction]
    raw_rule_ids: tuple[str, ...] = ()
    llm_signals: dict[str, Any] = Field(default_factory=dict)
    deterministic_latency_ms: float = Field(default=0.0, ge=0.0)
    llm_latency_ms: float | None = Field(default=None, ge=0.0)
    total_latency_ms: float = Field(ge=0.0)
    usage: TokenUsage = Field(default_factory=TokenUsage)
    truncated: bool = False
    diff_chars: int = Field(default=0, ge=0)
    diff_limit_chars: int = Field(default=0, ge=0)
    cache_hit: bool = False
    model_requested: str | None = None
    model_version: str | None = None


class BenchmarkRun(_StrictModel):
    version: Literal["1.0"] = "1.0"
    dataset_hash: str
    model: str
    runs: int = Field(ge=1)
    systems: tuple[SystemName, ...]
    split: Literal["pilot", "eval", "behavior", "all"]
    raw_diff_limit_chars: int = Field(ge=1)
    created_at_utc: str
    results: tuple[CaseSystemResult, ...]
