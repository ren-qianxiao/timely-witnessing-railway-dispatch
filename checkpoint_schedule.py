"""Compare causal checkpoint schedulers on shared, partially observed contacts."""

import argparse
from dataclasses import asdict, dataclass
from functools import lru_cache
from itertools import combinations, product
import json
from math import prod
from pathlib import Path
import random
from statistics import mean, stdev

from fault_sets import maximal_faults


DEPS = (0b011, 0b110, 0b101, 0b1000, 0b10000, 0)
FAULTS = maximal_faults((1, 2, 4, 8, 16))
PROB = (8, 8, 7, 7, 6, 9)
SURVIVORS = tuple(sum(1 << j for j, dep in enumerate(DEPS) if not dep & fault)
                  for fault in FAULTS)
METHODS = ("cyclic", "oldest", "reliable", "myopic", "failure_rank")
BUDGETS = (1, 2, 3)
REPLICATES = 24
T95 = 2.06865761


@dataclass(frozen=True)
class Profile:
    name: str
    contact: tuple[float, ...]
    regional_down: float
    blocked_success: float = .30
    persistence: float = .52
    hidden_local_success: float = .90


PROFILES = (
    Profile("reference", (.73, .69, .65, .55, .48, .12), .14),
    Profile("overlap_dominant", (.84, .78, .74, .21, .17, .04), .18),
    Profile("common_outages", (.74, .71, .69, .50, .46, .08), .48, persistence=.75),
    Profile("independent_alternatives", (.42, .42, .42, .77, .75, .13), .16),
    Profile("local_tsa_available", (.73, .69, .65, .55, .48, .80), .14),
    Profile("misestimated_local_path", (.73, .69, .65, .55, .48, .73), .14,
            hidden_local_success=.32),
)


@dataclass(frozen=True)
class Slot:
    prefix: int
    visible: int
    delivered: int


def traces(profile: Profile, seed: int, length: int) -> tuple[Slot, ...]:
    rng = random.Random(seed)
    state = [False] * len(DEPS)
    region = False
    prefix = 0
    output = []
    for _ in range(length):
        arrival = rng.random()
        prefix += 0 if arrival < .15 else (7 if arrival > .90 else 2)
        if rng.random() >= profile.persistence:
            region = rng.random() < profile.regional_down
        shadow = rng.random() < .15
        visible = delivered = 0
        for i, chance in enumerate(profile.contact):
            if rng.random() >= profile.persistence:
                state[i] = rng.random() < chance
            p = profile.hidden_local_success if i == 5 else PROB[i] / 10
            if shadow and i < 3:
                p *= profile.blocked_success
            success = rng.random() < p
            if state[i] and (not region or i >= 3):
                visible |= 1 << i
                if success:
                    delivered |= 1 << i
        output.append(Slot(prefix, visible, delivered))
    return tuple(output)


def frontier_by_fault(frontiers: tuple[int, ...]) -> tuple[int, ...]:
    return tuple(max((value for i, value in enumerate(frontiers) if alive & (1 << i)),
                     default=0) for alive in SURVIVORS)


@lru_cache
def actions(visible: int, budget: int) -> tuple[tuple[int, ...], ...]:
    reachable = [i for i in range(len(DEPS)) if visible & (1 << i)]
    return tuple(combinations(reachable, min(budget, len(reachable))))


@lru_cache
def outcomes(plan: tuple[int, ...]) -> tuple[tuple[int, int], ...]:
    """Integer weights for the scheduler's nominal independent model."""
    result = []
    for flags in product((False, True), repeat=len(plan)):
        weight, mask = 1, 0
        for i, success in zip(plan, flags, strict=True):
            weight *= PROB[i] if success else 10 - PROB[i]
            if success:
                mask |= 1 << i
        result.append((mask, weight))
    return tuple(result)


