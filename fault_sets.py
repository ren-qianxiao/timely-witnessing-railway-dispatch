"""Historical time bounds under overlapping fail-prone sets."""

from collections.abc import Iterable
from itertools import combinations
from math import inf


def maximal_faults(faults: Iterable[int]) -> tuple[int, ...]:
    """Discard fault sets contained in a larger admissible set."""
    masks = set(faults)
    if not masks or min(masks) < 0:
        raise ValueError("a non-empty family of nonnegative fault masks is required")
    return tuple(sorted(mask for mask in masks
                        if not any(mask != other and mask & other == mask for other in masks)))


def historical_bound(observations: Iterable[tuple[int, float]], faults: Iterable[int]) -> float:
    """Worst-case earliest bound. A proof tuple is (dependencies, time upper bound)."""
    proofs = tuple(observations)
    return max(min((upper for deps, upper in proofs if not deps & fault), default=inf)
               for fault in maximal_faults(faults))


class Coverage:
    """Bitsets of records certifiable for every specified fault set."""

    def __init__(self, timely: tuple[int, ...], deps: tuple[int, ...], faults: Iterable[int]):
        family = maximal_faults(faults)
        self.rows = tuple(tuple(bits if not dep & fault else 0
                                for bits, dep in zip(timely, deps, strict=True))
                          for fault in family)

    def mask(self, selection: tuple[int, ...]) -> int:
        result = -1
        for row in self.rows:
            surviving = 0
            for index in selection:
                surviving |= row[index]
            result &= surviving
            if not result:
                break
        return result


def disjoint_mask(timely: tuple[int, ...], deps: tuple[int, ...],
                  selection: tuple[int, ...]) -> int:
    """Baseline for at most one failed component: trusted source or disjoint pair."""
    result = 0
    for index in selection:
        if not deps[index]:
            result |= timely[index]
    for left, right in combinations(selection, 2):
        if not deps[left] & deps[right]:
            result |= timely[left] & timely[right]
    return result


def count_mask(timely: tuple[int, ...], deps: tuple[int, ...],
               selection: tuple[int, ...]) -> int:
    """Ablation that treats endpoints as independent even if dependencies overlap."""
    result = 0
    seen = 0
    for index in selection:
        if not deps[index]:
            result |= timely[index]
            continue
        result |= timely[index] & seen
        seen |= timely[index]
    return result
