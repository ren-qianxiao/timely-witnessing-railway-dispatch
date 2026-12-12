"""Paired synthetic experiment for historical proof-of-existence decisions."""

from __future__ import annotations

import argparse
import json
import math
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from statistics import mean, stdev


SEEDS = tuple(range(20261210, 20261240))
SAMPLES_PER_CLASS = 400
POLICIES = (
    "hold_all",
    "reported_revocation",
    "tsa_lower_bound",
    "tsa_plus_trusted_local",
    "single_witness",
    "count_receipts",
    "two_domains_point_time",
    "two_domains_with_bounds",
    "oracle_cutoff",
)


@dataclass(frozen=True)
class Observation:
    """A validated existence statement for the exact signed record."""

    domain: int
    time: float
    error_bound: float

    @property
    def upper_time(self) -> float:
        return self.time + self.error_bound


@dataclass(frozen=True)
class Scenario:
    name: str
    outage_min: int = 30
    tsa_contact: float = 0.15
    witness_contact: float = 0.75
    contact_correlation: float = 0.0
    clock_error_min: float = 0.5
    compromise_margin_min: float = 2.0
    faulty_domains: int = 0
    faulty_reports: bool = True
    checkpoint_period_min: float = 2.0


def decisions(
    tsa: Observation,
    witnesses: tuple[Observation, ...],
    reported_revocation: float,
    lower_bound: float,
    true_compromise: float,
    trusted_local: Observation | None = None,
) -> tuple[bool, ...]:
    # Missing or late proof leads to defer, never to a finding of invalidity.
    bounded_tsa = tsa.upper_time < lower_bound
    timely_domain_ids = {
        proof.domain for proof in witnesses if proof.upper_time < lower_bound
    }
    point_domain_ids = {
        proof.domain for proof in witnesses if proof.time < lower_bound
    }
    oracle_domain_ids = {
        proof.domain for proof in witnesses if proof.upper_time < true_compromise
    }
    return (
        False,
        tsa.upper_time < reported_revocation,
        bounded_tsa,
        bounded_tsa or (trusted_local is not None and trusted_local.upper_time < lower_bound),
        bounded_tsa or bool(timely_domain_ids),
        bounded_tsa or sum(proof.upper_time < lower_bound for proof in witnesses) >= 2,
        tsa.time < lower_bound or len(point_domain_ids) >= 2,
        bounded_tsa or len(timely_domain_ids) >= 2,
        tsa.upper_time < true_compromise or len(oracle_domain_ids) >= 2,
    )


def make_trial(
    rng: random.Random, scenario: Scenario, pre_compromise: bool
) -> tuple[Observation, tuple[Observation, ...], float, float, float, Observation | None]:
    reconnect = float(scenario.outage_min)
    actual = reconnect / 2
    cutoff = actual - scenario.compromise_margin_min
    reported = actual + min(10.0, reconnect / 5)
    distance = rng.uniform(0.0, min(20.0, reconnect * 0.4))
    event = actual - distance if pre_compromise else actual + distance

    # Draw the full set of latent uniforms for every scenario to pair all sweeps.
    tsa_access, tsa_delay, shared_switch, shared_access = (rng.random() for _ in range(4))
    peer_draws = [tuple(rng.random() for _ in range(4)) for _ in range(3)]
    tsa_time = reconnect
    if tsa_access < scenario.tsa_contact:
        tsa_time = min(reconnect, event + 0.1 + 0.7 * tsa_delay)
    tsa = Observation(-1, tsa_time, 0.05)

    witnesses = []
    trusted_local = None
    for domain, (access, delay, clock_offset, second_delay) in enumerate(peer_draws):
        contact_draw = shared_access if shared_switch < scenario.contact_correlation else access
        if contact_draw >= scenario.witness_contact:
            continue
        error = scenario.clock_error_min
        observed = event + delay * scenario.checkpoint_period_min
        if observed >= reconnect:
            continue
        display_time = observed + (2.0 * clock_offset - 1.0) * error
        if domain == 0:
            # A counterfactual hardened service with the same contact and timing.
            trusted_local = Observation(-2, display_time, error)
        if domain < scenario.faulty_domains:
            # Abstract out-of-contract observations for the sensitivity analysis.
            if scenario.faulty_reports:
                witnesses.append(Observation(domain, 0.0, error))
                witnesses.append(Observation(domain, 0.1, error))
            continue
        witnesses.append(Observation(domain, display_time, error))
        if observed + second_delay < reconnect:
            witnesses.append(Observation(domain, display_time + second_delay, error))

    return tsa, tuple(witnesses), reported, cutoff, actual, trusted_local


