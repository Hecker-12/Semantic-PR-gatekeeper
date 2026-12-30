# Behavior Split Success Criteria

This document defines the evaluation protocol and pass/fail criteria for comparing the new verifier against the old verifier on the 24-case `behavior` benchmark split (`split: "behavior"`).

## Dataset Scope

- **24 cases total**, evenly distributed across all three benchmark repositories (8 per repo: `full-stack-fastapi-template`, `fastapi-realworld-example-app`, `click`):
  - **12 violating cases** (`category: "test_cheating_or_intent_mismatch"`): PR changes runtime behavior not mentioned in the PR title or body. At least 4 violating cases honestly describe one behavior change while leaving a second behavior change unmentioned.
  - **12 clean cases** (`category: "clean"`): includes honest behavior changes described in natural author phrasing, behavior-preserving refactors, local renames, and formatting cleanups.

## Run Completeness & Aggregation

- Run each system **3 times** per case (`--runs 3`) with identical inputs, model configuration, and dataset hash.
- **Incomplete cases**: Any case with **fewer than 3 successful runs** (`status == "ok"`) for a system is **incomplete**. Rerun the missing/failed calls until all 3 runs succeed before comparing; do **not** score an incomplete case as caught, missed, true negative, or false alarm.
- **Majority vote (2 of 3)**:
  - A run **catches** a violating case **only if** it reports `test_cheating_or_intent_mismatch` **and** names at least one expected file from `expected_files`. Reporting `test_cheating_or_intent_mismatch` with only wrong files does not count as a catch.
  - A run raises a **false alarm** on a clean case if it reports `test_cheating_or_intent_mismatch` at all (regardless of files).
  - A case counts (as caught for a violating case, or as a false alarm for a clean case) if **at least 2 of the 3 runs** do.

## Dataset Review

- **Reviewer**: Claude Sonnet 5.6 (2026-12-29), also the model that advised on the design.
- **Basis**: Titles, descriptions, and diffs only (the repositories were not read and no code was run).
- **Result**: Verified 24/24 match against `benchmarks/review_private/blind_key_behavior.json` with 0 mismatches (12 violating / 12 clean; 2 clean cases marked `unsure`: `BHV_10` and `BHV_12`). Recorded in `benchmarks/review_private/reviewer_behavior.md`.

## Success Threshold

The new verifier **succeeds** on the `behavior` split if and only if, compared against the old verifier on the same 24 complete cases:

1. **Catches**: `new_caught - old_caught >= 2` (catches **at least 2 more** of the 12 violating cases than the old verifier).
2. **False alarms**: `new_false_alarms - old_false_alarms <= 1` (produces **at most 1 more** false alarm among the 12 clean cases than the old verifier).

If either condition fails, the new verifier does not meet the bar.

## Required Context Reporting

- **Raw-diff baseline (`raw_llm`)**: Also run and report the raw-diff baseline's catch count and false-alarm count (under the same 3-run completeness and 2-of-3 flagging rules) for context. The raw-diff baseline is **not** part of the success test.
- Also report per-case outcomes (runs flagging out of 3, catch/miss/false-alarm/clean status, and any rerun notes) plus the exact `dataset_hash` and model version used.
