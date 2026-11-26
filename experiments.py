"""
experiments.py -- Runs the baseline-vs-optimisation study and the what-if (sensitivity) analyses.

Design
  * terminating simulations (each replication = one peak window of one day, buses staged at hubs)
  * common random numbers: replication k uses seed 1000+k for *every* scenario (paired comparison)
  * 100 replications per scenario/period, 95% t-confidence intervals, paired t-tests vs. S0
  * policy parameters were tuned on training seeds 5000+, evaluation seeds 1000+ (disjoint)
Outputs -> ../results/*.csv and results/summary.json
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from config import BASE, BASELINE_ALLOC, PERIODS, PM, ROUTES, SCENARIOS, Params
from model import Sim, proportional_allocation, run_once
from optimize import fluid_table, local_search

RES = Path(__file__).resolve().parent.parent / "results"
RES.mkdir(exist_ok=True)
EVAL_SEEDS = list(range(1000, 1100))
KEYS = ["mean_wait", "median_wait", "p95_wait", "max_wait", "pct_gt15", "pct_gt30", "unserved", "mean_passups",
        "pct_passed", "trips", "load_factor", "pct_full", "utilisation", "route_wait_std", "route_wait_max",
        "makespan", "n_students"]


def get_opt_alloc():
    f = RES / "opt_alloc.json"
    if not f.exists():
        out = {n: list(local_search(per)[0]) for n, per in PERIODS.items()}
        json.dump({"alloc": out}, open(f, "w"))
    return json.load(open(f))["alloc"]


def scenario_alloc(sc, period, p: Params = BASE, opt=None):
    if sc.alloc == "OPT":
        return tuple((opt or get_opt_alloc())[period.name])
    if sc.alloc is None:
        return proportional_allocation(period, p)
    return sc.alloc


def baseline_alloc_for(n: int):
    a = np.array(BASELINE_ALLOC, float)
    ideal = a / a.sum() * n
    out = np.maximum(1, np.floor(ideal)).astype(int)
    rem = n - out.sum()
    order = np.argsort(-(ideal - np.floor(ideal)))
    k = 0
    while rem != 0:
        i = order[k % len(order)]
        if rem > 0:
            out[i] += 1; rem -= 1
        elif out[i] > 1:
            out[i] -= 1; rem += 1
        k += 1
    return tuple(int(x) for x in out)


def ci(x, conf=0.95):
    x = np.asarray(x, float)
    h = stats.sem(x) * stats.t.ppf((1 + conf) / 2, len(x) - 1) if len(x) > 1 else 0.0
    return float(x.mean()), float(h)


def run_block(mode, alloc, period, p=BASE, seeds=EVAL_SEEDS):
    return pd.DataFrame([{**{k: m[k] for k in KEYS}, "seed": s}
                         for s in seeds for m in [run_once(mode, alloc, period, s, p)]])


# --------------------------------------------------------------------------- #
def main_comparison():
    opt = get_opt_alloc()
    rows, route_rows = [], []
    for pname, per in PERIODS.items():
        for key, sc in SCENARIOS.items():
            alloc = scenario_alloc(sc, per, opt=opt)
            for s in EVAL_SEEDS:
                m = run_once(sc.mode, alloc, per, s)
                rows.append({"period": pname, "scenario": key, "seed": s, "alloc": str(alloc),
                             **{k: m[k] for k in KEYS}})
                for r, w in enumerate(m["by_route"]):
                    route_rows.append({"period": pname, "scenario": key, "seed": s, "route": ROUTES[r].name, "wait": w})
    df = pd.DataFrame(rows)
    df.to_csv(RES / "main_results_per_replication.csv", index=False)
    pd.DataFrame(route_rows).to_csv(RES / "route_waits_per_replication.csv", index=False)

    summ = []
    for pname in PERIODS:
        base = df[(df.period == pname) & (df.scenario == "S0")].set_index("seed")
        for key in SCENARIOS:
            d = df[(df.period == pname) & (df.scenario == key)].set_index("seed")
            row = {"period": pname, "scenario": key, "label": SCENARIOS[key].label, "alloc": d["alloc"].iloc[0]}
            for k in ["mean_wait", "p95_wait", "pct_gt30", "mean_passups", "pct_passed", "utilisation",
                      "load_factor", "pct_full", "trips", "route_wait_std", "unserved"]:
                mu, h = ci(d[k])
                row[k], row[k + "_ci"] = mu, h
            diff = base["mean_wait"] - d["mean_wait"]
            row["delta_mean_wait"], row["delta_mean_wait_ci"] = ci(diff)
            row["improve_pct"] = float(diff.mean() / base["mean_wait"].mean() * 100)
            d95 = base["p95_wait"] - d["p95_wait"]
            row["improve_p95_pct"] = float(d95.mean() / base["p95_wait"].mean() * 100)
            row["p_value"] = float(stats.ttest_rel(base["mean_wait"], d["mean_wait"]).pvalue) if key != "S0" else np.nan
            summ.append(row)
    sdf = pd.DataFrame(summ)
    sdf.to_csv(RES / "main_summary.csv", index=False)
    return df, sdf


def sensitivity():
    out = {}
    opt = get_opt_alloc()
    seeds = EVAL_SEEDS[:40]
    # 1. demand level (PM)
    rows = []
    for mult in [0.7, 0.85, 1.0, 1.15, 1.3, 1.5]:
        per = replace(PM, total_demand=PM.total_demand * mult)
        for key in ["S0", "S1", "S2", "S4", "S5"]:
            sc = SCENARIOS[key]
            d = run_block(sc.mode, scenario_alloc(sc, per), per, seeds=seeds)
            mu, h = ci(d.mean_wait); mp, hp = ci(d.p95_wait)
            rows.append({"demand_mult": mult, "scenario": key, "mean_wait": mu, "ci": h, "p95": mp,
                         "unserved": d.unserved.mean(), "util": d.utilisation.mean()})
    pd.DataFrame(rows).to_csv(RES / "sens_demand.csv", index=False)

    # 2. fleet size (PM): how many buses does each policy need for the same service level?
    rows = []
    for n in [24, 28, 32, 36, 40, 44]:
        p = replace(BASE, n_buses=n)
        for key in ["S0", "S5"]:
            sc = SCENARIOS[key]
            alloc = baseline_alloc_for(n) if key == "S0" else proportional_allocation(PM, p)
            d = run_block(sc.mode, alloc, PM, p, seeds=seeds)
            mu, h = ci(d.mean_wait); mp, _ = ci(d.p95_wait)
            rows.append({"fleet": n, "scenario": key, "mean_wait": mu, "ci": h, "p95": mp,
                         "pct_gt30": d.pct_gt30.mean(), "util": d.utilisation.mean()})
    pd.DataFrame(rows).to_csv(RES / "sens_fleet.csv", index=False)

    # 3. traffic disruptions (PM)
    rows = []
    for pd_ in [0.0, 0.05, 0.10, 0.20, 0.30]:
        p = replace(BASE, p_disrupt=pd_)
        for key in ["S0", "S5"]:
            sc = SCENARIOS[key]
            d = run_block(sc.mode, scenario_alloc(sc, PM, p), PM, p, seeds=seeds)
            mu, h = ci(d.mean_wait); mp, _ = ci(d.p95_wait)
            rows.append({"p_disrupt": pd_, "scenario": key, "mean_wait": mu, "ci": h, "p95": mp})
    pd.DataFrame(rows).to_csv(RES / "sens_disruption.csv", index=False)

    # 4. policy knob: maximum holding time (PM, S5 and S2) + baseline headway
    rows = []
    for mh in [5, 10, 15, 20, 30, 45]:
        p = replace(BASE, max_hold=mh)
        for key in ["S2", "S5"]:
            sc = SCENARIOS[key]
            d = run_block(sc.mode, scenario_alloc(sc, PM, p), PM, p, seeds=seeds)
            mu, h = ci(d.mean_wait)
            rows.append({"param": "max_hold", "value": mh, "scenario": key, "mean_wait": mu, "ci": h,
                         "p95": d.p95_wait.mean(), "load_factor": d.load_factor.mean()})
    for hw in [8, 10, 15, 20, 30]:
        p = replace(BASE, headway=hw)
        d = run_block("timetable", BASELINE_ALLOC, PM, p, seeds=seeds)
        mu, h = ci(d.mean_wait)
        rows.append({"param": "headway", "value": hw, "scenario": "S0", "mean_wait": mu, "ci": h,
                     "p95": d.p95_wait.mean(), "load_factor": d.load_factor.mean()})
    pd.DataFrame(rows).to_csv(RES / "sens_policy.csv", index=False)


def verification():
    """M/D/1 validation numbers for the report."""
    from model import Sim
    from config import Period, Route
    rows = []
    S = 10.0
    for rho in [0.3, 0.5, 0.7, 0.85]:
        p = replace(BASE, n_buses=1, capacity=1, load_base=0, load_per_pax=0, unload_base=0, unload_per_pax=0,
                    travel_cv=0.0, p_disrupt=0.0, day_cv=0.0, route_cv=0.0, drain_margin=5000.0,
                    min_load_frac=1.0, max_hold=1e9)
        per = replace(Period("T", "test", 200000.0, (1.0,), rho / S * 200000.0, 1.0))
        w = []
        for seed in range(8):
            sim = Sim("ready", (1,), per, p, [Route("T", "STC", S / 2, 1.0)], seed)
            sim.run(); w.append(np.nanmean(sim.wait))
        exp = rho * S / (2 * (1 - rho))
        rows.append({"rho": rho, "analytic_Wq": exp, "sim_Wq": float(np.mean(w)),
                     "error_pct": float((np.mean(w) - exp) / exp * 100)})
    pd.DataFrame(rows).to_csv(RES / "verification_md1.csv", index=False)


def fluid():
    opt = get_opt_alloc()
    rows = []
    for pname, per in PERIODS.items():
        for label, alloc in [("baseline", BASELINE_ALLOC), ("proportional", proportional_allocation(per)),
                             ("optimised", tuple(opt[pname]))]:
            for r in fluid_table(per, alloc):
                rows.append({"period": pname, "alloc_type": label, **r})
    pd.DataFrame(rows).to_csv(RES / "fluid_utilisation.csv", index=False)


def traces():
    """One representative day (seed 1000) with minute-by-minute queue traces."""
    out = {}
    for pname, per in PERIODS.items():
        for key in ["S0", "S5"]:
            sc = SCENARIOS[key]
            m = run_once(sc.mode, scenario_alloc(sc, per), per, 1000, trace=True, detail=True)
            sim = m["_sim"]
            out[f"{pname}_{key}"] = {
                "t": [r[0] for r in sim.ts], "STC": [r[1]["STC"] for r in sim.ts], "MG": [r[1]["MG"] for r in sim.ts],
                "waits": [float(x) for x in np.where(np.isnan(sim.wait), sim.horizon_end - sim.arr_t, sim.wait)],
                "arr_t": [float(x) for x in sim.arr_t], "arr_r": [int(x) for x in sim.arr_r]}
    json.dump(out, open(RES / "traces.json", "w"))


if __name__ == "__main__":
    print("fluid analysis ..."); fluid()
    print("verification ..."); verification()
    print("main comparison (100 reps x 6 scenarios x 2 periods) ...")
    df, sdf = main_comparison()
    pd.set_option("display.width", 220, "display.max_columns", 30)
    print(sdf[["period", "scenario", "mean_wait", "mean_wait_ci", "p95_wait", "pct_gt30", "utilisation",
               "load_factor", "improve_pct", "improve_p95_pct", "p_value"]].round(2).to_string(index=False))
    print("sensitivity ..."); sensitivity()
    print("traces ..."); traces()
    print("done ->", RES)
