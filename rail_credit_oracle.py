"""Offline integer program for the exact same budget and receipt deadlines."""

from collections import Counter
from datetime import timedelta
import json
import random
from statistics import mean

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from checkpoint_schedule import DEPS, SURVIVORS
from rail_credit_scheduler import CAPACITY, DEADLINE, policy_inputs, replay_policy
from rail_trace_replay import ROOT, contact_slots, segments
from rail_clock_replay import count_by_deadline


def hindsight(starts, ends, slots, rate, cap_attempts=None, *, per_slot_attempts=None, time_limit=5.0):
    receipts = [i for i, stamp in enumerate(starts) if stamp + timedelta(seconds=DEADLINE) <= ends[-1]]
    if per_slot_attempts is not None and len(per_slot_attempts) != len(slots):
        raise ValueError("A fixed timing benchmark needs one limit per slot")
    limits = per_slot_attempts if per_slot_attempts is not None else [CAPACITY] * len(slots)
    choices = [(t, j) for t, slot in enumerate(slots) if limits[t] > 0
               for j in range(len(DEPS)) if slot.delivered & (1 << j)]
    if not receipts or not choices:
        return 0, 0, True
    m = len(choices)
    row_index, columns, entries, upper = [], [], [], []

    def add(terms, limit):
        for column, value in terms:
            row_index.append(len(upper))
            columns.append(column)
            entries.append(value)
        upper.append(limit)

    for i, receipt in enumerate(receipts):
        deadline = starts[receipt] + timedelta(seconds=DEADLINE)
        for survives in SURVIVORS:
            supporting = [(k, -1) for k, (t, j) in enumerate(choices)
                          if t >= receipt and ends[t] <= deadline and survives & (1 << j)]
            add([(m + i, 1), *supporting], 0)

    for t in range(len(starts)):
        add([(i, 1) for i, (s, _) in enumerate(choices) if s == t], min(CAPACITY, limits[t]))
    for left in range(len(starts)):
        initial = min(4 * CAPACITY, 2 * CAPACITY + rate) if left == 0 else 4 * CAPACITY
        for right in range(left, len(starts)):
            terms = [(i, 1) for i, (t, _) in enumerate(choices) if left <= t <= right]
            limit = (initial + (right - left) * rate) // 2
            if len(terms) > limit:
                add(terms, limit)
    if cap_attempts is not None:
        add([(i, 1) for i in range(m)], cap_attempts)
    objective = np.r_[np.zeros(m), -np.ones(len(receipts))]
    matrix = coo_matrix((entries, (row_index, columns)), shape=(len(upper), len(objective))).tocsc()
    answer = milp(objective, integrality=np.ones(len(objective)), bounds=Bounds(0, 1),
                  constraints=LinearConstraint(matrix, -np.inf, upper),
                  options={"time_limit": time_limit, "mip_rel_gap": 0.0})
    lower = round(-answer.fun) if answer.fun is not None else 0
    dual = getattr(answer, "mip_dual_bound", None)
    bound = min(len(receipts), max(lower, int(-dual + 1e-6))) if dual is not None and np.isfinite(dual) else len(receipts)
    return lower, bound, bool(answer.success)


def main():
    runs, flow = segments()
    rows = []
    rate, offset = 2, 240000
    for journey, pieces in sorted(runs.items()):
        counts = Counter(run_id=journey)
        rng = random.Random(810000 + offset + journey)
        for piece in pieces:
            starts, ends = ([row[c] for row in piece] for c in (0, 1))
            slots = contact_slots(piece, .5, False, rng)
            attempts, frontier = replay_policy("on_time", slots, rate, *policy_inputs(starts, ends))
            eligible, causal = count_by_deadline(starts, ends, frontier, DEADLINE)
            lower, upper, exact = hindsight(starts, ends, slots, rate, attempts)
            assert causal <= upper and (not exact or causal <= lower == upper)
            counts.update(eligible=eligible, attempts=attempts, causal=causal,
                          oracle_lower=lower, oracle_upper=upper, exact_segments=int(exact), segments=1)
        rows.append(counts)
    result = {"flow": flow, "offset": offset, "rate_half_units": rate, "runs": rows,
              "mean_pct": {p: 100 * mean(r[p] / r["eligible"] for r in rows)
                           for p in ("causal", "oracle_lower", "oracle_upper")}}
    (ROOT / "rail_credit_oracle_results.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    print(result["mean_pct"], sum(r["exact_segments"] for r in rows), "segments solved to optimality")


if __name__ == "__main__":
    main()
