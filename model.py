"""
model.py -- Discrete-event simulation (SimPy) of the MUET Point-bus system.

Entities
    Student  : arrives (non-homogeneous Poisson process), queues at a hub per route,
               boards the next bus of that route (FIFO), leaves at the destination.
    Bus      : alternates  IDLE/DOCKED -> LOADING -> LOADED_TRAVEL -> UNLOADING -> RETURN.
    Hub      : STC or Main Gate; holds one FIFO queue and one loading bay per route.

Dispatch modes (see config.SCENARIOS)
    timetable  : dedicated buses; depart at scheduled slot, or earlier if the bus is full.
    ready      : dedicated buses; fill-or-timeout rule (full busload waiting, or oldest student waited max_hold).
    dyn_hub    : pooled fleet; an idle bus is sent to the most pressured route of its own hub.
    dyn_global : like dyn_hub but buses may deadhead to the other hub.
"""
from __future__ import annotations

import math
from collections import deque
from dataclasses import replace
from typing import Dict, List, Optional, Sequence

import numpy as np
import simpy

from config import BASE, Params, Period, Route, ROUTES


# --------------------------------------------------------------------------- #
#  Random inputs (generated once per replication => common random numbers)     #
# --------------------------------------------------------------------------- #
def generate_demand(period: Period, routes: Sequence[Route], p: Params, rng: np.random.Generator):
    """Exact NHPP with piecewise-constant intensity: Poisson count per bin, uniform times."""
    day_mult = rng.lognormal(-0.5 * math.log(1 + p.day_cv ** 2), math.sqrt(math.log(1 + p.day_cv ** 2)))
    s_r = math.sqrt(math.log(1 + p.route_cv ** 2))
    route_mult = rng.lognormal(-0.5 * s_r ** 2, s_r, size=len(routes))
    w = np.asarray(period.weights, float)
    w = w / w.sum()
    times, ridx = [], []
    for r, route in enumerate(routes):
        for b, wb in enumerate(w):
            lam = period.total_demand * day_mult * route_mult[r] * route.share * wb
            n = rng.poisson(lam)
            if n:
                times.append(b * period.bin_len + rng.uniform(0, period.bin_len, n))
                ridx.append(np.full(n, r))
    t = np.concatenate(times) if times else np.array([])
    r = np.concatenate(ridx) if ridx else np.array([], int)
    order = np.argsort(t, kind="stable")
    return t[order], r[order].astype(int), day_mult


def generate_trip_factors(routes: Sequence[Route], p: Params, rng: np.random.Generator):
    """Pre-sampled stochastic travel multipliers & incident delays, indexed by (route, k-th trip)."""
    sig = math.sqrt(math.log(1 + p.travel_cv ** 2))
    mu = -0.5 * sig ** 2
    out = []
    for _ in routes:
        n = p.trip_pool
        out.append({
            "out_m": rng.lognormal(mu, sig, n) if sig > 0 else np.ones(n),
            "ret_m": rng.lognormal(mu, sig, n) if sig > 0 else np.ones(n),
            "out_d": (rng.random(n) < p.p_disrupt) * rng.exponential(p.disrupt_mean, n),
            "ret_d": (rng.random(n) < p.p_disrupt) * rng.exponential(p.disrupt_mean, n),
        })
    return out


# --------------------------------------------------------------------------- #
#  Static helpers                                                              #
# --------------------------------------------------------------------------- #
def expected_cycle(route: Route, period: Period, p: Params) -> float:
    """Expected bus cycle time for a full load: load + 2*travel (incl. incidents) + unload."""
    leg = route.travel_mean * period.congestion + p.p_disrupt * p.disrupt_mean
    return (p.load_base + p.load_per_pax * p.capacity
            + p.unload_base + p.unload_per_pax * p.capacity + 2 * leg)


