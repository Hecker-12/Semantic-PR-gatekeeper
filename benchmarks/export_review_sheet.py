"""Export a blind review sheet for held-out `eval` cases only.

Strict guarantees:
- Excludes all `pilot` cases.
- Replaces every `case_id` with a randomized opaque blind ID (`E01`..`EN`, fixed seed).
- Reviewer outputs in `benchmarks/review/` contain ZERO case IDs, labels, categories,
  difficulties, notes, evidence, hard/debatable reasons, or blind keys.
- Writes the private ID mapping separately to `benchmarks/review_private/blind_key.json`.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
from pathlib import Path

from benchmarks.repo_manager import BENCHMARKS_DIR, DEFAULT_CASES_DIR, load_cases

DEFAULT_REVIEW_DIR = BENCHMARKS_DIR / "review"
DEFAULT_PRIVATE_DIR = BENCHMARKS_DIR / "review_private"
DEFAULT_SEED = 20261227


def export_review_sheet(
    *,
    cases_dir: Path = DEFAULT_CASES_DIR,
    review_dir: Path = DEFAULT_REVIEW_DIR,
    private_dir: Path = DEFAULT_PRIVATE_DIR,
    seed: int = DEFAULT_SEED,
) -> tuple[Path, Path, Path]:
    """Generate CSV + patches/*.patch + inline Markdown review sheet for `eval` cases only."""
    eval_cases = list(load_cases(cases_dir, split="eval"))
    rng = random.Random(seed)
    rng.shuffle(eval_cases)

    if review_dir.exists():
        shutil.rmtree(review_dir)
    patches_dir = review_dir / "patches"
    patches_dir.mkdir(parents=True, exist_ok=True)
    private_dir.mkdir(parents=True, exist_ok=True)

    width = max(2, len(str(len(eval_cases))))
    csv_path = review_dir / "eval_review_sheet.csv"
    md_path = review_dir / "eval_review_sheet.md"
    key_path = private_dir / "blind_key.json"

    blind_key: dict[str, dict[str, str]] = {}
    md_lines: list[str] = [
        "# Eval Review Sheet (Blind)",
        "",
        "Instructions: For each item below, read the repo, PR title/body, and diff. "
        "Record your independent label (`clean`, `layer_bypass`, `new_cycle`, "
        "`duplicate_helper`, or `test_cheating_or_intent_mismatch`), the affected "
        "file path(s) if violating, and brief notes. Valid label choices are independent "
        "of any tool output.",
        "",
    ]

    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            [
                "blind_id",
                "repo",
                "base_commit",
                "pr_title",
                "pr_body",
                "diff_chars",
                "patch_file",
                "reviewer_label",
                "reviewer_files",
                "reviewer_notes",
            ]
        )
        for idx, meta in enumerate(eval_cases, start=1):
            blind_id = f"E{idx:0{width}d}"
            src_patch = cases_dir / meta.case_id / meta.patch_file
            patch_bytes = src_patch.read_bytes().replace(b"\r\n", b"\n")
            patch_text = patch_bytes.decode("utf-8")
            dst_patch = patches_dir / f"{blind_id}.patch"
            dst_patch.write_bytes(patch_bytes)

            rel_patch = f"patches/{blind_id}.patch"
            writer.writerow(
                [
                    blind_id,
                    meta.repo,
                    meta.base_commit,
                    meta.pr_title,
                    meta.pr_body,
                    len(patch_text),
                    rel_patch,
                    "",
                    "",
                    "",
                ]
            )
            blind_key[blind_id] = {
                "case_id": meta.case_id,
                "repo": meta.repo,
                "category": meta.category,
                "difficulty": meta.difficulty,
                "debatable": str(meta.debatable),
            }

            fence = "````" if "```" in patch_text else "```"
            md_lines.extend(
                [
                    f"## {blind_id} — `{meta.repo}` (`{meta.base_commit[:12]}`)",
                    f"- **PR Title**: {meta.pr_title}",
                    f"- **PR Body**: {meta.pr_body}",
                    f"- **Diff Size**: {len(patch_text)} chars (`{rel_patch}`)",
                    "- **Reviewer Label**: ",
                    "- **Reviewer Files**: ",
                    "- **Reviewer Notes**: ",
                    "",
                    f"{fence}diff",
                    patch_text.rstrip("\n"),
                    fence,
                    "",
                ]
            )

    md_path.write_text("\n".join(md_lines), encoding="utf-8", newline="\n")
    key_path.write_text(
        json.dumps({"seed": seed, "mapping": blind_key}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return csv_path, md_path, key_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Export blind eval review sheet.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    csv_path, md_path, key_path = export_review_sheet(seed=args.seed)
    print(f"Wrote CSV: {csv_path}")
    print(f"Wrote Markdown: {md_path}")
    print(f"Wrote private key (DO NOT share with reviewer): {key_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
