# MUET Point Bus – Discrete-Event Simulation & Scheduling Optimisation

Simulation & Modelling PBL (22SW II & III, MUET Jamshoro). Models the Point-bus system (STC and Main Gate hubs,
8 routes, 36 buses) with SimPy and compares a static baseline against five zero-purchase scheduling optimisations.

> **Important:** no field data was supplied. All inputs in `src/config.py` are calibrated *assumptions*.
> Replace them with measured arrival counts, trip times and loads, then re-run; the code needs no other change.

## Scenarios
| ID | Description |
|----|-------------|
| S0 | Baseline: demand-blind allocation, depart at 15-min timetable slot or when full |
| S1 | Workload-proportional bus allocation |
| S2 | S1 + fill-or-timeout departure (full, or oldest student waited 20 min) |
| S3 | Local-search (simulation-optimised) allocation + fill-or-timeout |
| S4 | Pooled fleet, priority dispatch within each hub |
| S5 | S4 + cross-hub deadhead rebalancing |

## Run
```bash
pip install -r requirements.txt
pytest -q                      # 18 verification tests (incl. M/D/1 analytic check, Little's law)
python run_all.py              # tests, optimiser, experiments, figures, PDF report
# or individually (from src/):
python optimize.py             # S3 allocation search      -> results/opt_alloc.json
python experiments.py          # 100 paired reps, what-ifs -> results/*.csv
python plots.py                # figures                   -> results/figures/
python ../report/build_report.py
```
The report builder uses the Liberation fonts (`/usr/share/fonts/truetype/liberation/`); edit the path in
`report/build_report.py` on other systems. Python 3.10+.

## Layout
```
src/config.py       all inputs (routes, demand, fleet, policy parameters, scenarios)
src/model.py        SimPy DES: arrivals (NHPP), buses, dispatch modes, metrics
src/optimize.py     local-search allocation, window-capacity (fluid) analysis
src/experiments.py  scenario comparison, paired statistics, sensitivity, verification
src/plots.py        figures (matplotlib + graphviz diagrams; needs `dot`)
tests/              pytest verification suite
results/            CSVs, traces, figures
report/             IEEE-style PDF report and its builder
```
## Method notes
Terminating simulation (one peak window per replication, 120-min drain), common random numbers
(seed k for every scenario), 95% t-intervals, paired t-tests vs S0. Policy parameters tuned on seeds 5000+,
evaluated on seeds 1000-1099.
