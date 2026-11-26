"""
optimize.py -- Simulation-based optimisation of the bus-to-route allocation (scenario S3)
and a fluid (deterministic) bottleneck analysis.

Search: first-improvement local search (move one bus from route i to route j) started at the
demand-proportional allocation.  Every candidate is evaluated with the *same* training seeds
(common random numbers), disjoint from the evaluation seeds used in experiments.py.
Objective:  J = mean_wait + 0.25 * p95_wait  (minutes), averaged over the training replications.
"""
from __future__ import annotations

import json
import random
from pathlib import Path
from dataclasses import replace
from typing import Sequence

import numpy as np

from config import BASE, PERIODS, ROUTES, Params, Period
from model import expected_cycle, proportional_allocation, run_once

TRAIN_SEEDS = list(range(5000, 5008))


def objective(alloc: Sequence[int], period: Period, p: Params = BASE, mode: str = "ready",
              seeds=TRAIN_SEEDS) -> float:
    vals = []
    for s in seeds:
        m = run_once(mode, alloc, period, s, p)
        vals.append(m["mean_wait"] + 0.25 * m["p95_wait"])
    return float(np.mean(vals))


def local_search(period: Period, p: Params = BASE, mode: str = "ready", budget: int = 160, seed: int = 7):
    rng = random.Random(seed)
    cur = list(proportional_allocation(period, p))
    f_cur = objective(cur, period, p, mode)
    history = [(1, f_cur)]
    evals, improved = 1, True
    while improved and evals < budget:
        improved = False
        moves = [(i, j) for i in range(len(cur)) for j in range(len(cur)) if i != j and cur[i] > 1]
        rng.shuffle(moves)
        for i, j in moves:
            if evals >= budget:
                break
            cand = cur.copy()
            cand[i] -= 1
            cand[j] += 1
            f = objective(cand, period, p, mode)
            evals += 1
            if f < f_cur - 1e-9:
                cur, f_cur, improved = cand, f, True
                history.append((evals, f_cur))
                break
            history.append((evals, f_cur))
    return tuple(cur), f_cur, history


def fluid_table(period: Period, alloc: Sequence[int], p: Params = BASE):
    """Deterministic window-capacity analysis per route.

    Because the simulation is *terminating* with buses staged at t=0, a bus on a route with cycle time C
    starts about (W / C + 0.5) trips inside the demand window W.  Hence

        capacity_r = n_r * cap * (W / C_r + 0.5)        (students that can *start* a trip in the window)
        rho_r      = D_r / capacity_r                    (D_r = expected demand of route r)

    rho_r > 1 marks a structural bottleneck (a queue that cannot clear inside the window);
    rho_r << 1 marks surplus capacity (idle buses held by the static allocation).
    """
    W = period.window
    w = np.asarray(period.weights, float)
    w = w / w.sum()
    rows = []
    for r, (route, n) in enumerate(zip(ROUTES, alloc)):
        cyc = expected_cycle(route, period, p)
        D = period.total_demand * route.share
        cap_w = n * p.capacity * (W / cyc + 0.5)
        rows.append(dict(route=route.name, hub=route.hub, buses=n, cycle=cyc, demand=D,
                         peak_rate=D * w.max() / period.bin_len, capacity_window=cap_w, rho=D / cap_w,
                         bus_equiv=D * cyc / (p.capacity * (W + 0.5 * cyc))))
    return rows


if __name__ == "__main__":
    out = {}
    hist = {}
    for name, per in PERIODS.items():
        best, f, h = local_search(per)
        out[name] = list(best)
        hist[name] = h
        print(name, "proportional:", proportional_allocation(per), "-> optimised:", best, f"J={f:.2f}")
    json.dump({"alloc": out, "history": hist}, open(Path(__file__).resolve().parent.parent / "results" / "opt_alloc.json", "w"))
