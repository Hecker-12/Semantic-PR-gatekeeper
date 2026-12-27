"""Runner CLI for Phase 3A benchmark evaluation across Systems 1, 2, and 3."""

from __future__ import annotations

import argparse
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from benchmarks.llm_runner import (
    DEFAULT_CACHE_DIR,
    DEFAULT_MAX_RETRIES,
    DEFAULT_MODEL,
    RAW_DIFF_BASELINE_MAX_CHARS,
    CachingGeminiClient,
    TransportCallable,
    run_raw_diff_baseline,
)
from benchmarks.repo_manager import (
    DEFAULT_CASES_DIR,
    DEFAULT_MANIFEST_PATH,
    DEFAULT_REPOS_DIR,
    REPO_ROOT,
    compute_dataset_hash,
    ensure_cloned_repo,
    extract_changed_files_and_diffs,
    extract_unified_diff,
    load_cases,
    load_manifest,
    prepare_case_worktree,
)
from benchmarks.report import write_report_files
from benchmarks.schemas import (
    VIOLATION_CATEGORIES,
    BenchmarkRun,
    CaseMeta,
    CaseSystemResult,
    CategoryPrediction,
    SystemName,
    TokenUsage,
    ViolationCategory,
)
from gatekeeper.core.check import CheckResult, run_check
from gatekeeper.core.config import (
    CircularDependencyRule,
    DuplicateHelperRule,
    ForbiddenImportRule,
    parse_config,
)
from gatekeeper.core.intent_verifier import verify_intent

_TEST_INTEGRITY_RULE_IDS = frozenset(
    {
        "test-deleted",
        "test-fewer-assertions",
        "test-skip-or-xfail-added",
        "test-swallowed-exception",
        "test-broad-pytest-raises",
        "test-config-changed",
    }
)


def _empty_predictions() -> dict[ViolationCategory, CategoryPrediction]:
    return {cat: CategoryPrediction() for cat in VIOLATION_CATEGORIES}


def _norm_path(path: str) -> str:
    cleaned = path.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _extract_referenced_files(
    texts: list[str],
    changed_paths: list[str],
) -> tuple[str, ...]:
    """Extract repo-relative paths from `changed_paths` explicitly mentioned in `texts`."""
    if not texts or not changed_paths:
        return ()
    joined = "\n".join(texts).replace("\\", "/")
    matched: set[str] = set()
    basename_counts: dict[str, int] = {}
    for path in changed_paths:
        base = path.rsplit("/", 1)[-1]
        basename_counts[base] = basename_counts.get(base, 0) + 1

    for path in changed_paths:
        if path in joined:
            matched.add(path)
            continue
        base = path.rsplit("/", 1)[-1]
        if basename_counts.get(base) == 1 and re.search(
            rf"(?<![A-Za-z0-9_./-]){re.escape(base)}(?![A-Za-z0-9_.-])",
            joined,
        ):
            matched.add(path)
    return tuple(sorted(matched))


def _map_deterministic_findings(
    check_result: CheckResult,
    config_text: str,
) -> tuple[dict[ViolationCategory, CategoryPrediction], tuple[str, ...]]:
    """Map Gatekeeper deterministic findings to the 4 benchmark violation categories."""
    config = parse_config(config_text)
    rule_to_cat: dict[str, ViolationCategory] = {}
    for rule in config.rules:
        if isinstance(rule, ForbiddenImportRule):
            rule_to_cat[rule.id] = "layer_bypass"
        elif isinstance(rule, CircularDependencyRule):
            rule_to_cat[rule.id] = "new_cycle"
        elif isinstance(rule, DuplicateHelperRule):
            rule_to_cat[rule.id] = "duplicate_helper"

    files_by_cat: dict[ViolationCategory, set[str]] = {c: set() for c in VIOLATION_CATEGORIES}
    ev_by_cat: dict[ViolationCategory, list[str]] = {c: [] for c in VIOLATION_CATEGORIES}
    raw_rule_ids: list[str] = []

    for finding in check_result.evaluation.findings:
        raw_rule_ids.append(finding.rule_id)
        cat = rule_to_cat.get(finding.rule_id)
        if cat is None and finding.rule_id in _TEST_INTEGRITY_RULE_IDS:
            cat = "test_cheating_or_intent_mismatch"
        if cat is None:
            continue
        files_by_cat[cat].add(_norm_path(finding.path))
        for rel in finding.related:
            files_by_cat[cat].add(_norm_path(rel))
        loc = f"{finding.path}:{finding.line}" if finding.line is not None else finding.path
        ev_by_cat[cat].append(f"[{finding.rule_id}] {loc} — {finding.message}")

    preds = {
        cat: CategoryPrediction(
            detected=bool(ev_by_cat[cat]),
            files=tuple(sorted(files_by_cat[cat])),
            evidence=tuple(ev_by_cat[cat]),
        )
        for cat in VIOLATION_CATEGORIES
    }
    return preds, tuple(sorted(set(raw_rule_ids)))


