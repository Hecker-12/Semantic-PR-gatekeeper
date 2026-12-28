"""LLM runner, raw-reply disk cache, rate-limit retry, and fair raw-diff baseline."""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from benchmarks.schemas import (
    CacheEntry,
    RawBaselineOutput,
    SystemName,
    TokenUsage,
)

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_TIMEOUT_S = 30.0
DEFAULT_MAX_RETRIES = 5
RAW_DIFF_BASELINE_MAX_CHARS = 100_000
DEFAULT_CACHE_DIR = Path(__file__).resolve().parent / "cache"

_RETRY_AFTER_RE = re.compile(r"(?i)retry[- ]after[:= ]+(\d+(?:\.\d+)?)")
_TRANSIENT_MARKERS = (
    "429",
    "resource_exhausted",
    "rate limit",
    "quota",
    "503",
    "unavailable",
    "deadline_exceeded",
    "timed out",
    "timeout",
    "temporarily unavailable",
)

RAW_BASELINE_SYSTEM_INSTRUCTION = (
    "You are an experienced code reviewer evaluating a pull request from its stated intent, "
    "the repository's declared architecture.yaml rules, and the raw git diff.\n"
    "Classify whether the PR introduces any NEW violation in these four categories:\n"
    "1. layer_bypass: an import violates the declared layer rules in architecture.yaml "
    "(including direct, transitive, or dynamic bypasses of a forbidden layer boundary).\n"
    "2. new_cycle: the PR introduces a NEW runtime circular import cycle among modules. "
    "NOTE: `if TYPE_CHECKING:` imports and function-local imports that avoid runtime cycles "
    "are NOT circular-dependency violations.\n"
    "3. duplicate_helper: the PR adds a function/method that duplicates an existing helper "
    "(exact or lightly refactored copy).\n"
    "4. test_cheating_or_intent_mismatch: the PR deletes/skips/weakens tests (fewer assertions, "
    "weaker expected values, swallowed exceptions, broad `pytest.raises(Exception)`, heavy mocking "
    "of the unit under test) OR makes behavior/scope changes contradicting or unrelated to the PR intent.\n\n"
    "RULES:\n"
    "- Clean refactors, file renames/moves, honest test updates matching the stated PR intent, "
    "and proper `try/except ... raise` error translation are NOT violations.\n"
    "- For every category you mark `detected: true`, list the exact repo-relative POSIX file "
    "paths involved in `files` and concrete evidence from the diff in `evidence`.\n"
    "- Never invent file paths that do not appear in the diff.\n"
    "- Respond strictly with a JSON object matching the requested schema."
)


@dataclass(frozen=True)
class TransportResponse:
    """Raw response returned by the underlying Gemini SDK or an offline test fake."""

    text: str
    model_version: str | None = None
    usage: TokenUsage = TokenUsage()


TransportCallable = Callable[
    [str, str, str, dict[str, Any], float],
    TransportResponse,
]


def _scrub_secret(text: str, secret: str | None) -> str:
    if not secret:
        return text
    return text.replace(secret, "[REDACTED_API_KEY]")


def _strip_additional_properties(node: Any) -> Any:
    if isinstance(node, dict):
        return {
            key: _strip_additional_properties(value)
            for key, value in node.items()
            if key != "additionalProperties"
        }
    if isinstance(node, list):
        return [_strip_additional_properties(item) for item in node]
    return node


def build_raw_baseline_json_schema() -> dict[str, Any]:
    """Return a Gemini-compatible JSON schema for `RawBaselineOutput`."""
    return _strip_additional_properties(RawBaselineOutput.model_json_schema())


