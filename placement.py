"""Paired held-out experiment for budgeted witness deployment."""

import argparse
from dataclasses import asdict, dataclass
from functools import partial
from itertools import combinations
import json
from pathlib import Path
import random
from statistics import mean, stdev

from fault_sets import Coverage, count_mask, disjoint_mask


@dataclass(frozen=True)
class Endpoint:
    name: str
    cost: int
    dependencies: int
    channel: int
    reach: float
    period: float
    clock_error: float


ENDPOINTS = (
    Endpoint("central_tsa", 0, 0, 0, .13, .5, .05),
    Endpoint("hardened_local_tsa", 4, 0, 1, .48, 1.2, .12),
    Endpoint("witness_ab", 1, 0b00011, 2, .86, 1.6, .25),
    Endpoint("witness_bc", 1, 0b00110, 3, .83, 1.8, .25),
    Endpoint("witness_ac", 1, 0b00101, 4, .79, 1.2, .30),
    Endpoint("witness_d", 2, 0b01000, 5, .69, 1.4, .28),
    Endpoint("witness_e", 2, 0b10000, 6, .62, 2.0, .25),
    Endpoint("witness_a_fast", 1, 0b00001, 2, .90, .9, .20),
    Endpoint("witness_a_backup", 1, 0b00001, 2, .89, 1.0, .20),
    Endpoint("witness_b_long", 1, 0b00010, 3, .76, 3.1, .30),
    Endpoint("witness_c_long", 1, 0b00100, 4, .72, 2.7, .30),
)
DEPS = tuple(endpoint.dependencies for endpoint in ENDPOINTS)
FAULTS = tuple(1 << index for index in range(5))
BUDGETS = (2, 3, 4, 5, 6)
REPLICATES = 24
TRAIN_SIZE, TEST_SIZE = 640, 1280
T95 = 2.06865761


@dataclass(frozen=True)
class World:
    name: str
    channel_shock: float = .13
    regional_shock: float = .10
    local_reach: float = .48
    uncertainty: float = 2.0
    clock_scale: float = 1.0
    overlap_window: float = 0.0
    train_on_reference: bool = False


WORLDS = (
    World("reference"),
    World("common_channel_loss", channel_shock=.33, regional_shock=.26),
    World("strong_local_tsa", local_reach=.95),
    World("wider_cutoff_uncertainty", uncertainty=5.0),
    World("wider_clock_bounds", clock_scale=3.0),
    World("overlap_windows_light", overlap_window=.15),
    World("overlap_windows_heavy", overlap_window=.55),
    World("overlap_as_distribution_shift", overlap_window=.55, train_on_reference=True),
    World("strong_local_as_distribution_shift", local_reach=.95, train_on_reference=True),
)


def observations(world: World, seed: int, samples: int) -> tuple[int, ...]:
    rng = random.Random(seed)
    masks = [0] * len(ENDPOINTS)
    for record in range(samples):
        slack = rng.uniform(0, 14) - world.uncertainty
        region_draw = rng.random()
        channel_draws = [rng.random() for _ in range(7)]
        overlap_only = rng.random() < world.overlap_window
        for index, endpoint in enumerate(ENDPOINTS):
            access, delay, offset = rng.random(), rng.random(), rng.random()
            reach = world.local_reach if index == 1 else endpoint.reach
            regional_down = endpoint.channel in (2, 3, 4) and region_draw < world.regional_shock
            channel_down = endpoint.channel > 1 and channel_draws[endpoint.channel] < world.channel_shock
            upper = delay * endpoint.period + 2 * endpoint.clock_error * world.clock_scale * offset
            eligible_path = not overlap_only or index in (0, 1, 2, 3, 4)
            if eligible_path and access < reach and not regional_down and not channel_down and upper < slack:
                masks[index] |= 1 << record
    return tuple(masks)


def feasible_plans(budget: int) -> tuple[tuple[int, ...], ...]:
    options = range(1, len(ENDPOINTS))
    return tuple((0, *items) for size in range(len(ENDPOINTS))
                 for items in combinations(options, size)
                 if sum(ENDPOINTS[index].cost for index in items) <= budget)


def select_exact(plans, objective):
    return max(plans, key=lambda plan: (objective(plan).bit_count(),
                                        -sum(ENDPOINTS[i].cost for i in plan),
                                        tuple(-index for index in plan)))


def marginal_select(plans, timely):
    """Rank by sum of per-endpoint training coverage, ignoring joint availability."""
    counts = [bits.bit_count() for bits in timely]
    return max(plans, key=lambda plan: (sum(counts[i] for i in plan),
                                        -sum(ENDPOINTS[i].cost for i in plan),
                                        tuple(-index for index in plan)))


def greedy_select(plans, objective, timely):
    """One-at-a-time gain, singleton reachability breaks plateaus."""
    selection = (0,)
    options = set(plans)
    while True:
        neighbors = [plan for plan in options if len(plan) == len(selection) + 1
                     and set(selection).issubset(plan)]
        if not neighbors:
            return selection
        selection = max(neighbors, key=lambda plan: (
            objective(plan).bit_count(),
            sum(timely[i].bit_count() for i in plan),
            -sum(ENDPOINTS[i].cost for i in plan),
            tuple(-index for index in plan),
        ))


def stats(values):
    return {"mean": mean(values), "ci95_half_width": T95 * stdev(values) / REPLICATES**.5}


