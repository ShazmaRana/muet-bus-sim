"""
config.py -- All model inputs for the MUET Point-bus simulation.

IMPORTANT: Numbers below are *calibrated assumptions* (no field data was supplied
with the assignment brief).  Every value is isolated here so that it can be
replaced with measured data (gate counts, GPS traces, driver logs) without
touching the model code.  Time unit everywhere: minutes.
"""
from dataclasses import dataclass, field, replace
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Route:
    name: str
    hub: str              # boarding hub: "STC" or "MG"
    travel_mean: float    # one-way free-flow travel time [min]
    share: float          # share of the hub's total demand (sums to 1 over all routes)


# Illustrative route set (names are placeholders for the real MUET Point list).
ROUTES: List[Route] = [
    Route("R1 Latifabad",      "STC", 36, 0.16),
    Route("R2 Qasimabad",      "STC", 42, 0.14),
    Route("R3 Hirabad-Saddar", "STC", 46, 0.12),
    Route("R4 Bhitai Nagar",   "STC", 40, 0.08),
    Route("R5 Kotri",          "MG",  20, 0.15),
    Route("R6 Jamshoro Town",  "MG",  10, 0.17),
    Route("R7 Station Road",   "MG",  40, 0.10),
    Route("R8 Phuleli",        "MG",  38, 0.08),
]
assert abs(sum(r.share for r in ROUTES) - 1.0) < 1e-9


@dataclass(frozen=True)
class Period:
    """A demand window (one peak period)."""
    name: str
    label: str
    bin_len: float              # length of each demand bin [min]
    weights: tuple              # relative intensity per bin
    total_demand: float         # expected number of students in the window (mean day)
    congestion: float           # multiplicative traffic factor on travel times

    @property
    def window(self) -> float:
        return self.bin_len * len(self.weights)


# 14:00-15:30: surges when classes end at ~14:00 and ~15:00.
PM = Period("PM", "14:00-15:30", 10.0,
            (1.7, 1.9, 1.0, 0.6, 0.6, 0.7, 1.8, 1.7, 0.8), 2500, 1.15)
# 08:00-09:00: single morning ramp towards the first lecture slot.
AM = Period("AM", "08:00-09:00", 10.0,
            (1.1, 1.5, 2.0, 1.9, 1.3, 0.7), 1900, 1.25)
PERIODS = {"PM": PM, "AM": AM}


@dataclass(frozen=True)
class Params:
    n_buses: int = 36
    capacity: int = 50            # seated + reasonable standing
    # loading / unloading
    load_base: float = 1.0
    load_per_pax: float = 0.03
    unload_base: float = 1.0
    unload_per_pax: float = 0.02
    # stochastic travel
    travel_cv: float = 0.20       # lognormal cv of travel-time multiplier
    p_disrupt: float = 0.05       # per one-way leg probability of an incident / jam
    disrupt_mean: float = 15.0    # exponential mean extra delay [min]
    # day-to-day demand variability
    day_cv: float = 0.15          # whole-day multiplier
    route_cv: float = 0.10        # route-specific multiplier
    # inter-hub deadhead (STC <-> Main Gate)
    deadhead: float = 4.0
    # static timetable
    headway: float = 15.0         # scheduled headway per route [min]
    first_slot: float = 5.0
    # fill-or-timeout dispatch rule (ready / dynamic modes); parameters tuned on training seeds
    min_load_frac: float = 1.0    # dispatch when a full busload is waiting ...
    max_hold: float = 20.0        # ... or when the oldest uncovered student has waited this long [min]
    # dynamic-priority weights
    age_weight: float = 1.0       # weight of waiting-age term in route priority
    deadhead_penalty: float = 0.35
    # horizon
    drain_margin: float = 120.0   # simulate this long after the demand window closes
    trip_pool: int = 400          # pre-sampled trip factors per route (for CRN)


BASE = Params()

# Historical-style static allocation of the 36 buses (equal-ish, demand-blind)
BASELINE_ALLOC = (5, 5, 4, 4, 5, 5, 4, 4)
assert sum(BASELINE_ALLOC) == BASE.n_buses


@dataclass(frozen=True)
class Scenario:
    key: str
    label: str
    mode: str                     # timetable | ready | dyn_hub | dyn_global
    alloc: Optional[tuple] = None  # fixed allocation (dedicated modes); None -> 'proportional'
    note: str = ""


SCENARIOS: Dict[str, Scenario] = {
    "S0": Scenario("S0", "Baseline (static alloc + timetable)", "timetable",
                   BASELINE_ALLOC, "demand-blind allocation, depart at slot or when full"),
    "S1": Scenario("S1", "Demand-proportional allocation", "timetable", None,
                   "same timetable, buses allocated by workload"),
    "S2": Scenario("S2", "Proportional + fill-or-timeout dispatch", "ready", None,
                   "timetable replaced by fill-or-timeout rule"),
    "S3": Scenario("S3", "Simulation-optimised allocation", "ready", "OPT",
                   "local-search allocation + fill-or-timeout"),
    "S4": Scenario("S4", "Dynamic pooled (per hub)", "dyn_hub", None,
                   "buses re-assigned to the most pressured route of their hub"),
    "S5": Scenario("S5", "Dynamic pooled (cross-hub)", "dyn_global", None,
                   "as S4 plus 4-min deadhead rebalancing between STC and Main Gate"),
}