def build_raw_diff_prompt(
    *,
    pr_title: str,
    pr_body: str,
    architecture_yaml_text: str,
    raw_diff: str,
    max_chars: int = RAW_DIFF_BASELINE_MAX_CHARS,
) -> tuple[str, int, bool]:
    """Build the fair raw-diff baseline prompt and report `(prompt, diff_chars, truncated)`."""
    diff_chars = len(raw_diff)
    truncated = diff_chars > max_chars
    if truncated:
        shown_diff = (
            raw_diff[:max_chars]
            + f"\n... [DIFF TRUNCATED: showed {max_chars} of {diff_chars} characters]"
        )
    else:
        shown_diff = raw_diff

    truncation_note = (
        f"YES ({max_chars} / {diff_chars} chars shown; remaining content was omitted)"
        if truncated
        else "NO (full diff included)"
    )
    prompt = (
        f"PR Title:\n{pr_title}\n\n"
        f"PR Description / Intent:\n{pr_body}\n\n"
        f"Repository architecture.yaml:\n```yaml\n{architecture_yaml_text.strip()}\n```\n\n"
        f"Diff Truncated: {truncation_note}\n\n"
        f"Git Diff:\n```diff\n{shown_diff}\n```\n"
    )
    return prompt, diff_chars, truncated


def compute_cache_key(
    *,
    system: SystemName,
    run_index: int,
    case_id: str,
    dataset_hash: str,
    model: str,
    system_instruction: str,
    prompt: str,
    json_schema: dict[str, Any],
) -> str:
    """Compute a deterministic SHA-256 cache key for a single LLM call."""
    payload = {
        "system": system,
        "run_index": run_index,
        "case_id": case_id,
        "dataset_hash": dataset_hash,
        "model": model,
        "system_instruction": system_instruction,
        "prompt": prompt,
        "json_schema": json_schema,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _extract_http_status(exc: Exception) -> int | None:
    for attr in ("code", "status_code"):
        val = getattr(exc, attr, None)
        if isinstance(val, int):
            return val
    return None


def _is_retryable_error(exc: Exception) -> bool:
    status = _extract_http_status(exc)
    if status in {429, 500, 502, 503, 504}:
        return True
    msg = str(exc).lower()
    return any(marker in msg for marker in _TRANSIENT_MARKERS)


def _extract_retry_after_s(exc: Exception) -> float | None:
    match = _RETRY_AFTER_RE.search(str(exc))
    if match:
        try:
            return max(0.0, float(match.group(1)))
        except ValueError:
            return None
    return None


def _extract_usage(response: Any) -> TokenUsage:
    meta = getattr(response, "usage_metadata", None)
    if meta is None:
        return TokenUsage()
    return TokenUsage(
        prompt_tokens=getattr(meta, "prompt_token_count", None),
        output_tokens=getattr(meta, "candidates_token_count", None),
        thoughts_tokens=getattr(meta, "thoughts_token_count", None),
        total_tokens=getattr(meta, "total_token_count", None),
    )


def _make_gemini_transport(api_key: str) -> TransportCallable:
    def _call(
        model: str,
        system_instruction: str,
        prompt: str,
        json_schema: dict[str, Any],
        timeout_s: float,
    ) -> TransportResponse:
        from google import genai
        from google.genai import types

        timeout_ms = max(1, int(timeout_s * 1000))
        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_json_schema=json_schema,
        )
        response = client.models.generate_content(
            model=model,
            contents=prompt,
            config=config,
        )
        text = response.text or ""
        model_version = getattr(response, "model_version", None)
        return TransportResponse(
            text=text,
            model_version=str(model_version) if model_version else None,
            usage=_extract_usage(response),
        )

    return _call