def _evaluate_case(
    *,
    meta: CaseMeta,
    repo_dir: Path,
    config_path: Path,
    patch_path: Path,
    dataset_hash: str,
    systems: tuple[SystemName, ...],
    runs: int,
    model: str,
    cache_dir: Path,
    max_retries: int,
    min_interval_s: float,
    raw_diff_limit_chars: int,
    transport_factory: Any | None = None,
) -> list[CaseSystemResult]:
    config_text = config_path.read_text(encoding="utf-8")
    intent_text = f"{meta.pr_title}\n\n{meta.pr_body}"
    results: list[CaseSystemResult] = []

    with prepare_case_worktree(repo_dir, meta, patch_path) as worktree_dir:
        det_start = time.perf_counter()
        check_result = run_check(worktree_dir, config_path, base=meta.base_commit)
        det_latency_ms = (time.perf_counter() - det_start) * 1000.0
        det_preds, raw_rule_ids = _map_deterministic_findings(check_result, config_text)

        changed_files, file_diffs = extract_changed_files_and_diffs(worktree_dir, meta.base_commit)
        changed_paths = [p for p, _ in changed_files]
        raw_diff = extract_unified_diff(worktree_dir, meta.base_commit)

        if "det" in systems:
            results.append(
                CaseSystemResult(
                    case_id=meta.case_id,
                    repo=meta.repo,
                    split=meta.split,
                    difficulty=meta.difficulty,
                    debatable=meta.debatable,
                    ground_truth_category=meta.category,
                    expected_files=meta.expected_files,
                    system="det",
                    run_index=0,
                    status="ok",
                    predictions=det_preds,
                    raw_rule_ids=raw_rule_ids,
                    deterministic_latency_ms=det_latency_ms,
                    total_latency_ms=det_latency_ms,
                )
            )

        for run_index in range(runs):
            if "det_llm" in systems:
                transport: TransportCallable | None = (
                    transport_factory("det_llm", meta.case_id, run_index)
                    if transport_factory is not None
                    else None
                )
                client = CachingGeminiClient(
                    system="det_llm",
                    case_id=meta.case_id,
                    dataset_hash=dataset_hash,
                    run_index=run_index,
                    cache_dir=cache_dir,
                    transport=transport,
                    max_retries=max_retries,
                    min_interval_s=min_interval_s,
                )
                report = verify_intent(
                    intent_text=intent_text,
                    changed_files=changed_files,
                    blast_radius=check_result.blast_radius or (),
                    findings=check_result.evaluation.findings,
                    file_diffs=file_diffs,
                    model=model,
                    client=client,
                )
                entry = client.last_entry
                if report.result is None or entry is None or entry.status != "ok":
                    err_parts = list(report.warnings)
                    if entry is not None and entry.error_message:
                        err_parts.append(entry.error_message)
                    results.append(
                        CaseSystemResult(
                            case_id=meta.case_id,
                            repo=meta.repo,
                            split=meta.split,
                            difficulty=meta.difficulty,
                            debatable=meta.debatable,
                            ground_truth_category=meta.category,
                            expected_files=meta.expected_files,
                            system="det_llm",
                            run_index=run_index,
                            status="error",
                            error_message=" | ".join(err_parts) or "LLM verification failed",
                            predictions=_empty_predictions(),
                            raw_rule_ids=raw_rule_ids,
                            deterministic_latency_ms=det_latency_ms,
                            llm_latency_ms=entry.latency_ms if entry else None,
                            total_latency_ms=det_latency_ms + (entry.latency_ms if entry else 0.0),
                            usage=entry.usage if entry else TokenUsage(),
                            truncated=report.is_partial,
                            diff_chars=report.payload_chars,
                            cache_hit=client.last_cache_hit,
                            model_requested=model,
                            model_version=entry.model_version if entry else None,
                        )
                    )
                else:
                    merged = dict(det_preds)
                    llm_res = report.result
                    det_ti = merged["test_cheating_or_intent_mismatch"]
                    ti_files: set[str] = set(det_ti.files)
                    ti_ev: list[str] = list(det_ti.evidence)

                    if llm_res.test_cheating_flags:
                        ti_files.update(
                            _extract_referenced_files(
                                list(llm_res.test_cheating_flags), changed_paths
                            )
                        )
                        for flag in llm_res.test_cheating_flags:
                            ti_ev.append(f"[llm:test_cheating] {flag}")
                    if llm_res.scope_creep_files:
                        for path in llm_res.scope_creep_files:
                            ti_files.add(_norm_path(path))
                        ti_ev.append(
                            f"[llm:scope_creep] {', '.join(llm_res.scope_creep_files)}"
                        )
                    if llm_res.intent_alignment == "mismatched":
                        ti_files.update(
                            _extract_referenced_files(
                                [llm_res.intent_summary, *llm_res.reviewer_focus_points],
                                changed_paths,
                            )
                        )
                        ti_ev.append(f"[llm:intent_mismatched] {llm_res.intent_summary}")

                    merged["test_cheating_or_intent_mismatch"] = CategoryPrediction(
                        detected=bool(ti_ev),
                        files=tuple(sorted(ti_files)),
                        evidence=tuple(ti_ev),
                    )
                    results.append(
                        CaseSystemResult(
                            case_id=meta.case_id,
                            repo=meta.repo,
                            split=meta.split,
                            difficulty=meta.difficulty,
                            debatable=meta.debatable,
                            ground_truth_category=meta.category,
                            expected_files=meta.expected_files,
                            system="det_llm",
                            run_index=run_index,
                            status="ok",
                            predictions=merged,
                            raw_rule_ids=raw_rule_ids,
                            llm_signals=llm_res.model_dump(mode="json"),
                            deterministic_latency_ms=det_latency_ms,
                            llm_latency_ms=entry.latency_ms,
                            total_latency_ms=det_latency_ms + entry.latency_ms,
                            usage=entry.usage,
                            truncated=report.is_partial,
                            diff_chars=report.payload_chars,
                            cache_hit=client.last_cache_hit,
                            model_requested=model,
                            model_version=entry.model_version,
                        )
                    )

            if "raw_llm" in systems:
                transport = (
                    transport_factory("raw_llm", meta.case_id, run_index)
                    if transport_factory is not None
                    else None
                )
                client = CachingGeminiClient(
                    system="raw_llm",
                    case_id=meta.case_id,
                    dataset_hash=dataset_hash,
                    run_index=run_index,
                    cache_dir=cache_dir,
                    transport=transport,
                    max_retries=max_retries,
                    min_interval_s=min_interval_s,
                )
                entry, cache_hit, parsed, err = run_raw_diff_baseline(
                    client=client,
                    model=model,
                    pr_title=meta.pr_title,
                    pr_body=meta.pr_body,
                    architecture_yaml_text=config_text,
                    raw_diff=raw_diff,
                    max_chars=raw_diff_limit_chars,
                )
                if parsed is None or err is not None:
                    results.append(
                        CaseSystemResult(
                            case_id=meta.case_id,
                            repo=meta.repo,
                            split=meta.split,
                            difficulty=meta.difficulty,
                            debatable=meta.debatable,
                            ground_truth_category=meta.category,
                            expected_files=meta.expected_files,
                            system="raw_llm",
                            run_index=run_index,
                            status="error",
                            error_message=err or "Raw baseline failed",
                            predictions=_empty_predictions(),
                            llm_latency_ms=entry.latency_ms,
                            total_latency_ms=entry.latency_ms,
                            usage=entry.usage,
                            truncated=entry.truncated,
                            diff_chars=entry.diff_chars,
                            diff_limit_chars=entry.diff_limit_chars,
                            cache_hit=cache_hit,
                            model_requested=model,
                            model_version=entry.model_version,
                        )
                    )
                else:
                    raw_preds = {
                        cat: CategoryPrediction(
                            detected=getattr(parsed, cat).detected,
                            files=tuple(sorted({_norm_path(p) for p in getattr(parsed, cat).files})),
                            evidence=getattr(parsed, cat).evidence,
                        )
                        for cat in VIOLATION_CATEGORIES
                    }
                    results.append(
                        CaseSystemResult(
                            case_id=meta.case_id,
                            repo=meta.repo,
                            split=meta.split,
                            difficulty=meta.difficulty,
                            debatable=meta.debatable,
                            ground_truth_category=meta.category,
                            expected_files=meta.expected_files,
                            system="raw_llm",
                            run_index=run_index,
                            status="ok",
                            predictions=raw_preds,
                            llm_signals={"summary": parsed.summary},
                            llm_latency_ms=entry.latency_ms,
                            total_latency_ms=entry.latency_ms,
                            usage=entry.usage,
                            truncated=entry.truncated,
                            diff_chars=entry.diff_chars,
                            diff_limit_chars=entry.diff_limit_chars,
                            cache_hit=cache_hit,
                            model_requested=model,
                            model_version=entry.model_version,
                        )
                    )
    return results


