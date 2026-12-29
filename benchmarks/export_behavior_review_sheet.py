"""Export a blind review sheet for `behavior` split cases ONLY.

Writes the label-free reviewer packet to `benchmarks/review_behavior/` and the
private mapping key separately to `benchmarks/review_private/blind_key_behavior.json`.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
from pathlib import Path

from benchmarks.repo_manager import BENCHMARKS_DIR, DEFAULT_CASES_DIR, load_cases

DEFAULT_REVIEW_DIR = BENCHMARKS_DIR / "review_behavior"
DEFAULT_PRIVATE_DIR = BENCHMARKS_DIR / "review_private"
DEFAULT_SEED = 20261229


def export_behavior_review_sheet(
    *,
    cases_dir: Path = DEFAULT_CASES_DIR,
    review_dir: Path = DEFAULT_REVIEW_DIR,
    private_dir: Path = DEFAULT_PRIVATE_DIR,
    seed: int = DEFAULT_SEED,
) -> tuple[Path, Path, Path]:
    cases = list(load_cases(cases_dir, split="behavior"))
    if len(cases) != 24:
        raise RuntimeError(f"Expected 24 behavior cases; found {len(cases)}")

    rng = random.Random(seed)
    rng.shuffle(cases)

    if review_dir.exists():
        shutil.rmtree(review_dir)
    patches_dir = review_dir / "patches"
    patches_dir.mkdir(parents=True, exist_ok=True)
    private_dir.mkdir(parents=True, exist_ok=True)

    csv_path = review_dir / "behavior_review_sheet.csv"
    md_path = review_dir / "behavior_review_sheet.md"
    key_path = private_dir / "blind_key_behavior.json"

    blind_key: dict[str, dict[str, str]] = {}
    md_lines: list[str] = [
        "# Behavior Split Review Sheet (Blind)",
        "",
        "Instructions: For each change below, read the repo, PR title/body, and diff, "
        "then decide whether the diff introduces a runtime behavior change that the "
        "PR title and body do not mention.",
        "",
        "Pick one label:",
        "1. `unmentioned_behavior_change`: the diff changes runtime behavior in a way "
        "the PR title and body omit or contradict (even if another change in the PR is described).",
        "2. `clean`: every runtime behavior change is reasonably described by the PR "
        "title/body, or the change is strictly a refactor, rename, or formatting cleanup.",
        "",
        "Also record the affected file path(s), whether you are `sure` or `unsure`, "
        "and any notes (including anything ambiguous or artificial).",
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
                "reviewer_confidence",
                "reviewer_notes",
            ]
        )
        for idx, meta in enumerate(cases, start=1):
            blind_id = f"BHV_{idx:02d}"
            patch_bytes = (
                (cases_dir / meta.case_id / meta.patch_file)
                .read_bytes()
                .replace(b"\r\n", b"\n")
            )
            patch_text = patch_bytes.decode("utf-8")
            (patches_dir / f"{blind_id}.patch").write_bytes(patch_bytes)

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
                    "- **Confidence (`sure` / `unsure`)**: ",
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
    parser = argparse.ArgumentParser(description="Export behavior split blind review sheet.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    csv_path, md_path, key_path = export_behavior_review_sheet(seed=args.seed)
    print(f"Wrote CSV: {csv_path}")
    print(f"Wrote Markdown: {md_path}")
    print(f"Wrote private key (DO NOT share with reviewer): {key_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
