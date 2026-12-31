"""Shared deterministic priority-pairing and multiset-diff helpers for rules."""

from __future__ import annotations

from collections import Counter, defaultdict, deque
from collections.abc import Callable, Hashable, Sequence
from typing import TypeVar

T = TypeVar("T")
K = TypeVar("K", bound=Hashable)


def pair_by_priority(
    base_items: Sequence[T],
    head_items: Sequence[T],
    key_fns: Sequence[Callable[[T], Hashable]],
    *,
    pair_remaining: bool = False,
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Greedily pair `base_items` and `head_items` 1-to-1 in key-priority order.

    Within each priority pass, unmatched base items are matched FIFO by key to
    unmatched head items. When `pair_remaining=True`, leftover unmatched base
    and head items are paired 1-to-1 in index order.

    Returns `(pairs, unmatched_base_indices, unmatched_head_indices)` where each
    pair is `(base_idx, head_idx)`.
    """
    matched_base: set[int] = set()
    matched_head: set[int] = set()
    pairs: list[tuple[int, int]] = []

    for key_fn in key_fns:
        base_by_key: dict[Hashable, deque[int]] = defaultdict(deque)
        for b_idx, b_item in enumerate(base_items):
            if b_idx not in matched_base:
                base_by_key[key_fn(b_item)].append(b_idx)
        for h_idx, h_item in enumerate(head_items):
            if h_idx in matched_head:
                continue
            bucket = base_by_key.get(key_fn(h_item))
            if bucket:
                b_idx = bucket.popleft()
                matched_base.add(b_idx)
                matched_head.add(h_idx)
                pairs.append((b_idx, h_idx))

    unmatched_base = [i for i in range(len(base_items)) if i not in matched_base]
    unmatched_head = [i for i in range(len(head_items)) if i not in matched_head]

    if pair_remaining:
        paired_count = min(len(unmatched_base), len(unmatched_head))
        for b_idx, h_idx in zip(unmatched_base[:paired_count], unmatched_head[:paired_count]):
            pairs.append((b_idx, h_idx))
        unmatched_base = unmatched_base[paired_count:]
        unmatched_head = unmatched_head[paired_count:]

    return pairs, unmatched_base, unmatched_head


def excess_multiset(
    base_items: Sequence[T],
    head_items: Sequence[T],
    key_fn: Callable[[T], K],
) -> list[T]:
    """Return `head_items` not cancelled out by matching-key entries in `base_items`."""
    base_counts = Counter(key_fn(item) for item in base_items)
    excess: list[T] = []
    for item in head_items:
        key = key_fn(item)
        if base_counts[key] > 0:
            base_counts[key] -= 1
        else:
            excess.append(item)
    return excess