def choose(policy: str, visible: int, frontiers: tuple[int, ...], prefix: int,
           budget: int, index: int) -> tuple[int, ...]:
    available = actions(visible, budget)
    if policy == "cyclic":
        return min(available, key=lambda plan: sorted((i - index * budget) % len(DEPS) for i in plan))
    freshness = tuple(prefix - value for value in frontiers)
    if policy == "oldest":
        return max(available, key=lambda plan: (sum(freshness[i] for i in plan),
                                                sum(PROB[i] for i in plan)))
    if policy == "reliable":
        return max(available, key=lambda plan: (sum(PROB[i] for i in plan),
                                                sum(freshness[i] for i in plan)))
    if policy not in ("myopic", "failure_rank"):
        raise ValueError(f"unknown policy: {policy}")
    before = frontier_by_fault(frontiers)
    ranks_by_mask = {}

    def score(plan):
        ranks = [0] * len(FAULTS)
        for success, weight in outcomes(plan):
            if success not in ranks_by_mask:
                levels = [prefix if alive & success else old
                          for alive, old in zip(SURVIVORS, before, strict=True)]
                ranks_by_mask[success] = sorted(levels)
            ordered = ranks_by_mask[success]
            for j in range(len(ranks)):
                ranks[j] += weight * ordered[j]
        age_gain = sum(freshness[i] * PROB[i] for i in plan)
        return ((*ranks, age_gain) if policy == "failure_rank" else (ranks[0], age_gain))

    return max(available, key=score)


def advance(frontiers: tuple[int, ...], plan: tuple[int, ...], slot: Slot) -> tuple[int, ...]:
    successful = sum(1 << i for i in plan) & slot.delivered
    return tuple(slot.prefix if successful & (1 << i) else value
                 for i, value in enumerate(frontiers))


def reach_probability(plan: tuple[int, ...], deficits: tuple[int, ...],
                      floors: tuple[float, ...] | None = None) -> float:
    """Probability that the current attempts cover all remaining fault scenarios."""
    if floors is not None:
        return sum(prod(floors[i] if mask & (1 << i) else 1 - floors[i] for i in plan)
                   for mask, _ in outcomes(plan) if all(mask & alive for alive in deficits))
    return sum(weight for delivered, weight in outcomes(plan)
               if all(delivered & alive for alive in deficits)) / 10**len(plan)


@lru_cache
def lower_probability(plan: tuple[int, ...], deficits: tuple[int, ...],
                      floors: tuple[float, ...]) -> float:
    """Sharp lower bound over arbitrary joint outcomes with given marginal floors."""
    from scipy.optimize import linprog

    if not deficits:
        return 1.0
    masks = [mask for mask, _ in outcomes(plan)]
    target = [int(all(mask & alive for alive in deficits)) for mask in masks]
    if not any(target):
        return 0.0
    marginals = [[-int(bool(mask & (1 << i))) for mask in masks] for i in plan]
    answer = linprog(target, A_ub=marginals, b_ub=[-floors[i] for i in plan],
                     A_eq=[[1] * len(masks)], b_eq=[1], bounds=(0, None), method="highs")
    if not answer.success:
        raise RuntimeError(answer.message)
    return min(1.0, max(0.0, float(answer.fun)))


def selective(visible: int, frontiers: tuple[int, ...], prefix: int, budget: int,
              target: int, confidence: float,
              floors: tuple[float, ...] | None = None, robust: bool = False) -> tuple[int, ...]:
    deficits = deficit_masks(frontiers, target)
    if not deficits:
        return ()
    all_plans = tuple(dict.fromkeys(plan for size in range(1, budget + 1)
                                   for plan in actions(visible, size)))
    if robust and floors is not None:
        scored = [(plan, lower_probability(plan, deficits, floors)) for plan in all_plans]
    else:
        scored = [(plan, reach_probability(plan, deficits, floors)) for plan in all_plans]
    qualified = [item for item in scored if item[1] >= confidence]
    if qualified:
        return min(qualified, key=lambda item: (len(item[0]), -item[1], item[0]))[0]
    if any(probability for _, probability in scored):
        return max(scored, key=lambda item: (item[1], -len(item[0]), item[0]))[0]
    return choose("failure_rank", visible, frontiers, prefix, budget, 0)


