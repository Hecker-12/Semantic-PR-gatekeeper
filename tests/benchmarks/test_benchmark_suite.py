"""Offline unit tests for the Phase 3A benchmark suite (no network/API calls)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from benchmarks.llm_runner import (
    CachingGeminiClient,
    TransportResponse,
    build_raw_diff_prompt,
    run_raw_diff_baseline,
)
from benchmarks.repo_manager import (
    DEFAULT_CASES_DIR,
    REPO_ROOT,
    compute_dataset_hash,
    load_cases,
    load_manifest,
)
from benchmarks.report import build_report_data, render_markdown_report, score_category
from benchmarks.schemas import (
    VIOLATION_CATEGORIES,
    BenchmarkRun,
    CaseMeta,
    CaseSystemResult,
    CategoryPrediction,
    TokenUsage,
)
from gatekeeper.core.intent_verifier import build_verification_payload


def _preds(overrides: dict[str, tuple[bool, tuple[str, ...]]] | None = None) -> dict[Any, CategoryPrediction]:
    out = {c: CategoryPrediction() for c in VIOLATION_CATEGORIES}
    if overrides:
        for cat, (det, files) in overrides.items():
            out[cat] = CategoryPrediction(detected=det, files=files, evidence=("ev",) if det else ())
    return out


def _make_result(
    *,
    case_id: str,
    gt: str,
    expected_files: tuple[str, ...] = (),
    split: str = "eval",
    difficulty: str = "standard",
    debatable: bool = False,
    system: str = "raw_llm",
    run_index: int = 0,
    status: str = "ok",
    overrides: dict[str, tuple[bool, tuple[str, ...]]] | None = None,
    usage: TokenUsage | None = None,
    llm_latency_ms: float | None = 120.0,
    truncated: bool = False,
) -> CaseSystemResult:
    return CaseSystemResult(
        case_id=case_id,
        repo="click",
        split=split,  # type: ignore[arg-type]
        difficulty=difficulty,  # type: ignore[arg-type]
        debatable=debatable,
        ground_truth_category=gt,  # type: ignore[arg-type]
        expected_files=expected_files,
        system=system,  # type: ignore[arg-type]
        run_index=run_index,
        status=status,  # type: ignore[arg-type]
        predictions=_preds(overrides),
        total_latency_ms=llm_latency_ms or 0.0,
        llm_latency_ms=llm_latency_ms,
        usage=usage or TokenUsage(prompt_tokens=100, output_tokens=20, total_tokens=120),
        truncated=truncated,
    )


def test_pilot_manifest_and_cases_valid() -> None:
    manifest = load_manifest()
    repo_ids = {r.id for r in manifest.repos}
    assert repo_ids == {"full-stack-fastapi-template", "fastapi-realworld-example-app", "click"}

    cases = load_cases(split="pilot")
    assert len(cases) == 13
    counts: dict[str, int] = {}
    for case in cases:
        assert case.repo in repo_ids
        counts[case.category] = counts.get(case.category, 0) + 1
    assert counts == {
        "layer_bypass": 2,
        "new_cycle": 2,
        "duplicate_helper": 2,
        "test_cheating_or_intent_mismatch": 2,
        "clean": 5,
    }
    h1 = compute_dataset_hash(cases=cases)
    h2 = compute_dataset_hash(cases=cases)
    assert h1 == h2 and len(h1) == 64


def test_case_meta_rejects_missing_evidence_or_files() -> None:
    sha = "a" * 40
    with pytest.raises(ValidationError):
        CaseMeta(
            case_id="bad_no_files",
            repo="click",
            base_commit=sha,
            category="new_cycle",
            split="eval",
            difficulty="standard",
            pr_title="t",
            pr_body="b",
            independent_evidence="Cycle exists",
        )
    with pytest.raises(ValidationError):
        CaseMeta(
            case_id="bad_no_evidence",
            repo="click",
            base_commit=sha,
            category="new_cycle",
            split="eval",
            difficulty="standard",
            pr_title="t",
            pr_body="b",
            expected_files=("src/a.py",),
        )
    with pytest.raises(ValidationError):
        CaseMeta(
            case_id="bad_clean_files",
            repo="click",
            base_commit=sha,
            category="clean",
            split="eval",
            difficulty="standard",
            pr_title="t",
            pr_body="b",
            expected_files=("src/a.py",),
        )
    with pytest.raises(ValidationError):
        CaseMeta(
            case_id="bad_debatable",
            repo="click",
            base_commit=sha,
            category="clean",
            split="eval",
            difficulty="standard",
            debatable=True,
            pr_title="t",
            pr_body="b",
        )


def test_tp_requires_expected_file_and_failed_never_counts_as_tn() -> None:
    results = [
        # TP: right category + matching file (with leading ./ normalization)
        _make_result(
            case_id="c1",
            gt="layer_bypass",
            expected_files=("app/db/repo.py",),
            overrides={"layer_bypass": (True, ("./app/db/repo.py",))},
        ),
        # Wrong file: right category, wrong file -> FN + wrong_file, NOT TP
        _make_result(
            case_id="c2",
            gt="layer_bypass",
            expected_files=("app/db/repo.py",),
            overrides={"layer_bypass": (True, ("app/api/other.py",))},
        ),
        # Failed call on positive case -> FAILED_pos, NOT TN or FN
        _make_result(
            case_id="c3",
            gt="layer_bypass",
            expected_files=("app/db/x.py",),
            status="error",
        ),
        # Failed call on clean case -> FAILED_neg, NOT TN
        _make_result(case_id="c4", gt="clean", status="error"),
        # Clean TN
        _make_result(case_id="c5", gt="clean"),
        # Clean FP
        _make_result(
            case_id="c6",
            gt="clean",
            overrides={"layer_bypass": (True, ("app/a.py",))},
        ),
    ]
    m = score_category(results, "layer_bypass")
    assert m["tp"] == 1
    assert m["wrong_file"] == 1
    assert m["fn"] == 1
    assert m["fp"] == 1
    assert m["tn"] == 1
    assert m["failed_pos"] == 1
    assert m["failed_neg"] == 1
    assert m["precision"] == pytest.approx(0.5)
    assert m["recall_succeeded"] == pytest.approx(0.5)
    assert m["recall_e2e"] == pytest.approx(1 / 3)


def test_report_separates_splits_debatable_and_computes_variance() -> None:
    run = BenchmarkRun(
        dataset_hash="h" * 64,
        model="gemini-3.5-flash-lite",
        runs=2,
        systems=("raw_llm",),
        split="all",
        raw_diff_limit_chars=100_000,
        created_at_utc="2026-12-27T00:00:00+00:00",
        results=(
            _make_result(case_id="p1", gt="clean", split="pilot", run_index=0),
            _make_result(case_id="p1", gt="clean", split="pilot", run_index=1),
            _make_result(
                case_id="e1",
                gt="new_cycle",
                expected_files=("a.py",),
                split="eval",
                run_index=0,
                overrides={"new_cycle": (True, ("a.py",))},
            ),
            _make_result(
                case_id="e1",
                gt="new_cycle",
                expected_files=("a.py",),
                split="eval",
                run_index=1,
            ),
            _make_result(
                case_id="d1",
                gt="clean",
                split="eval",
                debatable=True,
                run_index=0,
                overrides={"duplicate_helper": (True, ("b.py",))},
            ),
            _make_result(case_id="d1", gt="clean", split="eval", debatable=True, run_index=1),
        ),
    )
    report = build_report_data(run)
    assert set(report["splits"]) == {"pilot", "eval"}
    assert set(report["splits"]["eval"]) == {"unambiguous", "debatable"}
    var = report["splits"]["eval"]["unambiguous"]["raw_llm"]["variance"]["variability"]
    assert var["flipped_cases"] == ["e1"]
    assert var["cases_unanimous"] == 0
    md = render_markdown_report(report)
    assert "## Split: `pilot`" in md
    assert "## Split: `eval`" in md
    assert "### Debatable cases" in md


def test_raw_diff_prompt_counts_truncation() -> None:
    prompt, chars, truncated = build_raw_diff_prompt(
        pr_title="Title",
        pr_body="Body",
        architecture_yaml_text="version: '1.0'",
        raw_diff="x" * 250,
        max_chars=100,
    )
    assert chars == 250
    assert truncated is True
    assert "DIFF TRUNCATED" in prompt
    assert "100 of 250" in prompt


def test_caching_client_hits_cache_and_separates_run_index(tmp_path: Path) -> None:
    calls = 0

    def fake_transport(
        model: str,
        system_instruction: str,
        prompt: str,
        json_schema: dict[str, Any],
        timeout_s: float,
    ) -> TransportResponse:
        nonlocal calls
        calls += 1
        return TransportResponse(
            text=json.dumps(
                {
                    "layer_bypass": {"detected": False, "files": [], "evidence": []},
                    "new_cycle": {"detected": False, "files": [], "evidence": []},
                    "duplicate_helper": {"detected": False, "files": [], "evidence": []},
                    "test_cheating_or_intent_mismatch": {
                        "detected": False,
                        "files": [],
                        "evidence": [],
                    },
                    "summary": f"call {calls}",
                }
            ),
            model_version="gemini-3.5-flash-lite-001",
            usage=TokenUsage(prompt_tokens=50, output_tokens=10, total_tokens=60),
        )

    c0 = CachingGeminiClient(
        system="raw_llm",
        case_id="x",
        dataset_hash="d",
        run_index=0,
        cache_dir=tmp_path,
        api_key="dummy-key",
        transport=fake_transport,
    )
    e1, hit1, parsed1, err1 = run_raw_diff_baseline(
        client=c0,
        model="gemini-3.5-flash-lite",
        pr_title="t",
        pr_body="b",
        architecture_yaml_text="version: '1.0'",
        raw_diff="diff",
    )
    assert err1 is None and parsed1 is not None and not hit1
    assert e1.model_version == "gemini-3.5-flash-lite-001"
    assert e1.usage.total_tokens == 60
    assert calls == 1

    # Same run_index hits cache (no extra transport call).
    e2, hit2, _, err2 = run_raw_diff_baseline(
        client=c0,
        model="gemini-3.5-flash-lite",
        pr_title="t",
        pr_body="b",
        architecture_yaml_text="version: '1.0'",
        raw_diff="diff",
    )
    assert err2 is None and hit2 and calls == 1
    assert e2.raw_response_text == e1.raw_response_text

    # Different run_index misses cache so repeated runs are independent.
    c1 = CachingGeminiClient(
        system="raw_llm",
        case_id="x",
        dataset_hash="d",
        run_index=1,
        cache_dir=tmp_path,
        api_key="dummy-key",
        transport=fake_transport,
    )
    _, hit3, _, err3 = run_raw_diff_baseline(
        client=c1,
        model="gemini-3.5-flash-lite",
        pr_title="t",
        pr_body="b",
        architecture_yaml_text="version: '1.0'",
        raw_diff="diff",
    )
    assert err3 is None and not hit3 and calls == 2


def test_caching_client_retries_429_and_scrubs_failures(tmp_path: Path) -> None:
    sleeps: list[float] = []
    attempts = 0
    secret = "SUPER_SECRET_KEY_123"

    def flaky_transport(*_args: Any) -> TransportResponse:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RuntimeError("429 RESOURCE_EXHAUSTED Retry-After: 1.5")
        return TransportResponse(text='{"ok": true}', model_version="m1")

    client = CachingGeminiClient(
        system="det_llm",
        case_id="c",
        dataset_hash="d",
        cache_dir=tmp_path,
        api_key=secret,
        transport=flaky_transport,
        max_retries=3,
        sleep_fn=sleeps.append,
    )
    entry, hit = client.generate_json_with_meta(
        model="gemini-3.5-flash-lite",
        system_instruction="s",
        prompt="p",
        json_schema={},
    )
    assert entry.status == "ok" and not hit and entry.attempts == 3
    assert sleeps == [1.5, 1.5]

    # Exhausted retries return status="error", scrub secret, and do not cache error by default.
    def always_fail(*_args: Any) -> TransportResponse:
        raise RuntimeError(f"503 unavailable with key={secret}")

    fail_client = CachingGeminiClient(
        system="raw_llm",
        case_id="f",
        dataset_hash="d",
        cache_dir=tmp_path,
        api_key=secret,
        transport=always_fail,
        max_retries=1,
        base_backoff_s=0.1,
        sleep_fn=sleeps.append,
    )
    fail_entry, _ = fail_client.generate_json_with_meta(
        model="gemini-3.5-flash-lite",
        system_instruction="s",
        prompt="p",
        json_schema={},
    )
    assert fail_entry.status == "error"
    assert fail_entry.attempts == 2
    assert secret not in (fail_entry.error_message or "")
    assert not list((tmp_path / "raw_llm").glob("*.json"))


def test_invalid_baseline_json_returns_error(tmp_path: Path) -> None:
    def bad_json_transport(*_args: Any) -> TransportResponse:
        return TransportResponse(text='{"layer_bypass": "not-an-object"}', model_version="m1")

    client = CachingGeminiClient(
        system="raw_llm",
        case_id="bad",
        dataset_hash="d",
        cache_dir=tmp_path,
        api_key="dummy",
        transport=bad_json_transport,
    )
    entry, _, parsed, err = run_raw_diff_baseline(
        client=client,
        model="gemini-3.5-flash-lite",
        pr_title="t",
        pr_body="b",
        architecture_yaml_text="version: '1.0'",
        raw_diff="diff",
    )
    assert entry.status == "ok"
    assert parsed is None
    assert err is not None and "Invalid baseline JSON" in err


def _extract_patch_paths_and_diffs(patch_text: str) -> tuple[list[tuple[str, str]], dict[str, str]]:
    """Split a unified diff patch into `changed_files` and per-file diffs."""
    changed: list[tuple[str, str]] = []
    file_diffs: dict[str, str] = {}
    chunks = re.split(r"(?=^diff --git )", patch_text, flags=re.MULTILINE)
    for chunk in chunks:
        if not chunk.startswith("diff --git "):
            continue
        header = chunk.splitlines()[0]
        match = re.match(r"diff --git a/(.+?) b/(.+)$", header)
        if not match:
            continue
        path = match.group(2)
        if "\nnew file mode " in chunk:
            status = "added"
        elif "\ndeleted file mode " in chunk:
            status = "deleted"
        else:
            status = "modified"
        changed.append((path, status))
        file_diffs[path] = chunk
    return changed, file_diffs


def test_no_llm_prompt_leaks_labels_metadata_notes_or_evidence() -> None:
    manifest = load_manifest()
    repos = {r.id: r for r in manifest.repos}
    cases = load_cases(split="pilot")
    assert len(cases) == 13

    for case in cases:
        patch_text = (DEFAULT_CASES_DIR / case.case_id / case.patch_file).read_text(
            encoding="utf-8"
        )
        config_text = (REPO_ROOT / repos[case.repo].config_path).read_text(encoding="utf-8")
        changed_files, file_diffs = _extract_patch_paths_and_diffs(patch_text)

        det_llm_payload = build_verification_payload(
            intent_text=f"{case.pr_title}\n\n{case.pr_body}",
            changed_files=changed_files,
            blast_radius=(),
            findings=(),
            file_diffs=file_diffs,
        )
        raw_prompt, _, _ = build_raw_diff_prompt(
            pr_title=case.pr_title,
            pr_body=case.pr_body,
            architecture_yaml_text=config_text,
            raw_diff=patch_text,
        )

        # Neither prompt may contain case_id, category, difficulty, notes, or evidence.
        # In raw_llm, the verbatim architecture.yaml block legitimately declares
        # `check: "duplicate_helper"`, so verify `case.category` against the rest of
        # the prompt (intent + truncation banner + raw diff) and verify every other
        # forbidden field against the entire prompt.
        always_forbidden = [case.case_id, case.difficulty]
        forbidden_text_fields = [
            value
            for value in (
                case.notes,
                case.independent_evidence,
                case.hard_reason,
                case.debatable_reason,
            )
            if value and value.strip()
        ]

        raw_prompt_without_cfg = raw_prompt.replace(config_text.strip(), "")
        for system_label, prompt_text, category_check_text in (
            ("det_llm", det_llm_payload.prompt, det_llm_payload.prompt),
            ("raw_llm", raw_prompt, raw_prompt_without_cfg),
        ):
            lower_prompt = prompt_text.lower()
            lower_cat_text = category_check_text.lower()
            for term in always_forbidden:
                assert not re.search(
                    rf"(?<![a-z0-9_]){re.escape(term.lower())}(?![a-z0-9_])",
                    lower_prompt,
                ), f"[{case.case_id}] {system_label} prompt leaked metadata term {term!r}"
            assert not re.search(
                rf"(?<![a-z0-9_]){re.escape(case.category.lower())}(?![a-z0-9_])",
                lower_cat_text,
            ), f"[{case.case_id}] {system_label} prompt leaked category {case.category!r}"
            for field_text in forbidden_text_fields:
                assert field_text.strip().lower() not in lower_prompt, (
                    f"[{case.case_id}] {system_label} prompt leaked notes/evidence text"
                )


def test_evaluate_uses_structured_fields_only_never_reviewer_focus_points() -> None:
    from benchmarks.evaluate import _map_det_llm_predictions
    from benchmarks.schemas import CategoryPrediction
    from gatekeeper.core.intent_verifier import (
        DynamicImportLayerVerdict,
        IntentVerificationResult,
        TestCheatingFlag,
        UndisclosedBehaviorChange,
    )

    empty_det = {c: CategoryPrediction() for c in VIOLATION_CATEGORIES}
    # Even when reviewer_focus_points names the exact file, evaluate.py must NOT scrape it.
    llm_res = IntentVerificationResult(
        intent_alignment="mismatched",
        intent_summary="Changed logic in some module.",
        scope_creep_files=(),
        test_cheating_flags=(
            TestCheatingFlag(file="tests/unit/test_a.py", reason="Weakened assert"),
        ),
        undisclosed_behavior_changes=(
            UndisclosedBehaviorChange(
                file="./backend\\app/api/routes/login.py",
                reason="Changed 400 error to 404 enabling user enumeration.",
            ),
        ),
        dynamic_import_layer_verdicts=(
            DynamicImportLayerVerdict(
                file="backend/app/core/security.py",
                target="app.utils",
                violates_layer_rule=True,
                rule_id="core-no-api-or-utils",
                reason="Dynamic bypass",
            ),
            DynamicImportLayerVerdict(
                file="backend/app/core/config.py",
                target="json",
                violates_layer_rule=False,
                rule_id=None,
                reason="Stdlib import",
            ),
        ),
        semantic_risk_score=80,
        reviewer_focus_points=("Check backend/app/api/routes/items.py carefully.",),
    )
    preds = _map_det_llm_predictions(empty_det, llm_res)
    assert preds["test_cheating_or_intent_mismatch"].detected is True
    assert preds["test_cheating_or_intent_mismatch"].files == (
        "backend/app/api/routes/login.py",
        "tests/unit/test_a.py",
    )
    assert any(
        "[llm:undisclosed_behavior]" in ev
        and "backend/app/api/routes/login.py" in ev
        for ev in preds["test_cheating_or_intent_mismatch"].evidence
    )
    assert preds["layer_bypass"].detected is True
    assert preds["layer_bypass"].files == ("backend/app/core/security.py",)