def run(world: World, seed_offset: int) -> dict:
    trials = {budget: [] for budget in BUDGETS}
    feasible = {budget: feasible_plans(budget) for budget in BUDGETS}
    for replicate in range(REPLICATES):
        train_profile = WORLDS[0] if world.train_on_reference else world
        train = observations(train_profile, 20261210 + seed_offset + replicate, TRAIN_SIZE)
        test = observations(world, 910010 + seed_offset + replicate, TEST_SIZE)
        robust_train = Coverage(train, DEPS, FAULTS).mask
        robust_test = Coverage(test, DEPS, FAULTS).mask
        pair_train = partial(disjoint_mask, train, DEPS)
        pair_test = partial(disjoint_mask, test, DEPS)
        naive_train = partial(count_mask, train, DEPS)
        naive_test = partial(count_mask, test, DEPS)
        for budget, plans in feasible.items():
            trusted = (0, 1) if budget >= ENDPOINTS[1].cost else (0,)
            selected = {
                "trusted_tsa": (trusted, robust_test),
                "marginal": (marginal_select(plans, train), robust_test),
                "stepwise": (greedy_select(plans, robust_train, train), robust_test),
                "disjoint_pair": (select_exact(plans, pair_train), pair_test),
                "endpoint_count": (select_exact(plans, naive_train), naive_test),
                "fault_sets": (select_exact(plans, robust_train), robust_test),
            }
            if budget >= 3:
                triangle = (0, 2, 3, 4)
                selected["fixed_overlap_fault_sets"] = (triangle, robust_test)
                selected["fixed_overlap_disjoint_pair"] = (triangle, pair_test)
            row = {}
            for method, (plan, evaluate) in selected.items():
                accepts = evaluate(plan)
                row[method] = {
                    "selection": [ENDPOINTS[index].name for index in plan],
                    "accepted": accepts.bit_count(),
                    "guaranteed": (accepts & robust_test(plan)).bit_count(),
                }
            trials[budget].append(row)
    return {
        "world": asdict(world),
        "budgets": {
            budget: {
                "feasible_plans": len(feasible[budget]),
                "summary": {
                    method: {
                        metric: stats([trial[method][metric] / TEST_SIZE for trial in rows])
                        for metric in ("accepted", "guaranteed")
                    }
                    for method in rows[0]
                },
                "paired_vs_disjoint": stats([(trial["fault_sets"]["accepted"]
                                             - trial["disjoint_pair"]["accepted"]) / TEST_SIZE
                                            for trial in rows]),
                "counts_by_replicate": rows,
            }
            for budget, rows in trials.items()
        }
    }


def run_portfolio(seed_offset: int) -> dict:
    """Choose each plan before the actual exposure profile is known."""
    profiles = WORLDS[:7]
    feasible = {budget: feasible_plans(budget) for budget in BUDGETS}
    trials = {budget: [] for budget in BUDGETS}
    for replicate in range(REPLICATES):
        train = [Coverage(observations(profile, 20261210 + seed_offset + replicate, TRAIN_SIZE),
                          DEPS, FAULTS).mask for profile in profiles]
        test = [Coverage(observations(profile, 910010 + seed_offset + replicate, TEST_SIZE),
                         DEPS, FAULTS).mask for profile in profiles]
        for budget, plans in feasible.items():
            counts = {plan: [cover(plan).bit_count() for cover in train] for plan in plans}
            ideal = tuple(map(max, zip(*counts.values())))
            score = {
                "reference": lambda values: values[0],
                "pooled": sum,
                "maximin": min,
                "minimax_regret": lambda values: -max(target - value for target, value
                                                     in zip(ideal, values, strict=True)),
            }
            chosen = {}
            for method, measure in score.items():
                chosen[method] = max(plans, key=lambda plan: (
                    measure(counts[plan]), sum(counts[plan]),
                    -sum(ENDPOINTS[i].cost for i in plan), tuple(-i for i in plan)))
            # Profile-specific plans are a design-information comparator, fitted on train only.
            profile_plans = [select_exact(plans, cover) for cover in train]
            trial = {
                "profile_specific": {"accepted": [check(plan).bit_count()
                                                  for check, plan in zip(test, profile_plans)]}
            }
            for method, plan in chosen.items():
                trial[method] = {"selection": [ENDPOINTS[i].name for i in plan],
                                 "accepted": [check(plan).bit_count() for check in test]}
            trials[budget].append(trial)
    return {
        "profile_order": [profile.name for profile in profiles],
        "budgets": {
            budget: {
                "summary": {
                    method: {
                        "average_coverage": stats([mean(row[method]["accepted"]) / TEST_SIZE
                                                   for row in rows]),
                        "worst_profile_coverage": stats([min(row[method]["accepted"]) / TEST_SIZE
                                                        for row in rows]),
                        "max_regret_vs_profile_specific": stats([
                            max(0, max(target - have for target, have in
                                      zip(row["profile_specific"]["accepted"], row[method]["accepted"],
                                          strict=True))) / TEST_SIZE for row in rows]),
                    }
                    for method in rows[0]
                },
                "counts_by_replicate": rows,
                "paired_worst_profile_gain": {
                    comparator: stats([(min(row["minimax_regret"]["accepted"])
                                        - min(row[comparator]["accepted"])) / TEST_SIZE
                                       for row in rows])
                    for comparator in ("reference", "pooled", "maximin")
                },
            }
            for budget, rows in trials.items()
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("placement_results.json"))
    parser.add_argument("--seed-offset", type=int, default=0)
    args = parser.parse_args()
    results = {"endpoint_catalog": [asdict(endpoint) for endpoint in ENDPOINTS],
               "faults": FAULTS, "train_size": TRAIN_SIZE, "test_size": TEST_SIZE,
               "replicates": REPLICATES, "seed_offset": args.seed_offset,
               "results": [run(world, args.seed_offset) for world in WORLDS],
               "portfolio": run_portfolio(args.seed_offset)}
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"{len(WORLDS)} exposure profiles, {len(BUDGETS)} budgets, {REPLICATES} paired repetitions")


if __name__ == "__main__":
    main()
