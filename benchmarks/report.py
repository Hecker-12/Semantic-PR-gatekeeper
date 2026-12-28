"""Scoring and Markdown/JSON reporting for Phase 3A benchmarks.

Scoring rules enforced here:
- True positive (TP) requires predicting the right category AND at least one
  expected repo-relative POSIX file path. Predicting the right category with
  only wrong files is recorded as `wrong_file` and counts as FN (not TP).
- Failed calls (`status == "error"`) count explicitly as `FAILED` and NEVER as
  `TN` ("no finding"). Both succeeded-only recall and end-to-end recall
  `TP / (TP + FN + FAILED_on_pos)` are reported.
- `pilot` and `eval` splits are ALWAYS reported separately.
- `debatable` cases are ALWAYS scored in a separate table from unambiguous cases.
- When `--runs > 1`, mean/std/min/max variance and per-case flip rates are reported.
"""

from __future__ import annotations

import json
import math
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from benchmarks.schemas import (
    VIOLATION_CATEGORIES,
    BenchmarkRun,
    CaseSystemResult,
    SystemName,
    ViolationCategory,
)


def _norm_path(path: str) -> str:
    cleaned = path.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned


def _ratio(num: int, den: int) -> float | None:
    return (num / den) if den > 0 else None


def _fmt_pct(val: float | None) -> str:
    return f"{val * 100:.1f}%" if val is not None else "N/A"


def _fmt_num(val: float | None, digits: int = 1) -> str:
    return f"{val:.{digits}f}" if val is not None else "N/A"


