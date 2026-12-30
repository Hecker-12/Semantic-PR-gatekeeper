"""YAML loader and Pydantic v2 validation for architecture.yaml."""

from __future__ import annotations

import re
from collections.abc import Iterable
from functools import lru_cache
from pathlib import PurePosixPath, PureWindowsPath
from typing import Annotated, Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from gatekeeper.parsers import get_parser


class ConfigError(Exception):
    """Raised when architecture configuration is invalid or paths fail validation."""


class _UniqueKeySafeLoader(yaml.SafeLoader):
    """YAML SafeLoader subclass that rejects duplicate mapping keys."""


def _construct_unique_mapping(
    loader: yaml.SafeLoader,
    node: yaml.nodes.MappingNode,
    deep: bool = False,
) -> dict[Any, Any]:
    mapping: dict[Any, Any] = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        try:
            exists = key in mapping
        except TypeError as exc:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found unhashable key {key!r}",
                key_node.start_mark,
            ) from exc
        if exists:
            raise yaml.constructor.ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                f"found duplicate key {key!r}",
                key_node.start_mark,
            )
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


class _ConfigModel(BaseModel):
    """Base model enforcing immutability and strict field validation."""

    model_config = ConfigDict(frozen=True, extra="forbid")


def _validate_safe_rel_path(value: str, *, allow_dot: bool, is_glob: bool) -> str:
    """Validate that a configured directory or glob is clean and repo-relative."""
    if not value or not value.strip():
        raise ValueError("Path or glob must be non-empty")
    if "\\" in value:
        raise ValueError(f"Backslashes are not allowed in {value!r}")
    if value.startswith("/") or PurePosixPath(value).is_absolute() or PureWindowsPath(value).is_absolute():
        raise ValueError(f"Absolute path is not allowed: {value!r}")

    raw_segments = value.split("/")
    if any(seg == "" for seg in raw_segments):
        if is_glob:
            raise ValueError(f"Invalid empty segment or trailing/leading slash in glob {value!r}")
        if not value.endswith("/") or value.startswith("/"):
            raise ValueError(f"Invalid empty path segment in {value!r}")
        stripped = value.rstrip("/")
        if not stripped:
            raise ValueError(f"Absolute path is not allowed: {value!r}")
        raw_segments = stripped.split("/")
        if any(seg == "" for seg in raw_segments):
            raise ValueError(f"Invalid empty path segment in {value!r}")

    if ".." in raw_segments or ".." in PurePosixPath(value).parts:
        raise ValueError(f"Parent traversal '..' is not allowed: {value!r}")

    if is_glob:
        if "." in raw_segments:
            raise ValueError(f"'.' path segment is not allowed in glob {value!r}")
        if "[" in value or "]" in value:
            raise ValueError(f"Character classes '[' and ']' are not supported in glob {value!r}")
        for seg in raw_segments:
            if "**" in seg and seg != "**":
                raise ValueError(
                    f"'**' is allowed only as a standalone path segment in glob {value!r}"
                )
        return value

    normalized = PurePosixPath(value).as_posix()
    if normalized == "." and not allow_dot:
        raise ValueError("'.' is not allowed here")
    return normalized


def _compile_glob_segment(segment: str) -> str:
    """Translate a single non-'**' glob segment into regex matching within one segment."""
    parts: list[str] = []
    for ch in segment:
        if ch == "*":
            parts.append(r"[^/]*")
        elif ch == "?":
            parts.append(r"[^/]")
        else:
            parts.append(re.escape(ch))
    return "".join(parts)


def _compile_glob(pattern: str) -> re.Pattern[str]:
    """Compile a validated repo-relative anchored glob into a regex."""
    raw_segments = pattern.split("/")
    collapsed: list[str] = []
    for seg in raw_segments:
        if seg == "**" and collapsed and collapsed[-1] == "**":
            continue
        collapsed.append(seg)

    if collapsed == ["**"]:
        return re.compile(r"\A[^/]+(?:/[^/]+)*\Z")

    regex_parts: list[str] = [r"\A"]
    last_idx = len(collapsed) - 1
    for idx, seg in enumerate(collapsed):
        if seg == "**":
            if idx == 0:
                regex_parts.append(r"(?:[^/]+/)*")
            elif idx == last_idx:
                regex_parts.append(r"/[^/]+(?:/[^/]+)*")
            else:
                regex_parts.append(r"/(?:[^/]+/)*")
        else:
            if idx > 0 and collapsed[idx - 1] != "**":
                regex_parts.append(r"/")
            regex_parts.append(_compile_glob_segment(seg))

    regex_parts.append(r"\Z")
    return re.compile("".join(regex_parts))