def deficit_masks(frontiers: tuple[int, ...], target: int) -> tuple[int, ...]:
    return tuple(alive for alive, level in zip(SURVIVORS, frontier_by_fault(frontiers), strict=True)
                 if level < target)


def replay(policy: str, slots: tuple[Slot, ...], budget: int, age: int = 3,
           floors: tuple[float, ...] | None = None, *,
           certified_after_slot: list[int] | None = None,
           planning_targets: tuple[int, ...] | None = None) -> dict:
    if planning_targets is not None and len(planning_targets) != len(slots):
        raise ValueError("Each slot requires one planning target")
    frontiers = (0,) * len(DEPS)
    certified = possible = attempts = aged_records = covered_aged_records = 0
    due_records = covered_due = previous_target = 0
    high_confidence = high_confidence_met = 0
    lags = []
    estimates = [p / 10 for p in PROB]
    for index, slot in enumerate(slots):
        # A cutoff at this boundary excludes attestations made in the current slot.
        prefix = slots[index - 1].prefix if index else 0
        frontier = min(frontier_by_fault(frontiers))
        certified += frontier
        possible += prefix
        lags.append(prefix - frontier)
        target = slots[index - age].prefix if index >= age else 0
        aged_records += target
        covered_aged_records += min(frontier, target)
        due_records += target - previous_target
        covered_due += max(0, min(frontier, target) - previous_target)
        previous_target = target
        next_target = slots[index + 1 - age].prefix if index + 1 >= age else 0
        if planning_targets is not None:
            next_target = planning_targets[index]
        if slot.prefix:
            # Current probe flags are visible, but current delivery outcomes are not.
            if policy in ("selective", "calibrated_independent", "dependence_robust", "adaptive"):
                robust = policy == "dependence_robust"
                declared = (tuple(estimates) if policy == "adaptive" else
                            (floors if policy != "selective" else None))
                plan = selective(slot.visible, frontiers, slot.prefix, budget, next_target, .88,
                                 declared, robust=robust)
                if frontier < next_target and plan:
                    deficits = deficit_masks(frontiers, next_target)
                    score = (lower_probability(plan, deficits, declared)
                             if robust and declared is not None
                             else reach_probability(plan, deficits, declared))
                    if score >= .88:
                        high_confidence += 1
                        if min(frontier_by_fault(advance(frontiers, plan, slot))) >= next_target:
                            high_confidence_met += 1
            elif policy == "triggered_myopic":
                plan = (choose("myopic", slot.visible, frontiers, slot.prefix, budget, index)
                        if frontier < next_target else ())
            elif policy == "periodic_myopic":
                plan = (choose("myopic", slot.visible, frontiers, slot.prefix, budget, index)
                        if index % age == 0 else ())
            else:
                plan = choose(policy, slot.visible, frontiers, slot.prefix, budget, index)
            attempts += len(plan)
            frontiers = advance(frontiers, plan, slot)
            if policy == "adaptive":
                for i in plan:
                    estimates[i] = .85 * estimates[i] + .15 * bool(slot.delivered & (1 << i))
        if certified_after_slot is not None:
            certified_after_slot.append(min(frontier_by_fault(frontiers)))
    return {"area_covered": certified, "area_possible": possible, "attempts": attempts,
            "aged_records": aged_records, "covered_aged_records": covered_aged_records,
            "due_records": due_records, "covered_due": covered_due,
            "high_confidence": high_confidence, "high_confidence_met": high_confidence_met,
            "maximum_lag": max(lags, default=0), "final_certified": min(frontier_by_fault(frontiers))}


def interval(values: list[float]) -> dict:
    return {"mean": mean(values), "ci95_half_width": T95 * stdev(values) / len(values)**.5}


