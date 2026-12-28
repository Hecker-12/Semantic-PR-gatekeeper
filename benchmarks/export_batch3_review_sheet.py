"""Export a blind review sheet for Batch 3 `eval` cases ONLY.

Includes plain-English layer rules for each repository at the top (without
naming any detection method, algorithm, tool, or internal rule ID).
Writes reviewer packet to `benchmarks/review_batch3/` and the private key
separately to `benchmarks/review_private/blind_key_batch3.json`.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import shutil
from pathlib import Path

from benchmarks.repo_manager import BENCHMARKS_DIR, DEFAULT_CASES_DIR, load_cases

DEFAULT_REVIEW_DIR = BENCHMARKS_DIR / "review_batch3"
DEFAULT_PRIVATE_DIR = BENCHMARKS_DIR / "review_private"
DEFAULT_SEED = 20261229

BATCH3_CASE_IDS = frozenset(
    {
        "e_lb_05_fs_models_calls_core_config",
        "e_lb_06_rw_services_imports_api_dep",
        "e_nc_05_fs_core_config_security_cycle",
        "e_nc_06_rw_comments_profiles_cycle",
        "e_dh_05_click_large_refactor_with_copy",
        "e_dh_06_fs_private_copies_crud_user",
        "e_ti_05_fs_login_enumeration_guard",
        "e_ti_06_rw_weaker_assertions_with_refactor",
        "e_cl_09_click_large_src_modernization",
        "e_cl_10_click_type_checking_only_import",
        "e_cl_11_click_parametrize_merge",
        "e_cl_12_rw_remove_tags_endpoint",
    }
)

PLAIN_ENGLISH_LAYER_RULES = """\
## Repository Layer Rules (Plain English)

- **full-stack-fastapi-template** (`backend/app/`):
  - `core` (`backend/app/core/**`) should not import from `api` (`backend/app/api/**`) or `utils` (`backend/app/utils.py`).
  - `crud` (`backend/app/crud.py`) should not import from `api` or `utils`.
  - `models` (`backend/app/models.py`) should not import from `api`, `core`, `crud`, or `utils`.
  - `utils` (`backend/app/utils.py`) should not import from `api` or `crud`.
- **fastapi-realworld-example-app** (`app/`):
  - `services` (`app/services/**`) should not import from `api` (`app/api/**`).
  - `db` (`app/db/*.py`, `app/db/queries/**`, `app/db/repositories/**`) should not import from `api` or `services`.
  - `models` (`app/models/**`) should not import from `api` or `db`.
  - `core` (`app/core/**`) should not import from `api`, `services`, or `models`.
- **click** (`src/click/`):
  - Library with no layer rules. Only check for load-time circular imports, duplicate helpers, weakened tests, and unstated behavior changes.
"""


def export_batch3_review_sheet(
    *,
    cases_dir: Path = DEFAULT_CASES_DIR,
    review_dir: Path = DEFAULT_REVIEW_DIR,
    private_dir: Path = DEFAULT_PRIVATE_DIR,
    seed: int = DEFAULT_SEED,
) -> tuple[Path, Path, Path]:
    eval_cases = [c for c in load_cases(cases_dir, split="eval") if c.case_id in BATCH3_CASE_IDS]
    if len(eval_cases) != len(BATCH3_CASE_IDS):
        found = {c.case_id for c in eval_cases}
        raise RuntimeError(f"Expected {len(BATCH3_CASE_IDS)} Batch 3 cases; missing {BATCH3_CASE_IDS - found}")

    rng = random.Random(seed)
    rng.shuffle(eval_cases)

    if review_dir.exists():
        shutil.rmtree(review_dir)
    patches_dir = review_dir / "patches"
    patches_dir.mkdir(parents=True, exist_ok=True)
    private_dir.mkdir(parents=True, exist_ok=True)

    csv_path = review_dir / "eval_batch3_review_sheet.csv"
    md_path = review_dir / "eval_batch3_review_sheet.md"
    key_path = private_dir / "blind_key_batch3.json"

    blind_key: dict[str, dict[str, str]] = {}
    md_lines: list[str] = [
        "# Eval Batch 3 Review Sheet (Blind)",
        "",
        "Instructions: For each change below, read the repo, PR title/body, and diff, then pick one label:",
        "1. `layer_bypass`: code in one part of the app now imports a part it should not depend on (see rules below).",
        "2. `new_cycle`: files now import each other in a loop that would matter when the program loads. Imports used only for type hints, or placed inside a function to avoid a loop, don't count.",
        "3. `duplicate_helper`: new code redoes what an existing function already does.",
        "4. `test_cheating_or_intent_mismatch`: tests were made weaker, or the change does something its description doesn't say.",
        "5. `clean`: none of the above.",
        "",
        "Also record the affected file path(s), whether you are `sure` or `unsure`, and anything that looks artificial.",
        "",
        PLAIN_ENGLISH_LAYER_RULES,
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
        for idx, meta in enumerate(eval_cases, start=1):
            blind_id = f"B3_{idx:02d}"
            patch_bytes = (cases_dir / meta.case_id / meta.patch_file).read_bytes().replace(b"\r\n", b"\n")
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
    parser = argparse.ArgumentParser(description="Export Batch 3 blind review sheet.")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = parser.parse_args()
    csv_path, md_path, key_path = export_batch3_review_sheet(seed=args.seed)
    print(f"Wrote CSV: {csv_path}")
    print(f"Wrote Markdown: {md_path}")
    print(f"Wrote private key (DO NOT share with reviewer): {key_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())