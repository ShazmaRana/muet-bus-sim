"""Verification tests for the MUET bus DES model.  Run:  pytest -q"""
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from config import AM, BASE, BASELINE_ALLOC, PM, ROUTES, SCENARIOS, Period, Route
from model import Sim, proportional_allocation, run_once

MODES = ["timetable", "ready", "dyn_hub", "dyn_global"]


@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("period", [PM, AM])
def test_conservation_and_littles_law(mode, period):
    """boarded + unserved == arrived ; sum of waits == integral of queue length (Little's identity)."""
    m = run_once(mode, proportional_allocation(period), period, seed=11)
    assert m["unserved"] >= 0
    assert m["little_gap"] < 1e-6
    assert m["n_students"] > 1000


@pytest.mark.parametrize("mode", MODES)
def test_capacity_never_exceeded_and_fifo(mode):
    sim = Sim(mode, proportional_allocation(PM), PM, BASE, ROUTES, seed=3)
    sim.run()
    assert max(t[2] for t in sim.trips) <= BASE.capacity
    boarded = sim.wait + sim.arr_t                               # boarding time of each student
    for r in range(len(ROUTES)):                                  # FIFO within each route queue
        idx = np.where(sim.arr_r == r)[0]
        b = boarded[idx][~np.isnan(boarded[idx])]
        assert np.all(np.diff(b) >= -1e-9)


def test_waits_non_negative():
    m = run_once("timetable", BASELINE_ALLOC, PM, seed=5)
    assert m["mean_wait"] >= 0 and m["max_wait"] >= m["median_wait"]


def test_reproducibility():
    a = run_once("dyn_global", proportional_allocation(PM), PM, seed=42)
    b = run_once("dyn_global", proportional_allocation(PM), PM, seed=42)
    assert a["mean_wait"] == b["mean_wait"] and a["trips"] == b["trips"]


def test_common_random_numbers_same_demand_across_scenarios():
    s0 = Sim("timetable", BASELINE_ALLOC, PM, seed=9)
    s5 = Sim("dyn_global", proportional_allocation(PM), PM, seed=9)
    assert np.array_equal(s0.arr_t, s5.arr_t) and np.array_equal(s0.arr_r, s5.arr_r)


def test_allocation_valid():
    for per in (PM, AM):
        a = proportional_allocation(per)
        assert sum(a) == BASE.n_buses and min(a) >= 1


@pytest.mark.parametrize("rho", [0.5, 0.7])
def test_md1_analytic_validation(rho):
    """Degenerate configuration = M/D/1 queue:  1 route, 1 bus, capacity 1, deterministic service S.
    Pollaczek-Khinchine:  Wq = rho * S / (2 * (1 - rho))."""
    S = 10.0
    p = replace(BASE, n_buses=1, capacity=1, load_base=0, load_per_pax=0, unload_base=0, unload_per_pax=0,
                travel_cv=0.0, p_disrupt=0.0, day_cv=0.0, route_cv=0.0, drain_margin=2000.0,
                min_load_frac=1.0, max_hold=1e9)
    route = [Route("T", "STC", S / 2, 1.0)]
    T = 150000.0
    per = Period("T", "test", T, (1.0,), rho / S * T, 1.0)
    waits = []
    for seed in range(6):
        sim = Sim("ready", (1,), per, p, route, seed)
        sim.run()
        waits.append(np.nanmean(sim.wait))
    expected = rho * S / (2 * (1 - rho))
    assert abs(np.mean(waits) - expected) / expected < 0.06