def run(seed_offset: int) -> dict:
    cases = []
    for profile in PROFILES:
        inputs = tuple(traces(profile, 601108 + seed_offset + seed, 112) for seed in range(REPLICATES))
        for budget in BUDGETS:
            rows = [{policy: replay(policy, slots, budget) for policy in METHODS} for slots in inputs]
            for row in rows:
                if len({item["attempts"] for item in row.values()}) != 1:
                    raise AssertionError("strategies used different numbers of attempts")
            ratios = {policy: [row[policy]["area_covered"] / row[policy]["area_possible"]
                               for row in rows] for policy in METHODS}
            cases.append({"profile": asdict(profile), "budget": budget,
                          "ratios": {name: interval(values) for name, values in ratios.items()},
                          "paired_failure_rank": {
                              name: interval([p - q for p, q in
                                              zip(ratios["failure_rank"], values, strict=True)])
                              for name, values in ratios.items() if name != "failure_rank"},
                          "replicates": rows})
    return {"seed_offset": seed_offset, "replicates": REPLICATES, "slots": 112, "results": cases}


def run_selective(seed_offset: int, include_adaptive: bool = False) -> dict:
    cases = []
    policies = ("myopic", "periodic_myopic", "triggered_myopic", "selective",
                "calibrated_independent", "dependence_robust")
    if include_adaptive:
        policies += ("adaptive",)
    for profile in PROFILES:
        inputs = tuple(traces(profile, 601108 + seed_offset + seed, 112) for seed in range(REPLICATES))
        # A synthetic calibration assumption. Peer floors account for the common loss shock.
        floors = (*[round(p * (.85 + .15 * profile.blocked_success), 5) / 10
                    for p in PROB[:3]], PROB[3] / 10, PROB[4] / 10, profile.hidden_local_success)
        for age, budget in product((2, 3, 5), (2, 3)):
            rows = [{policy: replay(policy, slots, budget, age, floors) for policy in policies}
                    for slots in inputs]
            by_method = {
                policy: {
                    "attempts": interval([row[policy]["attempts"] for row in rows]),
                    "area_coverage": interval([row[policy]["area_covered"] / row[policy]["area_possible"]
                                               for row in rows]),
                    "aged_coverage": interval([row[policy]["covered_aged_records"] / row[policy]["aged_records"]
                                               for row in rows]),
                    "on_time": interval([row[policy]["covered_due"] / row[policy]["due_records"]
                                         for row in rows]),
                    "high_confidence": sum(row[policy]["high_confidence"] for row in rows),
                    "high_confidence_met": sum(row[policy]["high_confidence_met"] for row in rows),
                } for policy in policies
            }
            paired = {
                method: {
                    "attempt_reduction": interval([1 - row["selective"]["attempts"] /
                                                   row[method]["attempts"] for row in rows]),
                    "area_delta": interval([(row["selective"]["area_covered"] -
                                             row[method]["area_covered"]) /
                                            row[method]["area_possible"] for row in rows]),
                    "aged_delta": interval([(row["selective"]["covered_aged_records"] -
                                             row[method]["covered_aged_records"]) /
                                            row[method]["aged_records"] for row in rows]),
                    "on_time_delta": interval([(row["selective"]["covered_due"] -
                                               row[method]["covered_due"]) /
                                              row[method]["due_records"] for row in rows]),
                } for method in policies if method != "selective"
            }
            cases.append({"profile": asdict(profile), "age": age, "budget": budget,
                          "marginal_floors": floors, "summary": by_method,
                          "paired_selective": paired, "replicates": rows})
    return {"seed_offset": seed_offset, "replicates": REPLICATES, "slots": 112, "results": cases}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed-offset", type=int, default=0)
    parser.add_argument("--selective", action="store_true")
    parser.add_argument("--include-adaptive", action="store_true")
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("checkpoint_results.json"))
    args = parser.parse_args()
    if args.include_adaptive and not args.selective:
        parser.error("--include-adaptive requires --selective")
    result = run_selective(args.seed_offset, args.include_adaptive) if args.selective else run(args.seed_offset)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    settings = "2 budgets and 3 ages" if args.selective else f"{len(BUDGETS)} budgets"
    print(f"{len(PROFILES)} profiles, {settings}, {REPLICATES} paired traces")


if __name__ == "__main__":
    main()