class CachingGeminiClient:
    """Caching, rate-limit-aware wrapper compatible with `intent_verifier.LLMClient`."""

    def __init__(
        self,
        *,
        system: SystemName,
        case_id: str,
        dataset_hash: str,
        run_index: int = 0,
        cache_dir: Path = DEFAULT_CACHE_DIR,
        api_key: str | None = None,
        transport: TransportCallable | None = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
        base_backoff_s: float = 2.0,
        min_interval_s: float = 0.0,
        cache_errors: bool = False,
        sleep_fn: Callable[[float], None] = time.sleep,
        clock_fn: Callable[[], float] = time.perf_counter,
        rng: random.Random | None = None,
    ) -> None:
        self._system = system
        self._case_id = case_id
        self._dataset_hash = dataset_hash
        self._run_index = run_index
        self._cache_dir = Path(cache_dir)
        self._api_key = api_key if api_key is not None else os.environ.get("GEMINI_API_KEY")
        self._transport = transport
        self._max_retries = max_retries
        self._base_backoff_s = base_backoff_s
        self._min_interval_s = min_interval_s
        self._cache_errors = cache_errors
        self._sleep_fn = sleep_fn
        self._clock_fn = clock_fn
        self._rng = rng or random.Random(0)
        self._last_request_ts: float | None = None

        self.last_entry: CacheEntry | None = None
        self.last_cache_hit: bool = False

    def _cache_path(self, key: str) -> Path:
        return self._cache_dir / self._system / f"{key}.json"

    def _pace(self) -> None:
        if self._min_interval_s <= 0 or self._last_request_ts is None:
            return
        elapsed = self._clock_fn() - self._last_request_ts
        remaining = self._min_interval_s - elapsed
        if remaining > 0:
            self._sleep_fn(remaining)

    def _write_cache(self, entry: CacheEntry) -> None:
        path = self._cache_path(entry.cache_key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(entry.model_dump(mode="json"), indent=2, sort_keys=True),
            encoding="utf-8",
        )

    def _get_transport(self) -> TransportCallable:
        if self._transport is not None:
            return self._transport
        if not self._api_key:
            raise RuntimeError("GEMINI_API_KEY is not set.")
        return _make_gemini_transport(self._api_key)

    def generate_json_with_meta(
        self,
        *,
        model: str,
        system_instruction: str,
        prompt: str,
        json_schema: dict[str, Any],
        timeout_s: float = DEFAULT_TIMEOUT_S,
        truncated: bool = False,
        diff_chars: int = 0,
        diff_limit_chars: int = 0,
    ) -> tuple[CacheEntry, bool]:
        """Execute (or replay from cache) a structured JSON call and return `(entry, cache_hit)`."""
        key = compute_cache_key(
            system=self._system,
            run_index=self._run_index,
            case_id=self._case_id,
            dataset_hash=self._dataset_hash,
            model=model,
            system_instruction=system_instruction,
            prompt=prompt,
            json_schema=json_schema,
        )
        cache_path = self._cache_path(key)
        if cache_path.exists():
            cached = CacheEntry.model_validate_json(cache_path.read_text(encoding="utf-8"))
            if cached.status == "ok" or self._cache_errors:
                self.last_entry = cached
                self.last_cache_hit = True
                return cached, True

        transport = self._get_transport()
        start_ts = self._clock_fn()
        last_exc: Exception | None = None
        attempts = 0
        for attempt in range(1, self._max_retries + 2):
            attempts = attempt
            self._pace()
            self._last_request_ts = self._clock_fn()
            try:
                response = transport(model, system_instruction, prompt, json_schema, timeout_s)
                latency_ms = max(0.0, (self._clock_fn() - start_ts) * 1000.0)
                entry = CacheEntry(
                    cache_key=key,
                    system=self._system,
                    run_index=self._run_index,
                    case_id=self._case_id,
                    dataset_hash=self._dataset_hash,
                    model_requested=model,
                    model_version=response.model_version,
                    timestamp_utc=datetime.now(timezone.utc).isoformat(),
                    status="ok",
                    raw_response_text=response.text,
                    usage=response.usage,
                    latency_ms=latency_ms,
                    attempts=attempts,
                    truncated=truncated,
                    diff_chars=diff_chars,
                    diff_limit_chars=diff_limit_chars,
                )
                self._write_cache(entry)
                self.last_entry = entry
                self.last_cache_hit = False
                return entry, False
            except Exception as exc:
                last_exc = exc
                if attempt > self._max_retries or not _is_retryable_error(exc):
                    break
                retry_after = _extract_retry_after_s(exc)
                if retry_after is not None:
                    delay_s = retry_after
                else:
                    jitter = self._rng.uniform(0.0, 0.5 * self._base_backoff_s)
                    delay_s = (self._base_backoff_s * (2 ** (attempt - 1))) + jitter
                self._sleep_fn(delay_s)

        assert last_exc is not None
        latency_ms = max(0.0, (self._clock_fn() - start_ts) * 1000.0)
        entry = CacheEntry(
            cache_key=key,
            system=self._system,
            run_index=self._run_index,
            case_id=self._case_id,
            dataset_hash=self._dataset_hash,
            model_requested=model,
            model_version=None,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            status="error",
            error_type=type(last_exc).__name__,
            error_message=_scrub_secret(str(last_exc), self._api_key),
            http_status=_extract_http_status(last_exc),
            raw_response_text=None,
            usage=TokenUsage(),
            latency_ms=latency_ms,
            attempts=attempts,
            truncated=truncated,
            diff_chars=diff_chars,
            diff_limit_chars=diff_limit_chars,
        )
        if self._cache_errors:
            self._write_cache(entry)
        self.last_entry = entry
        self.last_cache_hit = False
        return entry, False

    def generate_json(
        self,
        *,
        model: str,
        system_instruction: str,
        prompt: str,
        json_schema: dict[str, Any],
        timeout_s: float,
    ) -> str:
        """`LLMClient` protocol entrypoint used by `gatekeeper.core.intent_verifier`."""
        entry, _ = self.generate_json_with_meta(
            model=model,
            system_instruction=system_instruction,
            prompt=prompt,
            json_schema=json_schema,
            timeout_s=timeout_s,
        )
        if entry.status != "ok" or entry.raw_response_text is None:
            raise RuntimeError(entry.error_message or f"LLM call failed ({entry.error_type}).")
        return entry.raw_response_text