class LayerConfig(_ConfigModel):
    """Named architecture layer matched by one or more anchored POSIX globs."""

    paths: tuple[str, ...] = Field(min_length=1)

    @field_validator("paths")
    @classmethod
    def _validate_glob_paths(cls, paths: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(_validate_safe_rel_path(p, allow_dot=False, is_glob=True) for p in paths)


@lru_cache(maxsize=256)
def _compile_layer_patterns(paths: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    """Compile and cache regex patterns for a layer's glob tuple."""
    return tuple(_compile_glob(p) for p in paths)


class ForbiddenImportRule(_ConfigModel):
    """Rule forbidding imports from `from_layer` into any layer in `forbid_import`."""

    id: str = Field(min_length=1)
    check: Literal["forbidden_import"]
    description: str
    from_layer: str = Field(min_length=1)
    forbid_import: tuple[str, ...] = Field(min_length=1)
    severity: Literal["blocking", "warning"]


class CircularDependencyRule(_ConfigModel):
    """Rule checking for circular imports across modules."""

    id: str = Field(min_length=1)
    check: Literal["circular_dependency"]
    description: str
    severity: Literal["blocking", "warning"]


class DuplicateHelperRule(_ConfigModel):
    """Advisory rule flagging structurally identical helper functions.

    `similarity_threshold` is retained and validated for the later embedding
    stage; it is unused by the deterministic AST check in Phase 2A.
    """

    id: str = Field(min_length=1)
    check: Literal["duplicate_helper"]
    description: str
    similarity_threshold: float = Field(ge=0.0, le=1.0)
    severity: Literal["warning"]


Rule = Annotated[
    ForbiddenImportRule | CircularDependencyRule | DuplicateHelperRule,
    Field(discriminator="check"),
]


class ArchitectureConfig(_ConfigModel):
    """Validated repository architecture configuration."""

    version: Literal["1.0"]
    language: Literal["python", "typescript", "javascript"]
    source_roots: tuple[str, ...] = Field(min_length=1)
    exclude: tuple[str, ...] = ()
    layers: dict[str, LayerConfig]
    rules: tuple[Rule, ...]

    @field_validator("source_roots")
    @classmethod
    def _validate_source_roots_syntax(cls, roots: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(_validate_safe_rel_path(r, allow_dot=True, is_glob=False) for r in roots)

    @field_validator("exclude")
    @classmethod
    def _validate_exclude_syntax(cls, patterns: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(
            _validate_safe_rel_path(p, allow_dot=False, is_glob=True) for p in patterns
        )

    @model_validator(mode="after")
    def _validate_rule_references(self) -> ArchitectureConfig:
        seen_ids: set[str] = set()
        for rule in self.rules:
            if rule.id in seen_ids:
                raise ValueError(f"Duplicate rule id: {rule.id!r}")
            seen_ids.add(rule.id)

            if isinstance(rule, ForbiddenImportRule):
                if rule.from_layer not in self.layers:
                    raise ValueError(
                        f"Rule {rule.id!r} references undefined layer {rule.from_layer!r}"
                    )
                for forbidden in rule.forbid_import:
                    if forbidden not in self.layers:
                        raise ValueError(
                            f"Rule {rule.id!r} references undefined layer {forbidden!r}"
                        )
        return self


def parse_config(text: str) -> ArchitectureConfig:
    """Parse and validate `architecture.yaml` text without accessing the filesystem."""
    if not isinstance(text, str):
        raise ConfigError("Configuration input must be a string.")

    try:
        raw = yaml.load(text, Loader=_UniqueKeySafeLoader)
    except (yaml.YAMLError, ValueError, RecursionError) as exc:
        raise ConfigError(f"Invalid YAML configuration: {exc}") from exc

    if not isinstance(raw, dict):
        raise ConfigError("Configuration root must be a YAML mapping.")

    try:
        config = ArchitectureConfig.model_validate(raw)
        for layer in config.layers.values():
            _compile_layer_patterns(layer.paths)
        if config.exclude:
            _compile_layer_patterns(config.exclude)
        return config
    except ValidationError as exc:
        raise ConfigError(f"Invalid architecture configuration: {exc}") from exc
    except ValueError as exc:
        raise ConfigError(f"Invalid architecture configuration: {exc}") from exc


def layer_of(path: str, config: ArchitectureConfig) -> str | None:
    """Return the unique layer matching a repo-relative '/' path, or None if unmatched."""
    matches = [
        layer_name
        for layer_name, layer_cfg in config.layers.items()
        if any(
            pattern.match(path) is not None
            for pattern in _compile_layer_patterns(layer_cfg.paths)
        )
    ]
    if len(matches) > 1:
        raise ConfigError(
            f"Path {path!r} matches multiple layers: {', '.join(matches)}"
        )
    return matches[0] if matches else None


def is_excluded(path: str, config: ArchitectureConfig) -> bool:
    """Return True if a repo-relative '/' path matches any configured exclude glob."""
    if not config.exclude:
        return False
    return any(
        pattern.match(path) is not None
        for pattern in _compile_layer_patterns(config.exclude)
    )


def validate_exclude_layer_overlap(path: str, config: ArchitectureConfig) -> None:
    """Raise ConfigError if a repo-relative '/' path matches both exclude and a layer."""
    if not is_excluded(path, config):
        return
    matched_layer = layer_of(path, config)
    if matched_layer is not None:
        raise ConfigError(
            f"Path {path!r} matches both an exclude pattern and layer {matched_layer!r}."
        )


def _language_extensions(language: str) -> tuple[str, ...]:
    """Return sorted supported file suffixes for `language` from the parser registry."""
    return tuple(sorted(get_parser(language).extensions))


def _matches_language_extension(path: str, exts: tuple[str, ...], language: str) -> bool:
    if language == "python":
        return path.endswith(".py")
    lower = path.lower()
    if lower.endswith(".d.ts"):
        return False
    return lower.endswith(exts)


def validate_source_roots(config: ArchitectureConfig, paths: Iterable[str]) -> None:
    """Verify every configured source root contains at least one checked source file."""
    exts = _language_extensions(config.language)
    matched_parts_list = [
        PurePosixPath(p).parts
        for p in paths
        if "\\" not in p
        and _matches_language_extension(p, exts, config.language)
        and PurePosixPath(p).parts
    ]

    for root in config.source_roots:
        root_parts = () if root == "." else PurePosixPath(root).parts
        root_len = len(root_parts)
        has_source = any(
            len(p_parts) > root_len and p_parts[:root_len] == root_parts
            for p_parts in matched_parts_list
        )
        if not has_source:
            if config.language == "python":
                raise ConfigError(f"Source root {root!r} contains no Python (.py) files.")
            ext_label = ", ".join(exts)
            raise ConfigError(
                f"Source root {root!r} contains no {config.language} ({ext_label}) files."
            )


def validate_layers(config: ArchitectureConfig, paths: Iterable[str]) -> None:
    """Verify every layer referenced by a forbidden_import rule matches >=1 source file."""
    referenced_layers: set[str] = set()
    for rule in config.rules:
        if isinstance(rule, ForbiddenImportRule):
            referenced_layers.add(rule.from_layer)
            referenced_layers.update(rule.forbid_import)

    if not referenced_layers:
        return

    exts = _language_extensions(config.language)
    matched_layers: set[str] = set()
    for path in paths:
        if not _matches_language_extension(path, exts, config.language):
            continue
        matched = layer_of(path, config)
        if matched is not None:
            matched_layers.add(matched)

    for layer_name in sorted(referenced_layers):
        if layer_name not in matched_layers:
            if config.language == "python":
                raise ConfigError(
                    f"Layer {layer_name!r} referenced by a forbidden_import rule matched no '.py' files."
                )
            ext_label = ", ".join(exts)
            raise ConfigError(
                f"Layer {layer_name!r} referenced by a forbidden_import rule matched no {ext_label} files."
            )