def proportional_allocation(period: Period, p: Params = BASE, routes: Sequence[Route] = ROUTES) -> tuple:
    """Largest-remainder allocation of the fleet proportional to bus-workload lambda_r * cycle_r / cap."""
    work = np.array([period.total_demand * r.share / period.window * expected_cycle(r, period, p) / p.capacity
                     for r in routes])
    n = len(routes)
    alloc = np.ones(n, int)                      # at least one bus per route
    spare = p.n_buses - n
    ideal = work / work.sum() * spare
    alloc += np.floor(ideal).astype(int)
    rem = p.n_buses - alloc.sum()
    for i in np.argsort(-(ideal - np.floor(ideal)))[:rem]:
        alloc[i] += 1
    return tuple(int(a) for a in alloc)


# --------------------------------------------------------------------------- #
#  The simulation                                                              #
# --------------------------------------------------------------------------- #
class Sim:
    def __init__(self, mode: str, alloc: Sequence[int], period: Period, p: Params = BASE,
                 routes: Sequence[Route] = ROUTES, seed: int = 0, trace: bool = False):
        self.mode, self.period, self.p, self.routes = mode, period, p, list(routes)
        self.alloc = tuple(alloc)
        self.R = len(self.routes)
        self.hubs = sorted({r.hub for r in self.routes})
        self.hub_of = [r.hub for r in self.routes]
        self.env = simpy.Environment()
        self.trace = trace

        # --- common random numbers: separate streams for demand and travel
        self.arr_t, self.arr_r, self.day_mult = generate_demand(period, self.routes, p, np.random.default_rng([seed, 1]))
        self.tf = generate_trip_factors(self.routes, p, np.random.default_rng([seed, 2]))
        self.N = len(self.arr_t)

        # --- state
        self.queue: List[deque] = [deque() for _ in range(self.R)]
        self.wait = np.full(self.N, np.nan)
        self.passups = np.zeros(self.N, int)
        self.sig = [self.env.event() for _ in range(self.R)]
        self.bay = [simpy.Resource(self.env, 1) for _ in range(self.R)]
        self.trip_ctr = [0] * self.R
        self.last_slot = [-1] * self.R
        self.assigned = [0] * self.R
        self.idle = {h: [] for h in self.hubs}
        self.arrivals_done = False
        self.trips = []                                # (route, t_board, n)
        self.loaded: Dict[int, list] = {}              # bus -> list of (t0, t1)
        self.qint = np.zeros(self.R)
        self.qlast = np.zeros(self.R)
        self.ts = []                                   # trace rows

        self.horizon_end = period.window + p.drain_margin
        self._start()

    # ----- setup ---------------------------------------------------------- #
    def _start(self):
        env = self.env
        env.process(self._arrivals())
        bus_id = 0
        if self.mode in ("timetable", "ready"):
            for r, n in enumerate(self.alloc):
                for _ in range(n):
                    self.loaded[bus_id] = []
                    env.process(self._bus_dedicated(bus_id, r))
                    bus_id += 1
            if self.trace:
                env.process(self._tracer())
        else:
            for r, n in enumerate(self.alloc):
                for _ in range(n):
                    self.loaded[bus_id] = []
                    self.idle[self.hub_of[r]].append(bus_id)
                    bus_id += 1
            env.process(self._ticker())

    # ----- processes ------------------------------------------------------ #
    def _arrivals(self):
        env = self.env
        for i in range(self.N):
            t, r = self.arr_t[i], self.arr_r[i]
            if t > env.now:
                yield env.timeout(t - env.now)
            self._qtouch(r)
            self.queue[r].append(i)
            ev, self.sig[r] = self.sig[r], env.event()
            ev.succeed()
            if self.mode.startswith("dyn"):
                self._dispatch()
        self.arrivals_done = True
        for r in range(self.R):                       # wake waiting buses so they can park
            ev, self.sig[r] = self.sig[r], env.event()
            ev.succeed()

    def _ticker(self):
        env = self.env
        while True:
            yield env.timeout(1.0)
            self._dispatch()
            if self.trace:
                self.ts.append(self._snapshot())

    def _tracer(self):
        while True:
            yield self.env.timeout(1.0)
            self.ts.append(self._snapshot())

    def _snapshot(self):
        qh = {h: sum(len(self.queue[r]) for r in range(self.R) if self.hub_of[r] == h) for h in self.hubs}
        return (self.env.now, qh, sum(len(v) for v in self.idle.values()))

    # ----- dedicated buses (timetable / ready) ---------------------------- #
    def _bus_dedicated(self, b: int, r: int):
        env, p = self.env, self.p
        wait_fn = self._wait_timetable if self.mode == "timetable" else self._wait_ready
        while True:
            with self.bay[r].request() as req:
                yield req
                go = yield from wait_fn(r)
                if not go:
                    return                               # nothing left to carry: park
                n, t_board = self._board(r)
                yield env.timeout(p.load_base + p.load_per_pax * n)
            yield from self._trip(b, r, n, t_board)

    def _wait_timetable(self, r: int):
        env, p = self.env, self.p
        q = self.queue[r]
        while True:
            now = env.now
            if len(q) >= p.capacity:
                return True
            k_next = max(math.ceil((now - p.first_slot) / p.headway - 1e-9), self.last_slot[r] + 1)
            t_next = p.first_slot + k_next * p.headway
            if len(q) >= 1 and now >= t_next - 1e-9:
                self.last_slot[r] = max(self.last_slot[r], int((now - p.first_slot + 1e-9) // p.headway))
                return True
            if not q and self.arrivals_done:
                return False
            ev = self.sig[r]
            if now < t_next - 1e-9:
                yield ev | env.timeout(t_next - now)
            else:
                yield ev

    def _wait_ready(self, r: int):
        env, p = self.env, self.p
        q = self.queue[r]
        min_load = max(1, math.ceil(p.min_load_frac * p.capacity))
        while True:
            now = env.now
            if len(q) >= p.capacity or len(q) >= min_load:
                return True
            if q and now - self.arr_t[q[0]] >= p.max_hold - 1e-9:
                return True
            if not q and self.arrivals_done:
                return False
            ev = self.sig[r]
            if q:
                yield ev | env.timeout(max(1e-6, self.arr_t[q[0]] + p.max_hold - now))
            else:
                yield ev

    # ----- dynamic pooled buses ------------------------------------------ #
    def _dispatch(self):
        p, now = self.p, self.env.now
        cap = p.capacity
        min_load = max(1, math.ceil(p.min_load_frac * cap))
        while any(self.idle.values()):
            best = None
            for r in range(self.R):
                q, a = self.queue[r], self.assigned[r]
                eff = len(q) - cap * a
                if eff <= 0:
                    continue
                age = now - self.arr_t[q[a * cap]]
                if not (eff >= min_load or age >= p.max_hold - 1e-9):
                    continue
                score = min(eff, 2 * cap) / cap + p.age_weight * age / 10.0
                for h in self.hubs:
                    if not self.idle[h]:
                        continue
                    if h != self.hub_of[r] and self.mode == "dyn_hub":
                        continue
                    s = score - (0.0 if h == self.hub_of[r] else p.deadhead_penalty)
                    if best is None or s > best[0]:
                        best = (s, r, h)
            if best is None:
                return
            _, r, h = best
            b = self.idle[h].pop(0)
            self.assigned[r] += 1
            self.env.process(self._bus_serve(b, r, 0.0 if h == self.hub_of[r] else p.deadhead))

    def _bus_serve(self, b: int, r: int, dh: float):
        env, p = self.env, self.p
        if dh > 0:
            yield env.timeout(dh)
        with self.bay[r].request() as req:
            yield req
            self.assigned[r] -= 1
            n, t_board = self._board(r)
            if n:
                yield env.timeout(p.load_base + p.load_per_pax * n)
        if n:
            yield from self._trip(b, r, n, t_board)
        self.idle[self.hub_of[r]].append(b)
        self._dispatch()

    # ----- shared actions -------------------------------------------------- #
    def _qtouch(self, r: int):
        now = self.env.now
        self.qint[r] += len(self.queue[r]) * (now - self.qlast[r])
        self.qlast[r] = now

    def _board(self, r: int):
        now, cap = self.env.now, self.p.capacity
        q = self.queue[r]
        self._qtouch(r)
        n = min(len(q), cap)
        for _ in range(n):
            i = q.popleft()
            self.wait[i] = now - self.arr_t[i]
        if q and n == cap:                               # full bus left students behind
            for i in q:
                self.passups[i] += 1
        return n, now

    def _trip(self, b: int, r: int, n: int, t_board: float):
        env, p = self.env, self.p
        k = self.trip_ctr[r]
        self.trip_ctr[r] += 1
        f = self.tf[r]
        i = k % len(f["out_m"])
        mean = self.routes[r].travel_mean * self.period.congestion
        t_out = mean * f["out_m"][i] + f["out_d"][i]
        t_ret = mean * f["ret_m"][i] + f["ret_d"][i]
        t_unl = self.p.unload_base + self.p.unload_per_pax * n
        self.trips.append((r, t_board, n))
        self.loaded[b].append((t_board, env.now + t_out + t_unl))
        yield env.timeout(t_out + t_unl + t_ret)

    # ----- run & metrics --------------------------------------------------- #
    def run(self) -> dict:
        self.env.run(until=self.horizon_end)
        return self.metrics()

    def metrics(self) -> dict:
        p, T = self.p, self.horizon_end
        for r in range(self.R):
            self._qtouch_end(r, T)
        boarded = ~np.isnan(self.wait)
        w_all = np.where(boarded, self.wait, T - self.arr_t)       # censor unserved at horizon
        N = max(self.N, 1)
        n_trips = len(self.trips)
        loads = np.array([t[2] for t in self.trips]) if n_trips else np.array([0])
        H = self.period.window + 60.0                               # fixed utilisation horizon
        busy = 0.0
        for iv in self.loaded.values():
            for a, bb in iv:
                busy += max(0.0, min(bb, H) - min(a, H))
        by_route = np.array([w_all[self.arr_r == r].mean() if (self.arr_r == r).any() else 0.0
                             for r in range(self.R)])
        last_board = float(np.nanmax(self.wait + self.arr_t)) if boarded.any() else float("nan")
        return {
            "n_students": self.N,
            "mean_wait": float(w_all.mean()),
            "median_wait": float(np.median(w_all)) if self.N else 0.0,
            "p95_wait": float(np.percentile(w_all, 95)) if self.N else 0.0,
            "max_wait": float(w_all.max()) if self.N else 0.0,
            "pct_gt15": float((w_all > 15).mean() * 100) if self.N else 0.0,
            "pct_gt30": float((w_all > 30).mean() * 100) if self.N else 0.0,
            "unserved": int((~boarded).sum()),
            "mean_passups": float(self.passups.mean()) if self.N else 0.0,
            "pct_passed": float((self.passups > 0).mean() * 100) if self.N else 0.0,
            "trips": n_trips,
            "load_factor": float(loads.mean() / p.capacity),
            "pct_full": float((loads >= 0.9 * p.capacity).mean() * 100),
            "utilisation": float(busy / (p.n_buses * H) * 100) if self.loaded else 0.0,
            "route_wait_std": float(by_route.std()),
            "route_wait_max": float(by_route.max()),
            "makespan": last_board,
            "little_gap": float(abs(w_all.sum() - self.qint.sum())),
            "by_route": by_route,
        }

    def _qtouch_end(self, r: int, T: float):
        self.qint[r] += len(self.queue[r]) * (T - self.qlast[r])
        self.qlast[r] = T


def run_once(mode: str, alloc: Sequence[int], period: Period, seed: int, p: Params = BASE,
             routes: Sequence[Route] = ROUTES, trace: bool = False, detail: bool = False) -> dict:
    sim = Sim(mode, alloc, period, p, routes, seed, trace)
    m = sim.run()
    if detail:
        m["_sim"] = sim
    return m