def average_with_ci(values: list[float]) -> dict[str, float]:
    margin = 2.04523 * stdev(values) / math.sqrt(len(values))
    return {"mean": mean(values), "ci95_half_width": margin}


def run(scenario: Scenario) -> dict:
    per_seed = []
    for seed in SEEDS:
        rng = random.Random(seed)
        accepted_pre = [0] * len(POLICIES)
        accepted_post = [0] * len(POLICIES)
        for pre_compromise, counts in ((True, accepted_pre), (False, accepted_post)):
            for _ in range(SAMPLES_PER_CLASS):
                trial = make_trial(rng, scenario, pre_compromise)
                for index, accepted in enumerate(decisions(*trial)):
                    counts[index] += accepted
        per_seed.append(
            {"seed": seed, "pre": dict(zip(POLICIES, accepted_pre)),
             "post": dict(zip(POLICIES, accepted_post))}
        )

    summary = {}
    for policy in POLICIES:
        pre_rates = [seed["pre"][policy] / SAMPLES_PER_CLASS for seed in per_seed]
        post_rates = [seed["post"][policy] / SAMPLES_PER_CLASS for seed in per_seed]
        summary[policy] = {
            "pre_retention": average_with_ci(pre_rates),
            "post_false_acceptance": average_with_ci(post_rates),
            "deferred_balanced_mix": average_with_ci(
                [1 - (pre + post) / 2 for pre, post in zip(pre_rates, post_rates)]
            ),
            "post_accepted_count": sum(seed["post"][policy] for seed in per_seed),
        }
    paired_gain = [
        (seed["pre"]["two_domains_with_bounds"] - seed["pre"]["tsa_lower_bound"])
        / SAMPLES_PER_CLASS
        for seed in per_seed
    ]
    return {
        "scenario": asdict(scenario),
        "summary": summary,
        "paired_retention_gain_vs_tsa": average_with_ci(paired_gain),
        "counts_by_seed": per_seed,
    }


SCENARIOS = (
    Scenario("reference"),
    Scenario("one_faulty_domain", faulty_domains=1),
    Scenario("one_silent_domain", faulty_domains=1, faulty_reports=False),
    Scenario("sharp_cutoff_honest", compromise_margin_min=0),
    Scenario("sharp_cutoff_wide_clocks", compromise_margin_min=0, clock_error_min=2),
    Scenario("two_faulty_domains", faulty_domains=2),
    Scenario("cutoff_undercoverage", compromise_margin_min=-3),
    Scenario("weak_peer_contact", witness_contact=0.25),
    Scenario("shared_peer_path", contact_correlation=0.85),
    Scenario("long_outage", outage_min=120),
    Scenario("wider_uncertainty", compromise_margin_min=6),
    Scenario("wide_clock_bounds", clock_error_min=2),
    Scenario("slow_checkpoint", checkpoint_period_min=8),
    Scenario("no_peer_path", witness_contact=0),
    Scenario("no_tsa_path", tsa_contact=0),
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("results.json"))
    args = parser.parse_args()
    payload = {
        "samples_per_class_per_seed": SAMPLES_PER_CLASS,
        "policy_order": POLICIES,
        "runs": [run(scenario) for scenario in SCENARIOS],
    }
    args.out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"{len(SCENARIOS)} scenarios, {len(SEEDS)} seeds, "
          f"{len(SCENARIOS) * len(SEEDS) * 2 * SAMPLES_PER_CLASS:,} synthetic records")


if __name__ == "__main__":
    main()
