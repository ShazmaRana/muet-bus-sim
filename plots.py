"""plots.py -- builds every figure used in the report from results/*.csv|json  ->  results/figures/*.png"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from config import AM, PERIODS, PM, ROUTES, SCENARIOS

RES = Path(__file__).resolve().parent.parent / "results"
FIG = RES / "figures"
FIG.mkdir(exist_ok=True)

COL = {"S0": "#4d4d4d", "S1": "#E69F00", "S2": "#56B4E9", "S3": "#CC79A7", "S4": "#009E73", "S5": "#D55E00"}
plt.rcParams.update({"font.family": "serif", "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8,
                     "legend.fontsize": 7, "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.alpha": 0.25, "grid.linewidth": 0.5,
                     "figure.dpi": 100, "savefig.dpi": 220, "savefig.bbox": "tight"})
W1, W2 = 3.45, 7.1      # IEEE column / page width [in]


def save(fig, name):
    fig.savefig(FIG / f"{name}.png")
    plt.close(fig)


# ------------------------------------------------------------------ demand
def fig_demand():
    from config import BASE
    fig, axs = plt.subplots(2, 1, figsize=(W1, 3.1))
    sd = BASE.day_cv
    for ax, per in zip(axs, (PM, AM)):
        w = np.asarray(per.weights, float); w = w / w.sum()
        x = np.arange(len(w) + 1) * per.bin_len
        y = np.append(w, w[-1]) * per.total_demand
        ax.step(x, y, where="post", color="#0072B2", lw=1.3, label="expected arrivals (both hubs)")
        ax.fill_between(x, y * (1 - sd), y * (1 + sd), step="post", color="#0072B2", alpha=0.15, label="±1 SD day-to-day")
        ax.set_title(f"{per.name} peak {per.label}")
        ax.set_ylabel("students / 10 min"); ax.set_ylim(0, None)
        ax.legend(frameon=False, loc="lower right", fontsize=6.3)
    axs[1].set_xlabel("minutes since window start")
    fig.tight_layout()
    save(fig, "fig_demand")


# --------------------------------------------------------------- conceptual diagrams (graphviz)
def fig_concepts():
    common = 'graph [fontname="Helvetica", pad=0.15, nodesep=0.35, ranksep=0.45]; ' \
             'node [fontname="Helvetica", fontsize=11, shape=box, style="rounded,filled", fillcolor="#EAF2FB", color="#2b5d8a"]; ' \
             'edge [fontname="Helvetica", fontsize=9, color="#444444"];'
    bus = f"""digraph G {{ rankdir=TB; {common}
      IDLE [label="IDLE / DOCKED\\n(at hub, waiting)" fillcolor="#F3F3F3"];
      LOAD [label="LOADING\\n(dwell = 1.0 + 0.03 n min)"];
      OUT [label="LOADED TRAVEL\\n(lognormal x congestion\\n+ incident delay)" fillcolor="#FFF2D6" color="#b8860b"];
      UNL [label="UNLOADING\\n(1.0 + 0.02 n min)"];
      RET [label="EMPTY RETURN\\n(to hub)" fillcolor="#F3F3F3"];
      DH [label="DEADHEAD\\n(STC <-> Main Gate, 4 min)" fillcolor="#FDE7E0" color="#a8442a"];
      IDLE -> LOAD [label="dispatch rule satisfied\\n(slot / full / timeout / pressure)"];
      LOAD -> OUT [label="depart"]; OUT -> UNL [label="arrive"]; UNL -> RET; RET -> IDLE [label="arrive at hub"];
      IDLE -> DH [label="S5 only: assigned to\\nroute of other hub", style=dashed]; DH -> LOAD [style=dashed]; }}"""
    student = f"""digraph G {{ rankdir=TB; {common}
      A [label="Student arrives\\n(NHPP, rate by 10-min bin)" shape=ellipse fillcolor="#E8F5E9" color="#2e7d32"];
      Q [label="Join FIFO queue of\\nchosen route at hub"];
      D [label="Bus of route\\nat bay with space?" shape=diamond fillcolor="#FFF2D6" color="#b8860b"];
      P [label="Pass-up counter++\\n(bus full)" fillcolor="#FDE7E0" color="#a8442a"];
      B [label="Board (wait time recorded)"];
      T [label="Ride to campus /\\ncity destination"];
      X [label="Depart system" shape=ellipse fillcolor="#E8F5E9" color="#2e7d32"];
      A -> Q -> D; D -> B [label="yes"]; D -> P [label="no, bus full"]; P -> Q [label="wait for\\nnext bus"]; B -> T -> X; }}"""
    disp = f"""digraph G {{ rankdir=TB; {common}
      S [label="Trigger: student arrival | bus returns idle | 1-min tick" shape=ellipse fillcolor="#E8F5E9" color="#2e7d32"];
      I [label="Any idle bus?" shape=diamond fillcolor="#FFF2D6" color="#b8860b"];
      C [label="For every route r:\\nuncovered queue  e_r = Q_r - cap * assigned_r\\noldest uncovered age  a_r"];
      R [label="Route ready?  e_r >= cap  OR  a_r >= max_hold" shape=diamond fillcolor="#FFF2D6" color="#b8860b"];
      Z [label="Priority  z_r = min(e_r, 2cap)/cap + a_r/10\\n(minus 0.35 if bus must deadhead)"];
      M [label="Pick (route, hub) pair with highest z\\nS4: own hub only   S5: both hubs"];
      G [label="Send first idle bus of that hub;\\nassigned_r++ ; schedule bus process" fillcolor="#DDEFE3" color="#2e7d32"];
      E [label="Stop (wait for next trigger)" shape=ellipse fillcolor="#F3F3F3"];
      S -> I; I -> E [label="no"]; I -> C [label="yes"]; C -> R; R -> E [label="none ready"]; R -> Z [label="some ready"]; Z -> M -> G; G -> I [constraint=false]; }}"""
    for name, src in (("fig_bus_states", bus), ("fig_student_flow", student), ("fig_dispatch_flow", disp)):
        (FIG / f"{name}.dot").write_text(src)
        subprocess.run(["dot", "-Tpng", "-Gdpi=220", str(FIG / f"{name}.dot"), "-o", str(FIG / f"{name}.png")], check=True)
        (FIG / f"{name}.dot").unlink()


# ------------------------------------------------------------------ fluid
def fig_fluid():
    f = pd.read_csv(RES / "fluid_utilisation.csv")
    f = f[f.period == "PM"]
    fig, ax = plt.subplots(figsize=(W1, 2.3))
    x = np.arange(len(ROUTES)); bw = 0.38
    for k, (t, c, lab) in enumerate((("baseline", COL["S0"], "Baseline allocation"),
                                     ("proportional", COL["S1"], "Demand-proportional"))):
        d = f[f.alloc_type == t]
        ax.bar(x + (k - 0.5) * bw, d.rho, bw, color=c, label=lab)
    ax.axhline(1, color="crimson", lw=0.9, ls="--"); ax.text(len(x) - 0.45, 1.03, "capacity limit", color="crimson", ha="right", fontsize=6.5)
    ax.set_xticks(x); ax.set_xticklabels([r.name.split()[0] for r in ROUTES])
    ax.set_ylabel(r"window load ratio $\rho_r$"); ax.set_title("PM window: demand / capacity by route")
    ax.set_ylim(0, 1.5); ax.legend(frameon=False, loc="upper left", ncol=1, fontsize=6.3)
    save(fig, "fig_fluid")


# ------------------------------------------------------------------ main results
def fig_main(sdf):
    from matplotlib.patches import Patch
    fig, axs = plt.subplots(2, 1, figsize=(W1, 4.1))
    for ax, pname in zip(axs, ("PM", "AM")):
        d = sdf[sdf.period == pname]
        x = np.arange(len(d))
        ax.bar(x - 0.2, d.mean_wait, 0.4, yerr=d.mean_wait_ci, color=[COL[k] for k in d.scenario], capsize=2)
        ax.bar(x + 0.2, d.p95_wait, 0.4, color=[COL[k] for k in d.scenario], alpha=0.45)
        for xi, v, pct in zip(x, d.mean_wait, d.improve_pct):
            if pct > 0:
                ax.text(xi - 0.2, v + d.p95_wait.max() * 0.03, f"-{pct:.0f}%", ha="center", fontsize=6.5)
        ax.set_xticks(x); ax.set_xticklabels(d.scenario)
        ax.set_title(f"{pname} peak ({PERIODS[pname].label}): waiting time"); ax.set_ylabel("minutes")
        ax.set_ylim(0, d.p95_wait.max() * 1.12)
    axs[0].legend(handles=[Patch(color="#777", label="mean (95% CI), % = reduction vs S0"), Patch(color="#777", alpha=0.45, label="95th percentile")],
                  frameon=False, loc="upper right", fontsize=6.3)
    fig.tight_layout()
    save(fig, "fig_main_wait")


def fig_ecdf(tr):
    fig, ax = plt.subplots(figsize=(W1, 2.4))
    for pname, ls in (("PM", "-"), ("AM", "--")):
        for key in ("S0", "S5"):
            w = np.sort(tr[f"{pname}_{key}"]["waits"])
            ax.plot(w, np.arange(1, len(w) + 1) / len(w), color=COL[key], ls=ls, lw=1.2,
                    label=f"{pname} {key}")
    ax.set_xlim(0, 110); ax.set_xlabel("waiting time (min)"); ax.set_ylabel("fraction of students waiting <= x")
    ax.set_title("Empirical CDF of waiting time (one simulated day)"); ax.axvline(30, color="grey", ls=":", lw=0.8)
    ax.text(31, 0.05, "30 min", fontsize=6.5, color="grey")
    ax.legend(frameon=False, loc="lower right", ncol=2)
    save(fig, "fig_ecdf")


def fig_queue(tr):
    fig, axs = plt.subplots(2, 1, figsize=(W1, 3.5), sharex=True)
    for ax, hub in zip(axs, ("STC", "MG")):
        for key in ("S0", "S5"):
            t = tr[f"PM_{key}"]
            ax.plot(np.array(t["t"]), t[hub], color=COL[key], lw=1.1, label=SCENARIOS[key].label)
        ax.axvline(PM.window, color="grey", ls=":", lw=0.8)
        ax.set_xlim(0, 160); ax.set_title(f"PM: students waiting at {hub}"); ax.set_ylabel("queue length")
    axs[1].legend(frameon=False, loc="upper right", fontsize=6.3)
    axs[0].text(PM.window + 1.5, 300, "window closes", fontsize=6.3, color="grey", rotation=90, va="center")
    axs[1].set_xlabel("minutes since 14:00")
    fig.tight_layout()
    save(fig, "fig_queue_trace")


def fig_route(sdf):
    r = pd.read_csv(RES / "route_waits_per_replication.csv")
    r = r[r.period == "PM"]
    fig, ax = plt.subplots(figsize=(W1, 2.4))
    x = np.arange(len(ROUTES)); bw = 0.38
    for k, key in enumerate(("S0", "S5")):
        g = r[r.scenario == key].groupby("route")["wait"]
        m = g.mean().reindex([q.name for q in ROUTES]); h = g.sem().reindex([q.name for q in ROUTES]) * 1.98
        ax.bar(x + (k - 0.5) * bw, m, bw, yerr=h, color=COL[key], capsize=1.5, label=SCENARIOS[key].label)
    ax.set_xticks(x); ax.set_xticklabels([q.name.split()[0] for q in ROUTES]); ax.set_ylabel("mean wait (min)")
    ax.set_title("PM: waiting time by route (equity)"); ax.set_ylim(0, 44); ax.legend(frameon=False, fontsize=6.5, loc="upper right")
    save(fig, "fig_route_wait")


def fig_util(sdf):
    fig, axs = plt.subplots(1, 2, figsize=(W1, 2.1))
    d = sdf[sdf.period == "PM"]; x = np.arange(len(d)); cols = [COL[k] for k in d.scenario]
    axs[0].bar(x, d.load_factor * 100, color=cols); axs[0].set_ylabel("% of capacity"); axs[0].set_title("Mean load factor")
    axs[1].bar(x, d.mean_passups, color=cols); axs[1].set_ylabel("pass-ups per student"); axs[1].set_title("Full-bus pass-ups")
    for ax in axs:
        ax.set_xticks(x); ax.set_xticklabels(d.scenario)
    axs[0].set_ylim(50, 95)
    fig.tight_layout()
    save(fig, "fig_util")


# ------------------------------------------------------------------ sensitivity
def fig_sens():
    dd = pd.read_csv(RES / "sens_demand.csv"); ff = pd.read_csv(RES / "sens_fleet.csv")
    fig, ax = plt.subplots(figsize=(W1, 2.4))
    for key in ("S0", "S1", "S2", "S4", "S5"):
        d = dd[dd.scenario == key]
        ax.errorbar(d.demand_mult * 100, d.mean_wait, yerr=d.ci, color=COL[key], marker="o", ms=3, lw=1, capsize=1.5, label=key)
    ax.set_xlabel("demand level (% of nominal PM demand)"); ax.set_ylabel("mean wait (min)")
    ax.set_title("What-if: demand growth and surge days"); ax.legend(frameon=False, ncol=2, loc="upper left")
    save(fig, "fig_sens_demand")

    fig, ax = plt.subplots(figsize=(W1, 2.4))
    for key in ("S0", "S5"):
        d = ff[ff.scenario == key]
        ax.errorbar(d.fleet, d.mean_wait, yerr=d.ci, color=COL[key], marker="o", ms=3, lw=1, capsize=1.5, label=SCENARIOS[key].label)
    base36 = ff[(ff.scenario == "S0") & (ff.fleet == 36)].mean_wait.iloc[0]
    ax.axhline(base36, color="grey", ls="--", lw=0.8)
    ax.text(44.8, base36 + 0.7, "today: 36 buses, static", fontsize=6.5, color="#444", ha="right")
    ax.set_xlabel("fleet size (buses)"); ax.set_ylabel("mean wait (min)")
    ax.set_title("What-if: fleet size"); ax.legend(frameon=False, fontsize=6.5)
    save(fig, "fig_sens_fleet")

    sd = pd.read_csv(RES / "sens_disruption.csv"); sp = pd.read_csv(RES / "sens_policy.csv")
    fig, axs = plt.subplots(2, 2, figsize=(W1, 3.7))
    ax = axs[0, 0]
    for key in ("S0", "S5"):
        d = sd[sd.scenario == key]
        ax.errorbar(d.p_disrupt * 100, d.mean_wait, yerr=d.ci, color=COL[key], marker="o", ms=3, lw=1, capsize=1.5, label=key)
    ax.set_xlabel("incident prob. per leg (%)"); ax.set_ylabel("mean wait (min)"); ax.set_title("(a) Traffic disruption"); ax.legend(frameon=False)
    ax = axs[0, 1]
    for key in ("S2", "S5"):
        d = sp[(sp.param == "max_hold") & (sp.scenario == key)]
        ax.errorbar(d.value, d.mean_wait, yerr=d.ci, color=COL[key], marker="o", ms=3, lw=1, capsize=1.5, label=key)
    ax.set_xlabel("max holding time (min)"); ax.set_title("(b) Fill-or-timeout knob"); ax.legend(frameon=False)
    ax = axs[1, 0]
    d = sp[(sp.param == "max_hold") & (sp.scenario == "S5")]
    ax.plot(d.value, d.load_factor * 100, color=COL["S5"], marker="o", ms=3, lw=1)
    ax.set_xlabel("max holding time (min)"); ax.set_ylabel("load factor (%)"); ax.set_title("(c) Bus fill vs. hold")
    ax = axs[1, 1]
    d = sp[sp.param == "headway"]
    ax.errorbar(d.value, d.mean_wait, yerr=d.ci, color=COL["S0"], marker="o", ms=3, lw=1, capsize=1.5, label="S0 timetable")
    s5 = pd.read_csv(RES / "main_summary.csv"); s5 = s5[(s5.period == "PM") & (s5.scenario == "S5")].mean_wait.iloc[0]
    ax.axhline(s5, color=COL["S5"], ls="--", lw=1, label="S5")
    ax.set_xlabel("timetable headway (min)"); ax.set_title("(d) Fair-baseline check"); ax.legend(frameon=False, loc="lower right"); ax.set_ylim(0, None)
    fig.tight_layout()
    save(fig, "fig_sens_policy")


def fig_opt():
    h = json.load(open(RES / "opt_alloc.json"))["history"]
    fig, ax = plt.subplots(figsize=(W1, 2.0))
    for name, c in (("PM", "#0072B2"), ("AM", "#D55E00")):
        e, f = zip(*h[name]); ax.step(e, f, where="post", color=c, label=f"{name} window")
    ax.set_xlabel("simulation-optimisation evaluations"); ax.set_ylabel(r"objective $J$ (min)")
    ax.set_title("Local-search convergence (S3)"); ax.legend(frameon=False)
    save(fig, "fig_opt")


def fig_md1():
    v = pd.read_csv(RES / "verification_md1.csv")
    fig, ax = plt.subplots(figsize=(W1, 2.1))
    rr = np.linspace(0.2, 0.9, 100)
    ax.plot(rr, rr * 10 / (2 * (1 - rr)), color="k", lw=1, label="M/D/1 (Pollaczek-Khinchine)")
    ax.plot(v.rho, v.sim_Wq, "o", color=COL["S5"], ms=4, label="simulation (8 runs, 15k students)")
    ax.set_xlabel(r"utilisation $\rho$"); ax.set_ylabel(r"mean queue wait $W_q$ (min)"); ax.set_title("Verification against M/D/1 theory")
    ax.legend(frameon=False)
    save(fig, "fig_md1")


if __name__ == "__main__":
    sdf = pd.read_csv(RES / "main_summary.csv")
    tr = json.load(open(RES / "traces.json"))
    fig_demand(); fig_concepts(); fig_fluid(); fig_main(sdf); fig_ecdf(tr); fig_queue(tr); fig_route(sdf)
    fig_util(sdf); fig_sens(); fig_opt(); fig_md1()
    print("figures ->", FIG)