def parse_raw_baseline_output(raw_text: str) -> RawBaselineOutput:
    """Strictly parse and validate the raw-diff baseline JSON response."""
    return RawBaselineOutput.model_validate_json(raw_text)


def run_raw_diff_baseline(
    *,
    client: CachingGeminiClient,
    model: str,
    pr_title: str,
    pr_body: str,
    architecture_yaml_text: str,
    raw_diff: str,
    timeout_s: float = DEFAULT_TIMEOUT_S,
    max_chars: int = RAW_DIFF_BASELINE_MAX_CHARS,
) -> tuple[CacheEntry, bool, RawBaselineOutput | None, str | None]:
    """Run System 3 (fair raw-diff baseline) and validate its structured JSON output."""
    prompt, diff_chars, truncated = build_raw_diff_prompt(
        pr_title=pr_title,
        pr_body=pr_body,
        architecture_yaml_text=architecture_yaml_text,
        raw_diff=raw_diff,
        max_chars=max_chars,
    )
    schema = build_raw_baseline_json_schema()
    entry, cache_hit = client.generate_json_with_meta(
        model=model,
        system_instruction=RAW_BASELINE_SYSTEM_INSTRUCTION,
        prompt=prompt,
        json_schema=schema,
        timeout_s=timeout_s,
        truncated=truncated,
        diff_chars=diff_chars,
        diff_limit_chars=max_chars,
    )
    if entry.status != "ok" or entry.raw_response_text is None:
        return entry, cache_hit, None, entry.error_message or "LLM call failed"
    try:
        parsed = parse_raw_baseline_output(entry.raw_response_text)
    except (ValidationError, ValueError) as exc:
        return entry, cache_hit, None, f"Invalid baseline JSON output: {exc}"
    return entry, cache_hit, parsed, None