def _percentile(values: list[float], pct: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    idx = (len(ordered) - 1) * pct
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return ordered[lo]
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (idx - lo)


def score_category(
    results: list[CaseSystemResult],
    category: ViolationCategory,
) -> dict[str, Any]:
    """Score one system's predictions on a single violation category."""
    tp = 0
    wrong_file = 0
    fn = 0
    fp = 0
    tn = 0
    failed_pos = 0
    failed_neg = 0

    for res in results:
        is_pos = res.ground_truth_category == category
        if res.status != "ok":
            if is_pos:
                failed_pos += 1
            else:
                failed_neg += 1
            continue

        pred = res.predictions[category]
        if is_pos:
            if pred.detected:
                expected_set = {_norm_path(p) for p in res.expected_files}
                predicted_set = {_norm_path(p) for p in pred.files}
                if expected_set & predicted_set:
                    tp += 1
                else:
                    wrong_file += 1
                    fn += 1
            else:
                fn += 1
        else:
            if pred.detected:
                fp += 1
            else:
                tn += 1

    precision = _ratio(tp, tp + fp)
    recall_succeeded = _ratio(tp, tp + fn)
    recall_e2e = _ratio(tp, tp + fn + failed_pos)
    false_alarm_rate = _ratio(fp, fp + tn)
    return {
        "tp": tp,
        "wrong_file": wrong_file,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "failed_pos": failed_pos,
        "failed_neg": failed_neg,
        "failed_total": failed_pos + failed_neg,
        "precision": precision,
        "recall_succeeded": recall_succeeded,
        "recall_e2e": recall_e2e,
        "false_alarm_rate": false_alarm_rate,
    }


def score_slice(results: list[CaseSystemResult]) -> dict[str, Any]:
    """Compute per-category, micro, clean false alarms, tokens, latency, and truncation."""
    per_category = {cat: score_category(results, cat) for cat in VIOLATION_CATEGORIES}

    total_tp = sum(m["tp"] for m in per_category.values())
    total_wrong_file = sum(m["wrong_file"] for m in per_category.values())
    total_fn = sum(m["fn"] for m in per_category.values())
    total_fp = sum(m["fp"] for m in per_category.values())
    total_tn = sum(m["tn"] for m in per_category.values())
    total_failed_pos = sum(m["failed_pos"] for m in per_category.values())
    total_failed_neg = sum(m["failed_neg"] for m in per_category.values())

    clean_cases = [r for r in results if r.ground_truth_category == "clean"]
    clean_failed = sum(1 for r in clean_cases if r.status != "ok")
    clean_ok = [r for r in clean_cases if r.status == "ok"]
    clean_false_alarms = sum(
        1 for r in clean_ok if any(pred.detected for pred in r.predictions.values())
    )
    clean_false_alarm_rate = _ratio(clean_false_alarms, len(clean_ok))

    failed_calls = sum(1 for r in results if r.status != "ok")
    truncated_calls = sum(1 for r in results if r.truncated)

    prompt_tokens = [r.usage.prompt_tokens for r in results if r.usage.prompt_tokens is not None]
    output_tokens = [r.usage.output_tokens for r in results if r.usage.output_tokens is not None]
    total_tokens = [r.usage.total_tokens for r in results if r.usage.total_tokens is not None]
    llm_latencies = [r.llm_latency_ms for r in results if r.llm_latency_ms is not None]
    det_latencies = [r.deterministic_latency_ms for r in results]

    return {
        "n_records": len(results),
        "failed_calls": failed_calls,
        "truncated_calls": truncated_calls,
        "per_category": per_category,
        "micro": {
            "tp": total_tp,
            "wrong_file": total_wrong_file,
            "fn": total_fn,
            "fp": total_fp,
            "tn": total_tn,
            "failed_pos": total_failed_pos,
            "failed_neg": total_failed_neg,
            "precision": _ratio(total_tp, total_tp + total_fp),
            "recall_succeeded": _ratio(total_tp, total_tp + total_fn),
            "recall_e2e": _ratio(total_tp, total_tp + total_fn + total_failed_pos),
        },
        "clean": {
            "total": len(clean_cases),
            "succeeded": len(clean_ok),
            "failed": clean_failed,
            "false_alarms": clean_false_alarms,
            "false_alarm_rate": clean_false_alarm_rate,
        },
        "tokens": {
            "prompt_total": sum(prompt_tokens) if prompt_tokens else None,
            "output_total": sum(output_tokens) if output_tokens else None,
            "total": sum(total_tokens) if total_tokens else None,
            "mean_total": statistics.mean(total_tokens) if total_tokens else None,
        },
        "latency_ms": {
            "det_mean": statistics.mean(det_latencies) if det_latencies else None,
            "det_p95": _percentile(det_latencies, 0.95),
            "llm_mean": statistics.mean(llm_latencies) if llm_latencies else None,
            "llm_p50": _percentile(llm_latencies, 0.50),
            "llm_p95": _percentile(llm_latencies, 0.95),
        },
    }


def _compute_run_variance(results: list[CaseSystemResult]) -> dict[str, Any]:
    by_run: dict[int, list[CaseSystemResult]] = defaultdict(list)
    for res in results:
        by_run[res.run_index].append(res)
    run_indices = sorted(by_run)
    if len(run_indices) <= 1:
        return {"runs": len(run_indices), "variability": None}

    precisions: list[float] = []
    recalls: list[float] = []
    clean_fa: list[float] = []
    totals: list[float] = []
    latencies: list[float] = []

    for idx in run_indices:
        scored = score_slice(by_run[idx])
        if scored["micro"]["precision"] is not None:
            precisions.append(scored["micro"]["precision"])
        if scored["micro"]["recall_e2e"] is not None:
            recalls.append(scored["micro"]["recall_e2e"])
        if scored["clean"]["false_alarm_rate"] is not None:
            clean_fa.append(scored["clean"]["false_alarm_rate"])
        if scored["tokens"]["total"] is not None:
            totals.append(float(scored["tokens"]["total"]))
        if scored["latency_ms"]["llm_mean"] is not None:
            latencies.append(float(scored["latency_ms"]["llm_mean"]))

    by_case: dict[str, list[tuple[str, ...]]] = defaultdict(list)
    for res in results:
        sig = (
            ("ERROR",)
            if res.status != "ok"
            else tuple(sorted(c for c, p in res.predictions.items() if p.detected))
        )
        by_case[res.case_id].append(sig)

    flipped_cases = sorted(cid for cid, sigs in by_case.items() if len(set(sigs)) > 1)
    n_cases = len(by_case)

    def _stats(vals: list[float]) -> dict[str, float | None]:
        if not vals:
            return {"mean": None, "std": None, "min": None, "max": None}
        return {
            "mean": statistics.mean(vals),
            "std": statistics.stdev(vals) if len(vals) > 1 else 0.0,
            "min": min(vals),
            "max": max(vals),
        }

    return {
        "runs": len(run_indices),
        "variability": {
            "precision": _stats(precisions),
            "recall_e2e": _stats(recalls),
            "clean_false_alarm_rate": _stats(clean_fa),
            "total_tokens": _stats(totals),
            "llm_latency_ms_mean": _stats(latencies),
            "cases_total": n_cases,
            "cases_unanimous": n_cases - len(flipped_cases),
            "flipped_cases": flipped_cases,
            "flip_rate": _ratio(len(flipped_cases), n_cases),
        },
    }


def build_report_data(run: BenchmarkRun) -> dict[str, Any]:
    """Build structured report dictionary grouped strictly by split and debatability."""
    splits_present = sorted({r.split for r in run.results})
    grouped: dict[str, dict[str, Any]] = {}
    for split in splits_present:
        split_results = [r for r in run.results if r.split == split]
        split_data: dict[str, Any] = {}
        for label, is_debatable in (("unambiguous", False), ("debatable", True)):
            subset = [r for r in split_results if r.debatable == is_debatable]
            if not subset:
                continue
            by_system: dict[str, Any] = {}
            for system in run.systems:
                sys_res = [r for r in subset if r.system == system]
                if not sys_res:
                    continue
                hard_res = [r for r in sys_res if r.difficulty == "hard"]
                std_res = [r for r in sys_res if r.difficulty == "standard"]
                by_system[system] = {
                    "overall": score_slice(sys_res),
                    "standard": score_slice(std_res) if std_res else None,
                    "hard": score_slice(hard_res) if hard_res else None,
                    "variance": _compute_run_variance(sys_res),
                }
            split_data[label] = by_system
        grouped[split] = split_data

    return {
        "dataset_hash": run.dataset_hash,
        "model": run.model,
        "runs": run.runs,
        "systems": list(run.systems),
        "raw_diff_limit_chars": run.raw_diff_limit_chars,
        "created_at_utc": run.created_at_utc,
        "splits": grouped,
    }


def _render_category_table(system: str, scored: dict[str, Any]) -> list[str]:
    lines = [
        f"#### System: `{system}`",
        "| Category | TP | WrongFile | FN | FP | TN | FAILED (pos/neg) | Precision | Recall (ok) | Recall (e2e) | FA Rate |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for cat in VIOLATION_CATEGORIES:
        m = scored["per_category"][cat]
        lines.append(
            f"| `{cat}` | {m['tp']} | {m['wrong_file']} | {m['fn']} | {m['fp']} | {m['tn']} "
            f"| {m['failed_pos']}/{m['failed_neg']} "
            f"| {_fmt_pct(m['precision'])} "
            f"| {_fmt_pct(m['recall_succeeded'])} "
            f"| {_fmt_pct(m['recall_e2e'])} "
            f"| {_fmt_pct(m['false_alarm_rate'])} |"
        )
    mi = scored["micro"]
    cl = scored["clean"]
    tk = scored["tokens"]
    la = scored["latency_ms"]
    lines.append(
        f"| **Micro** | **{mi['tp']}** | **{mi['wrong_file']}** | **{mi['fn']}** | **{mi['fp']}** "
        f"| **{mi['tn']}** | **{mi['failed_pos']}/{mi['failed_neg']}** "
        f"| **{_fmt_pct(mi['precision'])}** | **{_fmt_pct(mi['recall_succeeded'])}** "
        f"| **{_fmt_pct(mi['recall_e2e'])}** | - |"
    )
    lines.append(
        f"- Clean PRs: {cl['false_alarms']}/{cl['succeeded']} false alarms "
        f"({_fmt_pct(cl['false_alarm_rate'])}), {cl['failed']} failed"
    )
    lines.append(
        f"- Truncated calls: {scored['truncated_calls']}/{scored['n_records']} | "
        f"Failed calls: {scored['failed_calls']}/{scored['n_records']}"
    )
    lines.append(
        f"- Tokens (prompt/output/total): {tk['prompt_total']} / {tk['output_total']} / {tk['total']} "
        f"(mean/call: {_fmt_num(tk['mean_total'])})"
    )
    lines.append(
        f"- Latency ms: det mean={_fmt_num(la['det_mean'])} p95={_fmt_num(la['det_p95'])} | "
        f"llm mean={_fmt_num(la['llm_mean'])} p50={_fmt_num(la['llm_p50'])} p95={_fmt_num(la['llm_p95'])}"
    )
    return lines


def render_markdown_report(report: dict[str, Any]) -> str:
    """Render a benchmark report dict into Markdown."""
    lines = [
        "# Gatekeeper Benchmark Report",
        "",
        f"- Dataset hash (SHA-256): `{report['dataset_hash']}`",
        f"- Model: `{report['model']}`",
        f"- Repeated runs: `{report['runs']}`",
        f"- Raw-diff baseline limit: `{report['raw_diff_limit_chars']}` chars",
        f"- Generated (UTC): `{report['created_at_utc']}`",
        "",
        "Rules: TP requires right category + expected file. `FAILED` calls are never counted as `TN`. "
        "`pilot` and `eval` splits are reported separately. `debatable` cases are scored separately.",
    ]

    for split, split_data in report["splits"].items():
        lines.append("")
        lines.append(f"## Split: `{split}`")
        for label in ("unambiguous", "debatable"):
            if label not in split_data:
                continue
            lines.append("")
            lines.append(f"### {label.title()} cases")
            for system, sys_data in split_data[label].items():
                lines.append("")
                lines.extend(_render_category_table(system, sys_data["overall"]))
                if sys_data["hard"] is not None:
                    h_mi = sys_data["hard"]["micro"]
                    s_mi = sys_data["standard"]["micro"] if sys_data["standard"] else None
                    std_str = (
                        f"standard e2e recall={_fmt_pct(s_mi['recall_e2e'])}"
                        if s_mi is not None
                        else "standard=N/A"
                    )
                    lines.append(
                        f"- Difficulty breakdown: {std_str} | "
                        f"hard e2e recall={_fmt_pct(h_mi['recall_e2e'])} "
                        f"(TP={h_mi['tp']}, FN={h_mi['fn']}, WrongFile={h_mi['wrong_file']}, "
                        f"FAILED_pos={h_mi['failed_pos']})"
                    )
                var = sys_data["variance"]["variability"]
                if var is not None:
                    lines.append(
                        f"- Run variance ({sys_data['variance']['runs']} runs): "
                        f"precision mean={_fmt_pct(var['precision']['mean'])} "
                        f"std={_fmt_pct(var['precision']['std'])} | "
                        f"e2e recall mean={_fmt_pct(var['recall_e2e']['mean'])} "
                        f"std={_fmt_pct(var['recall_e2e']['std'])} | "
                        f"unanimous={var['cases_unanimous']}/{var['cases_total']} "
                        f"(flipped: {var['flipped_cases']})"
                    )
    lines.append("")
    return "\n".join(lines)


def write_report_files(
    run: BenchmarkRun,
    output_dir: Path,
    prefix: str = "report",
) -> tuple[Path, Path]:
    """Write JSON run record, structured report JSON, and Markdown scorecard."""
    output_dir.mkdir(parents=True, exist_ok=True)
    run_path = output_dir / f"{prefix}_run.json"
    run_path.write_text(
        json.dumps(run.model_dump(mode="json"), indent=2, sort_keys=True),
        encoding="utf-8",
    )
    report = build_report_data(run)
    md_path = output_dir / f"{prefix}.md"
    md_path.write_text(render_markdown_report(report), encoding="utf-8")
    return run_path, md_path
