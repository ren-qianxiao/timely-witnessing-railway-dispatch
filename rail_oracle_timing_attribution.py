"""Separate reassignment of destinations from rescheduling under hindsight."""

import argparse
from collections import Counter
import json
import random
from statistics import mean

from rail_clock_replay import count_by_deadline
from rail_credit_oracle import hindsight
from rail_credit_scheduler import DEADLINE, policy_inputs, replay_policy
from rail_trace_replay import ROOT, contact_slots, segments


def compare(runs, offset, *, time_limit):
    rows = []
    rate = 2
    for journey, pieces in sorted(runs.items()):
        rng = random.Random(810000 + offset + journey)
        scores = Counter(run_id=journey)
        for piece in pieces:
            starts, ends = ([row[c] for row in piece] for c in (0, 1))
            slots = contact_slots(piece, .5, False, rng)
            actions = []
            attempts, frontier = replay_policy("on_time", slots, rate, *policy_inputs(starts, ends),
                                               action_log=actions)
            counts = tuple(map(len, actions))
            assert len(counts) == len(piece) and attempts == sum(counts)
            n, causal = count_by_deadline(starts, ends, frontier, DEADLINE)
            fixed_lo, fixed_hi, fixed_exact = hindsight(starts, ends, slots, rate, attempts,
                                                        per_slot_attempts=counts, time_limit=time_limit)
            free_lo, free_hi, free_exact = hindsight(starts, ends, slots, rate, attempts,
                                                     time_limit=time_limit)
            assert causal <= fixed_hi <= n and fixed_lo <= free_hi <= n
            assert not (fixed_exact and free_exact) or causal <= fixed_lo == fixed_hi <= free_lo == free_hi
            fixed_lo = max(causal, fixed_lo)
            free_lo = max(fixed_lo, free_lo)
            scores.update(eligible=n, attempts=attempts, causal=causal, fixed_lo=fixed_lo, fixed_hi=fixed_hi,
                          free_lo=free_lo, free_hi=free_hi, fixed_exact=int(fixed_exact),
                          free_exact=int(free_exact), segments=1)
        rows.append(scores)
    means = {p: 100 * mean(row[p]/row["eligible"] for row in rows)
             for p in ("causal", "fixed_lo", "fixed_hi", "free_lo", "free_hi")}
    return dict(offset=offset, means=means, runs=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offset", type=int, nargs="+", default=(240000,))
    parser.add_argument("--time-limit", type=float, default=5.0)
    parser.add_argument("--out", default="rail_oracle_timing_attribution_results.json")
    args = parser.parse_args()
    runs, flow = segments()
    batches = []
    for offset in args.offset:
        result = compare(runs, offset, time_limit=args.time_limit)
        print(offset, result["means"], flush=True)
        batches.append(result)
    (ROOT / args.out).write_text(json.dumps(dict(flow=flow, time_limit=args.time_limit, batches=batches),
                                            indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    main()