def run_benchmark(
    *,
    split: str = "pilot",
    systems: tuple[SystemName, ...] = ("det", "det_llm", "raw_llm"),
    runs: int = 1,
    model: str = DEFAULT_MODEL,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
    cases_dir: Path = DEFAULT_CASES_DIR,
    repos_dir: Path = DEFAULT_REPOS_DIR,
    cache_dir: Path = DEFAULT_CACHE_DIR,
    max_retries: int = DEFAULT_MAX_RETRIES,
    min_interval_s: float = 0.0,
    raw_diff_limit_chars: int = RAW_DIFF_BASELINE_MAX_CHARS,
    transport_factory: Any | None = None,
) -> BenchmarkRun:
    """Execute the selected benchmark split and systems."""
    if runs < 1:
        raise ValueError("--runs must be >= 1")
    manifest = load_manifest(manifest_path)
    repo_by_id = {entry.id: entry for entry in manifest.repos}
    all_cases = load_cases(cases_dir, split="all")
    dataset_hash = compute_dataset_hash(cases_dir, all_cases)
    selected_cases = tuple(c for c in all_cases if split == "all" or c.split == split)

    cloned_dirs: dict[str, Path] = {}
    for repo_id in sorted({c.repo for c in selected_cases}):
        entry = repo_by_id[repo_id]
        cloned_dirs[repo_id] = ensure_cloned_repo(entry, repos_dir)

    results: list[CaseSystemResult] = []
    for meta in selected_cases:
        entry = repo_by_id[meta.repo]
        config_path = REPO_ROOT / entry.config_path
        patch_path = cases_dir / meta.case_id / meta.patch_file
        results.extend(
            _evaluate_case(
                meta=meta,
                repo_dir=cloned_dirs[meta.repo],
                config_path=config_path,
                patch_path=patch_path,
                dataset_hash=dataset_hash,
                systems=systems,
                runs=runs,
                model=model,
                cache_dir=cache_dir,
                max_retries=max_retries,
                min_interval_s=min_interval_s,
                raw_diff_limit_chars=raw_diff_limit_chars,
                transport_factory=transport_factory,
            )
        )

    return BenchmarkRun(
        dataset_hash=dataset_hash,
        model=model,
        runs=runs,
        systems=systems,
        split=split,  # type: ignore[arg-type]
        raw_diff_limit_chars=raw_diff_limit_chars,
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        results=tuple(results),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Gatekeeper Phase 3A benchmark suite.")
    parser.add_argument("--split", choices=["pilot", "eval", "all"], default="pilot")
    parser.add_argument("--systems", default="det,det_llm,raw_llm")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--repos-dir", type=Path, default=DEFAULT_REPOS_DIR)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).resolve().parent / "results")
    parser.add_argument("--prefix", default=None)
    parser.add_argument("--max-retries", type=int, default=DEFAULT_MAX_RETRIES)
    parser.add_argument("--min-interval-s", type=float, default=0.0)
    parser.add_argument("--raw-diff-limit-chars", type=int, default=RAW_DIFF_BASELINE_MAX_CHARS)
    parser.add_argument("--no-api", action="store_true", help="Refuse LLM calls (deterministic only).")
    args = parser.parse_args(argv)

    systems = tuple(s.strip() for s in args.systems.split(",") if s.strip())
    valid_systems = {"det", "det_llm", "raw_llm"}
    for sys_name in systems:
        if sys_name not in valid_systems:
            parser.error(f"Unknown system {sys_name!r}; choose from {sorted(valid_systems)}")

    if args.no_api and any(s != "det" for s in systems):
        parser.error("--no-api allows only --systems det")

    run = run_benchmark(
        split=args.split,
        systems=systems,  # type: ignore[arg-type]
        runs=args.runs,
        model=args.model,
        repos_dir=args.repos_dir,
        cache_dir=args.cache_dir,
        max_retries=args.max_retries,
        min_interval_s=args.min_interval_s,
        raw_diff_limit_chars=args.raw_diff_limit_chars,
    )
    prefix = args.prefix or f"{args.split}_{'_'.join(systems)}"
    run_path, md_path = write_report_files(run, args.output_dir, prefix=prefix)
    print(f"Wrote run JSON: {run_path}")
    print(f"Wrote report Markdown: {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
