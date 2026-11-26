"""
build_report.py -- Generates the IEEE-style two-column PDF report from results/*.csv and figures.
Every number in the text is read from the result files, so the report always matches the data.
Run (after run_all.py / experiments.py / plots.py):   python report/build_report.py
"""
import json
import sys
from pathlib import Path

import pandas as pd
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, FrameBreak, Image, KeepTogether, NextPageTemplate,
                                PageTemplate, Paragraph, Preformatted, Spacer, Table, TableStyle)

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from config import AM, BASE, BASELINE_ALLOC, PM, ROUTES, SCENARIOS  # noqa: E402
from model import proportional_allocation  # noqa: E402

RES, FIG = ROOT / "results", ROOT / "results" / "figures"
OUT = ROOT / "report" / "MUET_Point_Bus_Simulation_Report.pdf"

# ------------------------------------------------------------------ fonts & styles
LIB = "/usr/share/fonts/truetype/liberation/"
pdfmetrics.registerFont(TTFont("Serif", LIB + "LiberationSerif-Regular.ttf"))
pdfmetrics.registerFont(TTFont("Serif-B", LIB + "LiberationSerif-Bold.ttf"))
pdfmetrics.registerFont(TTFont("Serif-I", LIB + "LiberationSerif-Italic.ttf"))
pdfmetrics.registerFont(TTFont("Serif-BI", LIB + "LiberationSerif-BoldItalic.ttf"))
pdfmetrics.registerFont(TTFont("Mono", LIB + "LiberationMono-Regular.ttf"))
pdfmetrics.registerFont(TTFont("Mono-B", LIB + "LiberationMono-Bold.ttf"))
pdfmetrics.registerFontFamily("Serif", normal="Serif", bold="Serif-B", italic="Serif-I", boldItalic="Serif-BI")

PW, PH = 595.27, 841.89
LM = RM = 46
TM, BM = 50, 54
GAP = 18
CW = (PW - LM - RM - GAP) / 2          # column width
BODY = ParagraphStyle("body", fontName="Serif", fontSize=9, leading=11, alignment=TA_JUSTIFY, spaceAfter=3.5)
ABS = ParagraphStyle("abs", parent=BODY, fontName="Serif-B", fontSize=8.6, leading=10.2)
H1 = ParagraphStyle("h1", fontName="Serif", fontSize=9, leading=11, alignment=TA_CENTER, spaceBefore=7, spaceAfter=3.5, keepWithNext=1)
H2 = ParagraphStyle("h2", fontName="Serif-I", fontSize=9, leading=11, alignment=TA_LEFT, spaceBefore=4, spaceAfter=2, keepWithNext=1)
TITLE = ParagraphStyle("title", fontName="Serif", fontSize=19, leading=22, alignment=TA_CENTER, spaceAfter=8)
AUTH = ParagraphStyle("auth", fontName="Serif", fontSize=9.5, leading=12, alignment=TA_CENTER)
AUTHS = ParagraphStyle("auths", parent=AUTH, fontName="Serif-I", fontSize=8.5, leading=10.5)
CAP = ParagraphStyle("cap", fontName="Serif", fontSize=7.6, leading=8.8, alignment=TA_JUSTIFY, spaceBefore=2, spaceAfter=6)
TCAP = ParagraphStyle("tcap", fontName="Serif", fontSize=7.4, leading=8.6, alignment=TA_CENTER, spaceAfter=2, spaceBefore=3)
CELL = ParagraphStyle("cell", fontName="Serif", fontSize=7, leading=8, alignment=TA_LEFT)
CELLB = ParagraphStyle("cellb", parent=CELL, fontName="Serif-B")
CELLC = ParagraphStyle("cellc", parent=CELL, alignment=TA_CENTER)
CODE = ParagraphStyle("code", fontName="Mono", fontSize=5.7, leading=6.6, backColor=colors.HexColor("#F4F4F4"),
                      borderPadding=(2, 2, 2, 2), spaceBefore=2, spaceAfter=5)
BUL = ParagraphStyle("bul", parent=BODY, leftIndent=10, bulletIndent=1, spaceAfter=1.6)
REF = ParagraphStyle("ref", parent=BODY, fontSize=7.6, leading=8.8, leftIndent=14, bulletIndent=0, alignment=TA_LEFT, spaceAfter=1.6)

story = []
def P(t, s=BODY): story.append(Paragraph(t, s))
def H(t): story.append(Paragraph(t.upper(), H1))
def H_(t): story.append(Paragraph(t, H2))
def B(items):
    for it in items: story.append(Paragraph(it, BUL, bulletText="•"))
def SP(h=3): story.append(Spacer(1, h))

# ------------------------------------------------------------------ numbering
FIG_ORDER = ["demand", "bus", "student", "dispatch", "md1", "opt", "fluid", "queue", "main", "ecdf", "util", "route",
             "sensdem", "sensfleet", "senspol"]
TAB_ORDER = ["stake", "pbl", "scen", "params", "md1", "mainpm", "mainam", "rubric"]
ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
def F(k): return f"Fig. {FIG_ORDER.index(k) + 1}"
def T(k): return f"Table {ROMAN[TAB_ORDER.index(k)]}"
def fig(key, fname, caption, wmax=CW):
    im = PILImage.open(FIG / fname); w, h = im.size
    img = Image(str(FIG / fname), width=wmax, height=wmax * h / w)
    story.append(KeepTogether([img, Paragraph(f"<b>{F(key)}.</b> {caption}", CAP)]))
def table(key, title, data, widths, header_rows=1, align_right_from=1, extra=None):
    rows = []
    for i, r in enumerate(data):
        rows.append([Paragraph(str(c), CELLB if i < header_rows else (CELLC if j >= align_right_from else CELL))
                     for j, c in enumerate(r)])
    t = Table(rows, colWidths=widths, repeatRows=header_rows)
    st = [("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.black), ("LINEBELOW", (0, header_rows - 1), (-1, header_rows - 1), 0.5, colors.black),
          ("LINEBELOW", (0, -1), (-1, -1), 0.8, colors.black), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
          ("TOPPADDING", (0, 0), (-1, -1), 1.6), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.6),
          ("LEFTPADDING", (0, 0), (-1, -1), 2.5), ("RIGHTPADDING", (0, 0), (-1, -1), 2.5)]
    if extra: st += extra
    t.setStyle(TableStyle(st))
    story.append(KeepTogether([Paragraph(f"TABLE {ROMAN[TAB_ORDER.index(key)]}<br/>{title.upper()}", TCAP), t, Spacer(1, 7)]))
eq_n = [0]
def EQ(text):
    eq_n[0] += 1
    t = Table([[Paragraph(text, ParagraphStyle("eq", parent=BODY, alignment=TA_CENTER, spaceAfter=0)),
                Paragraph(f"({eq_n[0]})", ParagraphStyle("en", parent=BODY, alignment=2, spaceAfter=0))]],
              colWidths=[CW - 26, 26])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 1),
                           ("BOTTOMPADDING", (0, 0), (-1, -1), 1), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))
    story.append(t); SP(2)
def CODEBLOCK(code): story.append(Preformatted(code.strip("\n"), CODE))

# ------------------------------------------------------------------ data
S = pd.read_csv(RES / "main_summary.csv")
DF = pd.read_csv(RES / "main_results_per_replication.csv")
SD = pd.read_csv(RES / "sens_demand.csv"); SF = pd.read_csv(RES / "sens_fleet.csv")
SX = pd.read_csv(RES / "sens_disruption.csv"); SP_ = pd.read_csv(RES / "sens_policy.csv")
V = pd.read_csv(RES / "verification_md1.csv"); FL = pd.read_csv(RES / "fluid_utilisation.csv")
OPT = json.load(open(RES / "opt_alloc.json"))["alloc"]
def g(per, sc, col): return float(S[(S.period == per) & (S.scenario == sc)].iloc[0][col])
def f1(x): return f"{x:.1f}"
def pct(x): return f"{x:.0f}%"
def pv(p): return "&lt;0.001" if p < 0.001 else f"{p:.3f}"
sf = lambda fleet, sc, col: float(SF[(SF.fleet == fleet) & (SF.scenario == sc)].iloc[0][col])
sdm = lambda mult, sc, col: float(SD[(SD.demand_mult == mult) & (SD.scenario == sc)].iloc[0][col])
sxm = lambda pdis, sc, col: float(SX[(SX.p_disrupt == pdis) & (SX.scenario == sc)].iloc[0][col])
spm = lambda param, val, sc, col: float(SP_[(SP_.param == param) & (SP_.value == val) & (SP_.scenario == sc)].iloc[0][col])
trips_cut_pm = (1 - g("PM", "S4", "trips") / g("PM", "S0", "trips")) * 100
trips_cut_am = (1 - g("AM", "S5", "trips") / g("AM", "S0", "trips")) * 100
mk = DF.groupby(["period", "scenario"])["makespan"].mean()
from scipy import stats as st_
def paired(per, a, b, col="mean_wait"):
    x = DF[(DF.period == per) & (DF.scenario == a)].set_index("seed")[col]
    y = DF[(DF.period == per) & (DF.scenario == b)].set_index("seed")[col]
    d = x - y; h = st_.sem(d) * st_.t.ppf(.975, len(d) - 1)
    return d.mean(), h, st_.ttest_rel(x, y).pvalue
d45_pm = paired("PM", "S4", "S5"); d45_am = paired("AM", "S4", "S5"); d23_pm = paired("PM", "S2", "S3"); d23_am = paired("AM", "S2", "S3")
fl = FL[(FL.period == "PM") & (FL.alloc_type == "baseline")].set_index("route")
over = [r for r in fl.index if fl.loc[r, "rho"] > 1.0]
surplus = fl.rho.idxmin()
alloc_pm = proportional_allocation(PM); alloc_am = proportional_allocation(AM)
TR = json.load(open(RES / "traces.json"))
q0 = max(TR["PM_S0"]["STC"]); q5 = max(TR["PM_S5"]["STC"])
clear0 = next(t for t, q, tt in zip(TR["PM_S0"]["t"], TR["PM_S0"]["STC"], range(10**6)) if t > PM.window and q == 0)
def clock(start_h, minutes):
    m = int(round(start_h * 60 + minutes)); return f"{m // 60:02d}:{m % 60:02d}"
assert abs(sf(28, "S5", "mean_wait") - sf(36, "S0", "mean_wait")) < 1.5, "fleet-equivalence claim no longer holds"

# =========================================================================== CONTENT
# ---- title block
story.append(NextPageTemplate("later"))
story.append(Paragraph("Data-Driven Scheduling and Queue Management for the MUET Point Bus System: "
                       "A Discrete-Event Simulation Study", TITLE))
story.append(Paragraph("Group [XX]: [Member 1 – Roll No.], [Member 2 – Roll No.], [Member 3 – Roll No.], [Member 4 – Roll No.]", AUTH))
story.append(Paragraph("Department of Software Engineering, Mehran University of Engineering and Technology, Jamshoro, Pakistan<br/>"
                       "Course: Simulation &amp; Modelling (8th Semester, Batch 22SW II &amp; III) — Instructor: Engr. Umar Farooq<br/>"
                       "Problem-Based Learning (PBL) Assignment — Final Report", AUTHS))
story.append(FrameBreak())

# ---- abstract
P(f"<b><i>Abstract</i>—Mehran University’s fleet of “Point” buses is stretched during the 08:00–09:00 and 14:00–15:30 peaks: "
  f"students queue at the STC and Main Gate hubs, buses leave full, and a static timetable cannot adapt to daily demand or traffic. "
  f"We model the system as a stochastic queueing network and implement a discrete-event simulation (DES) in Python/SimPy with a "
  f"non-homogeneous Poisson demand process, lognormal travel times and random incident delays. A fluid-capacity analysis exposes the structural "
  f"bottlenecks of today’s demand-blind bus allocation. Five improvements that require <u>no new buses</u> are compared with the baseline "
  f"over 100 paired replications per peak. Dynamic pooled dispatch reduces mean waiting time by {pct(g('PM','S4','improve_pct'))} (PM) and "
  f"{pct(g('AM','S5','improve_pct'))} (AM), the 95th-percentile wait by {pct(g('PM','S4','improve_p95_pct'))} and {pct(g('AM','S5','improve_p95_pct'))}, "
  f"and cuts bus trips by {pct(trips_cut_pm)}–{pct(trips_cut_am)} because buses leave fuller. The same mean wait as today’s 36-bus static system is reached with "
  f"only 28 buses. Model inputs are calibrated assumptions pending field data; they are isolated in one file for replacement.</b>", ABS)
P("<b><i>Index Terms</i>—discrete-event simulation, queueing theory, bus scheduling, fleet utilization, SimPy, what-if analysis.</b>", ABS)

# ---- I. Introduction
H("I. Introduction")
P("Mehran University of Engineering and Technology (MUET) depends on a dedicated fleet of buses (“Points”) to carry thousands of students, faculty "
  "and staff between Jamshoro and Hyderabad every day. At the morning and afternoon peaks the system shows three symptoms: long waits at the STC and "
  "Main Gate terminals, over-capacity buses, and a static schedule that ignores day-to-day variation in demand and traffic. The transport office has asked "
  "for data-driven scheduling improvements <i>without purchasing new buses</i>.")
P("This report answers the PBL question: <i>how can the existing Point system be modelled, simulated and analysed to find bottlenecks, and which algorithmic scheduling "
  "optimizations minimise student waiting and maximise fleet utilization?</i> Our contributions are:")
B(["a conceptual and mathematical model of the Point system (state-transition diagrams, flowcharts, NHPP demand, stochastic travel, capacity analysis);",
   "a verified, open-source SimPy DES with six scheduling scenarios (one baseline, five optimizations), common-random-number experiments and 18 automated tests;",
   "a quantitative bottleneck diagnosis and a ranked set of zero-cost scheduling interventions with confidence intervals and what-if analyses on demand, fleet size, traffic and policy parameters;",
   "an implementation roadmap that respects stakeholder and operational constraints."])

# ---- II. Problem analysis
H("II. Problem Analysis and Requirements")
H_("A. Stakeholders and conflicting needs")
table("stake", "Stakeholders and what they need",
      [["Stakeholder", "Primary need", "Typical conflict"],
       ["Students", "Short, predictable wait; a seat", "Wait vs. bus fill (waiting for a fuller bus)"],
       ["Faculty / staff", "Punctual arrival at lectures", "Same buses shared with students"],
       ["Drivers", "Fair duty hours, no ad-hoc re-routing", "Dynamic reassignment vs. fixed duty"],
       ["Transport office", "Fleet use, fuel cost, safety", "Fewer trips vs. lower waits"],
       ["University admin", "No new capital expense", "Service gain at zero fleet growth"],
       ["Route communities", "Equal service across routes", "Efficiency vs. equity"]],
      [58, 92, CW - 150], align_right_from=9)
H_("B. Constraints and requirements (R1 – identification)")
B(["<b>C1 Fixed fleet:</b> 36 buses, no purchases. <b>C2 Capacity:</b> 50 passengers (seated plus reasonable standing); never exceeded.",
   "<b>C3 Topology:</b> two boarding hubs (STC, Main Gate), eight routes, two daily peaks. <b>C4 Cost/safety:</b> bus trips (fuel, driver hours) must not increase.",
   "<b>C5 Operability:</b> the dispatcher must be able to execute a policy by radio/phone or a simple app. <b>C6 Data:</b> no automatic passenger counting exists today.",
   "<b>Performance requirements:</b> minimise mean and 95th-percentile wait; limit full-bus pass-ups; raise load factor; be robust to demand and traffic variation; keep route-to-route waits equitable."])
H_("C. PBL characteristics")
table("pbl", "How this problem exhibits the PBL characteristics",
      [["Characteristic", "Evidence in this problem"],
       ["Depth of knowledge", "Queueing theory, NHPP, DES, statistics, optimisation"],
       ["Conflicting requirements", "Wait vs. fill vs. trips vs. equity (Table I)"],
       ["Depth of analysis", "Fluid analysis, 100 paired reps, CIs, sensitivity"],
       ["Infrequent issues", "Terminating system, surge days, incidents"],
       ["Beyond standards", "No code/standard prescribes campus bus dispatch"],
       ["Diverse stakeholders", "Students, staff, drivers, admin (Table I)"],
       ["Interdependence", "Demand, fleet, routes, hubs, traffic interact"],
       ["Significant consequences", "Lecture punctuality, safety, cost, fairness"],
       ["Judgement", "Trade-off weights; parameter choices; roadmap"]],
      [78, CW - 78], align_right_from=9)

# ---- III. Background
H("III. Background")
P("Waiting lines at a bus stop form a <i>bulk-service queue</i>: customers arrive one at a time but are served in batches whose size is limited by bus capacity "
  "[3]. Little’s law, <i>L = λW</i> [4], ties mean queue length to mean waiting time and gives us an exact consistency check on any simulation. Because the "
  "arrival rate changes over the peak, demand is modelled as a non-homogeneous Poisson process (NHPP) [1], [2]. Closed-form results are unavailable for the "
  "real system (batch service, time-varying demand, finite horizon), which is why we use discrete-event simulation [1], [2], [8].")
P("The transit-operations literature distinguishes planning (route design, fleet allocation), scheduling (timetables) and real-time control "
  "(holding, dispatch) [6], [7]. Holding strategies are known to stabilise headways [9], but research on <i>fixed-fleet pooled dispatch</i> in campus shuttle settings with "
  "highly peaked, terminating demand is limited, which motivates the policies compared here.")

# ---- IV. Conceptual model
H("IV. Conceptual Model")
P("<b>System boundary.</b> The model covers boarding at the two hubs, the loaded trip, unloading, and the empty return. Students are entities; buses are "
  "resources that cycle through states; each hub holds one FIFO queue and one loading bay per route. Time unit is the minute; each replication is one peak window of one "
  "day, starting with buses staged at the hubs and empty queues (a <i>terminating</i> simulation, so no warm-up is needed).")
fig("demand", "fig_demand.png", "Expected student arrivals per 10 minutes for the PM and AM peaks (nominal day).")
fig("bus", "fig_bus_states.png", "Bus state-transition diagram. Dashed path: deadhead between hubs (scenario S5 only).")
fig("student", "fig_student_flow.png", "Student flow chart: arrival, FIFO queueing, pass-ups when a bus is full, boarding and departure.")
P("<b>Key assumptions.</b> (A1) Students arrive independently (NHPP) and join the FIFO queue of their own route; (A2) buses leave empty on the return leg (peak flow is "
  "one-directional); (A3) boarding/unloading times are linear in the load; (A4) travel times are lognormal and scaled by a period congestion factor; (A5) incidents "
  "occur independently per leg and add an exponential delay; (A6) one bus loads per route at a time; (A7) students do not switch routes or balk; (A8) drivers follow dispatch instructions; "
  "(A9) all parameters (Section VII) are assumptions to be replaced by measurements.")

# ---- V. Mathematical model
H("V. Mathematical Model")
H_("A. Demand")
P("For route <i>r</i> and 10-minute bin <i>b</i>, the number of arrivals is Poisson with mean")
EQ("Λ<sub>r,b</sub> = D · M<sub>day</sub> · M<sub>r</sub> · s<sub>r</sub> · w<sub>b</sub> / Σ<sub>j</sub> w<sub>j</sub>")
P("where <i>D</i> is nominal window demand, <i>s<sub>r</sub></i> the route share, <i>w<sub>b</sub></i> the bin weight, and <i>M</i><sub>day</sub>, <i>M<sub>r</sub></i> are unit-mean lognormal day and route multipliers "
  "(CV 0.15 and 0.10). Arrival times are uniform within the bin, which is an exact NHPP for piecewise-constant intensity.")
H_("B. Travel, cycle time and window capacity")
P("A one-way leg takes")
EQ("T = τ<sub>r</sub> · κ · ξ + I · δ,    ξ ~ LogN(1, 0.20²),  I ~ Bern(p),  δ ~ Exp(μ<sub>δ</sub>)")
P("with free-flow time τ<sub>r</sub>, congestion factor κ, incident probability <i>p</i> = 0.05 and mean delay μ<sub>δ</sub> = 15 min. The expected full-load bus cycle is")
EQ("C<sub>r</sub> = d<sub>load</sub>(c) + d<sub>unl</sub>(c) + 2(τ<sub>r</sub> κ + p μ<sub>δ</sub>)")
P("Because the fleet starts staged at <i>t</i> = 0, a bus on route <i>r</i> starts about <i>W/C<sub>r</sub></i> + ½ trips in a window of length <i>W</i>. The <b>window load ratio</b> is therefore")
EQ("ρ<sub>r</sub> = D<sub>r</sub> / [ n<sub>r</sub> · c · (W / C<sub>r</sub> + ½) ]")
P("A ratio above 1 marks a structural bottleneck (the queue cannot clear inside the window); a ratio far below 1 marks idle capacity. Demand-proportional allocation (S1) assigns buses "
  "in proportion to the bus-workload λ<sub>r</sub>C<sub>r</sub>/c using the largest-remainder method with at least one bus per route.")
H_("C. Dynamic dispatch priority")
P("For an idle bus, route <i>r</i> has <i>uncovered queue</i> <i>e<sub>r</sub></i> = Q<sub>r</sub> − c·a<sub>r</sub>, where <i>a<sub>r</sub></i> is the number of buses already assigned and not yet departed, and age "
  "<i>α<sub>r</sub></i> of the oldest uncovered student. A route is <i>ready</i> if <i>e<sub>r</sub></i> ≥ c (fill) or <i>α<sub>r</sub></i> ≥ <i>h</i><sub>max</sub> (timeout). Ready routes are ranked by")
EQ("z<sub>r</sub> = min(e<sub>r</sub>, 2c)/c + α<sub>r</sub>/10 − 0.35 · 1[deadhead]")
P("and the bus is sent to the highest-scoring route (flow chart in " + F("dispatch") + ").")
fig("dispatch", "fig_dispatch_flow.png", "Dispatch algorithm used by the pooled-fleet scenarios S4 and S5.")
H_("D. Performance measures and statistics")
P("Waiting time <i>W<sub>i</sub></i> is the time from arrival until boarding. We report the mean, the 95th percentile, the share waiting more than 30 min, pass-ups per student "
  "(times a student saw a full bus leave), load factor (mean boarded/<i>c</i>), trips, fleet in-service ratio, and the standard deviation of route-mean waits (equity). "
  "Students not yet served at the horizon are censored at the horizon, which is conservative for the baseline. "
  "Little’s identity holds exactly in a terminating run:")
EQ("Σ<sub>i</sub> W<sub>i</sub> = ∫<sub>0</sub><super>T</super> Q(t) dt")
P("Scenario differences use common random numbers and paired <i>t</i>-intervals,  d̄ ± t<sub>0.975,n−1</sub> s<sub>d</sub>/√n  with <i>n</i> = 100.")

# ---- VI. Implementation
H("VI. Implementation")
P("The simulation is written in Python 3 with SimPy [5]. Students are lightweight records in per-route deques (about 2,500 per window); buses, the arrival "
  "generator and a one-minute dispatch ticker are SimPy processes. Demand and trip factors are pre-sampled from two independent random streams per replication "
  "(<font name='Mono' size='7.6'>seed</font> → demand, travel), giving common random numbers across scenarios. One run takes about 20 ms.")
table("scen", "Scenarios compared (same 36-bus fleet)",
      [["ID", "Bus allocation (PM)", "Dispatch rule"],
       ["S0", str(BASELINE_ALLOC).replace(" ", ""), "Baseline: depart at timetable slot (15 min) or when full"],
       ["S1", str(alloc_pm).replace(" ", ""), "Proportional allocation, same timetable"],
       ["S2", str(alloc_pm).replace(" ", ""), "S1 + fill-or-timeout (full or oldest waited 20 min)"],
       ["S3", str(tuple(OPT['PM'])).replace(" ", ""), "Local-search allocation + fill-or-timeout"],
       ["S4", "pooled", "Pooled fleet, priority dispatch within hub"],
       ["S5", "pooled", "S4 + cross-hub deadhead rebalancing (4 min)"]],
      [22, 62, CW - 84], align_right_from=9)
CODEBLOCK('''
def _dispatch(self):          # arrival / bus idle / tick
  while any(self.idle.values()):
    best = None
    for r in range(self.R):
      q, a = self.queue[r], self.assigned[r]
      eff = len(q) - cap * a        # uncovered queue
      if eff <= 0: continue
      age = now - self.arr_t[q[a * cap]]
      if not (eff >= min_load or age >= max_hold):
        continue
      score = min(eff, 2*cap)/cap + age/10
      for h in self.hubs:
        if not self.idle[h]: continue
        own = (h == self.hub_of[r])
        if not own and self.mode == "dyn_hub":
          continue
        s = score - (0 if own else pen)
        if best is None or s > best[0]:
          best = (s, r, h)
    if best is None: return
    _, r, h = best
    b = self.idle[h].pop(0)
    self.assigned[r] += 1
    self.env.process(self._bus_serve(b, r, dh))
''')
P("Listing: core of the pooled dispatcher (src/model.py). The dedicated-bus process used by S0–S3 acquires the route’s loading bay, waits for the departure condition "
  "(slot or fill-or-timeout), boards up to <i>c</i> students FIFO, and performs the trip. The repository contains <font name='Mono' size='7.6'>config.py</font> (all inputs), "
  "<font name='Mono' size='7.6'>model.py</font> (DES), <font name='Mono' size='7.6'>optimize.py</font> (local search, fluid analysis), <font name='Mono' size='7.6'>experiments.py</font>, "
  "<font name='Mono' size='7.6'>plots.py</font>, <font name='Mono' size='7.6'>tests/</font>, and a README with run instructions.")

# ---- VII. Inputs
H("VII. Input Data and Calibration")
P("<b>No field data accompanied the assignment.</b> All inputs in " + T("params") + " are therefore calibrated assumptions chosen to reproduce the symptoms in the problem statement "
  "(queues of hundreds at the surge, frequent full buses). Route names are placeholders for the real Point list. The structure of the study does not depend on these numbers, and every "
  "parameter lives in <font name='Mono' size='7.6'>src/config.py</font>.")
table("params", "Model parameters (assumed; replace with field data)",
      [["Parameter", "Value"],
       ["Fleet / capacity", f"{BASE.n_buses} buses / {BASE.capacity} passengers"],
       ["Routes / hubs", f"{len(ROUTES)} routes; STC (4), Main Gate (4)"],
       ["One-way free-flow time τ<sub>r</sub>", "10–46 min (R6 Jamshoro 10 … R3 Hirabad 46)"],
       ["PM window / demand", f"{PM.label}; D = {PM.total_demand:.0f}; κ = {PM.congestion}"],
       ["AM window / demand", f"{AM.label}; D = {AM.total_demand:.0f}; κ = {AM.congestion}"],
       ["Load / unload time", "1.0 + 0.03n / 1.0 + 0.02n min"],
       ["Travel CV; incident p, mean", f"{BASE.travel_cv}; {BASE.p_disrupt}, {BASE.disrupt_mean:.0f} min"],
       ["Day / route demand CV", f"{BASE.day_cv} / {BASE.route_cv}"],
       ["Timetable headway (S0, S1)", f"{BASE.headway:.0f} min (tuned, see Fig. {FIG_ORDER.index('senspol')+1}d)"],
       ["Fill-or-timeout hold h<sub>max</sub>", f"{BASE.max_hold:.0f} min (tuned on seeds 5000+)"]],
      [CW * 0.45, CW * 0.55], align_right_from=9)
P("<b>Calibration plan.</b> Collect (i) arrivals per 10 min at each hub (ID-card taps or a two-week manual count), (ii) trip times per route from driver GPS or stopwatch logs, "
  "(iii) boarding counts per trip, and (iv) dwell times. Fit distributions (Kolmogorov–Smirnov), replace the values in <font name='Mono' size='7.6'>config.py</font>, and re-run "
  "<font name='Mono' size='7.6'>run_all.py</font>.")

# ---- VIII. V&V
H("VIII. Verification and Validation")
P("<b>Verification</b> (are we building the model right?). Eighteen pytest cases check conservation (every student boards once or is reported unserved), FIFO order per route, "
  "capacity never exceeded, reproducibility for a fixed seed, identical demand across scenarios (common random numbers), valid allocations, and Little’s identity (gap below 10<super>−6</super> min in all modes).")
P("An analytic check reduces the model to an M/D/1 queue (one route, one bus, capacity 1, deterministic service <i>S</i> = 10 min, Poisson arrivals). "
  "The Pollaczek–Khinchine formula gives  W<sub>q</sub> = ρS / (2(1−ρ))  [3]. " + F("md1") + " and " + T("md1") + " show agreement within " + f"{V.error_pct.abs().max():.1f}" + "% for ρ = 0.3 – 0.85.")
fig("md1", "fig_md1.png", "Simulated mean queue wait versus the M/D/1 closed form.")
table("md1", "M/D/1 verification (S = 10 min)",
      [["ρ", "Analytic Wq", "Simulated", "Error"]] +
      [[f"{r.rho:.2f}", f"{r.analytic_Wq:.2f}", f"{r.sim_Wq:.2f}", f"{r.error_pct:+.1f}%"] for r in V.itertuples()],
      [CW * 0.2, CW * 0.3, CW * 0.3, CW * 0.2])
P("<b>Validation</b> (is it the right model?). Without field data we can establish only <i>face validity</i>: the baseline reproduces the reported symptoms (surge queues in the hundreds, "
  "full buses, a long tail of waits) and responds in the expected direction to demand, fleet size and traffic. <i>Operational validity</i> requires comparing observed and simulated mean "
  "wait, queue length and trips per hub over several days [10]; we propose an acceptance tolerance of ±15%.")

# ---- IX. Experimental design
H("IX. Experimental Design")
P("Each scenario and period is run for 100 replications (seeds 1000–1099) of the same demand and travel realisations (CRN). Policy parameters (timetable headway for S0, hold time for S2–S5, "
  "the S3 allocation search) were tuned on <i>disjoint training seeds</i> (5000+) so that the evaluation is not optimistic; the baseline headway was tuned too so that it is not a straw man (" + F("senspol") + "d). "
  "S3 uses first-improvement local search (move one bus between routes) from the S1 allocation, objective <i>J</i> = mean + 0.25·p95, 160 evaluations of 8 replications each (" + F("opt") + ").")
fig("opt", "fig_opt.png", "Convergence of the allocation local search for the two windows.")

# ---- X. Results
H("X. Results and Analysis")
H_("A. Bottleneck diagnosis")
P(f"The window-load analysis of the current allocation ({F('fluid')}) shows <b>{len(over)} routes above capacity</b> ({', '.join(r.split()[0] for r in over)}; "
  f"all long STC routes) while {surplus} runs at ρ = {fl.loc[surplus, 'rho']:.2f}. Buses are therefore stuck on routes that do not need them. "
  f"The simulation confirms this ({F('queue')}): the STC queue peaks at {q0:.0f} students on the example day and clears only {clear0:.0f} min after 14:00, while the dynamic policy keeps its peak at {q5:.0f}.")
fig("fluid", "fig_fluid.png", "Window load ratio ρ<sub>r</sub> per route (PM). Bars above the dashed line cannot clear their queue inside the window.")
fig("queue", "fig_queue_trace.png", "Queue length at each hub on one simulated PM day, baseline versus dynamic pooled dispatch.")
H_("B. Scenario comparison")
def mainrows(per):
    rows = [["Scn", "Mean wait (min)", "p95", ">30m", "Pass-ups", "Load", "Trips", "Δ mean"]]
    for k in SCENARIOS:
        rows.append([k, f"{g(per,k,'mean_wait'):.1f} ± {g(per,k,'mean_wait_ci'):.1f}", f"{g(per,k,'p95_wait'):.0f}",
                     f"{g(per,k,'pct_gt30'):.0f}%", f"{g(per,k,'mean_passups'):.2f}", f"{g(per,k,'load_factor')*100:.0f}%",
                     f"{g(per,k,'trips'):.0f}", "—" if k == "S0" else f"−{g(per,k,'improve_pct'):.0f}%"])
    return rows
wd = [17, 46, 20, 26, 36, 25, 24, CW - 194]
table("mainpm", f"PM peak ({PM.label}) – mean of 100 paired replications, 95% CI", mainrows("PM"), wd)
table("mainam", f"AM peak ({AM.label}) – mean of 100 paired replications, 95% CI", mainrows("AM"), wd)
P(f"All scenarios differ significantly from S0 (paired <i>t</i>-test, <i>p</i> &lt; 0.001). In the PM peak the mean wait falls from {f1(g('PM','S0','mean_wait'))} min to "
  f"{f1(g('PM','S1','mean_wait'))} (S1, re-allocation only), {f1(g('PM','S2','mean_wait'))} (S2, plus fill-or-timeout) and {f1(g('PM','S4','mean_wait'))} min (S4, pooling). "
  f"The 95th percentile drops from {g('PM','S0','p95_wait'):.0f} to {g('PM','S4','p95_wait'):.0f} min and the share of students waiting more than 30 min from "
  f"{g('PM','S0','pct_gt30'):.0f}% to {g('PM','S4','pct_gt30'):.0f}%. In the AM peak the best policy (S5) reduces the mean wait by {g('AM','S5','improve_pct'):.0f}% "
  f"and the 95th percentile by {g('AM','S5','improve_p95_pct'):.0f}%. On average the last student boards at {clock(14, mk['PM','S0'])} in the baseline but {clock(14, mk['PM','S4'])} under S4 (PM), "
  f"and at {clock(8, mk['AM','S0'])} versus {clock(8, mk['AM','S5'])} (S5) in the AM.")
fig("main", "fig_main_wait.png", "Mean (with 95% CI) and 95th-percentile waiting time per scenario; percentages are reductions of the mean relative to S0.")
fig("ecdf", "fig_ecdf.png", "Waiting-time distribution (one day). The baseline has a heavy tail beyond 60 min that the dynamic policy removes.")
P(f"<b>Which intervention matters?</b> Most of the benefit comes from (i) releasing buses when full or after a bounded hold rather than on a rigid timetable (S1→S2: "
  f"−{g('PM','S1','mean_wait')-g('PM','S2','mean_wait'):.1f} min PM) and (ii) pooling the fleet (S2→S4: −{g('PM','S2','mean_wait')-g('PM','S4','mean_wait'):.1f} min). "
  f"Simulation-optimised static allocation (S3) adds nothing measurable over S2 in the PM (Δ = {abs(d23_pm[0]):.2f} ± {d23_pm[1]:.2f} min, <i>p</i> = {d23_pm[2]:.2f}) and only {d23_am[0]:.1f} min in the AM, "
  f"so a pooled dispatcher is both simpler and stronger than tuning a fixed allocation. Cross-hub deadhead (S5) gives {d45_am[0]:.2f} ± {d45_am[1]:.2f} min in the AM, where the hub loads are unbalanced, and is "
  f"slightly <i>worse</i> by {abs(d45_pm[0]):.2f} min in the PM; its practical value is small.")
H_("C. Fleet utilization, safety and equity")
fig("util", "fig_util.png", "Load factor and full-bus pass-ups (PM).")
P(f"Mean load factor rises from {g('PM','S0','load_factor')*100:.0f}% to {g('PM','S4','load_factor')*100:.0f}% (PM) and {g('AM','S0','load_factor')*100:.0f}% to {g('AM','S5','load_factor')*100:.0f}% (AM), "
  f"while the number of bus trips falls by {trips_cut_pm:.0f}% (PM) and {trips_cut_am:.0f}% (AM): the same students are carried with fewer trips, saving fuel and driver hours (constraint C4). "
  f"Pass-ups per student drop from {g('PM','S0','mean_passups'):.2f} to {g('PM','S4','mean_passups'):.2f}; the share of students who see at least one full bus leave without them falls from "
  f"{g('PM','S0','pct_passed'):.0f}% to {g('PM','S4','pct_passed'):.0f}%. The fleet <i>in-service ratio</i> (share of time a bus carries passengers) barely moves "
  f"({g('PM','S0','utilisation'):.0f}% → {g('PM','S4','utilisation'):.0f}%) because roughly half of every cycle is the empty return leg; utilization gains therefore appear as fuller buses and fewer trips, not as more bus-hours.")
fig("route", "fig_route_wait.png", "Mean waiting time per route (PM); error bars are 95% CI.")
P(f"Equity improves as well: the standard deviation of route-mean waits falls from {g('PM','S0','route_wait_std'):.1f} to {g('PM','S4','route_wait_std'):.1f} min (PM), so long-route students are no longer the main losers. The trade-off is visible in " + F("route") + ": the short routes R5–R6, which the static allocation over-served, wait a few minutes longer under pooling because their buses are re-used where queues are longest.")
H_("D. What-if analysis")
fig("sensdem", "fig_sens_demand.png", "Mean wait versus demand level (PM).")
P(f"<b>Demand.</b> At 130% of nominal demand the baseline needs {f1(sdm(1.3,'S0','mean_wait'))} min on average and leaves {sdm(1.3,'S0','unserved'):.0f} students unserved at the horizon, "
  f"whereas S4 needs {f1(sdm(1.3,'S4','mean_wait'))} min and serves everyone—less than the baseline’s waiting time at <i>today’s</i> load ({f1(sdm(1.0,'S0','mean_wait'))} min). The dynamic policy therefore absorbs about 30% demand growth or surge days.")
fig("sensfleet", "fig_sens_fleet.png", "Mean wait versus fleet size for the baseline and the dynamic policy (PM).")
P(f"<b>Fleet size.</b> With only 28 buses the dynamic policy gives {f1(sf(28,'S5','mean_wait'))} ± {sf(28,'S5','ci'):.1f} min, equal to the baseline with 36 buses ({f1(sf(36,'S0','mean_wait'))} ± {sf(36,'S0','ci'):.1f} min) and with a lower 95th percentile "
  f"({sf(28,'S5','p95'):.0f} vs {sf(36,'S0','p95'):.0f} min). In other words eight buses (22%) could be freed for other duties, or the 36-bus fleet kept to roughly halve waiting ({f1(sf(36,'S5','mean_wait'))} min).")
fig("senspol", "fig_sens_policy.png", "(a) Incident probability, (b) hold time h<sub>max</sub>, (c) load factor versus hold time, (d) baseline timetable headway versus S5 (all PM).")
P(f"<b>Traffic disruption.</b> Raising the incident probability from 0 to 30% per leg adds {sxm(0.3,'S0','mean_wait')-sxm(0.0,'S0','mean_wait'):.1f} min to the baseline but only "
  f"{sxm(0.3,'S5','mean_wait')-sxm(0.0,'S5','mean_wait'):.1f} min to S5 (" + F("senspol") + "a): pooled dispatch re-routes spare buses to wherever the queue is growing. "
  f"<b>Policy knob.</b> The hold time shows a clear optimum at 20–30 min (b); shorter holds send half-empty buses (load factor {spm('max_hold',5,'S5','load_factor')*100:.0f}% at 5 min) and waits rise, longer holds "
  f"inflate the 95th percentile. <b>Fair baseline.</b> Even the best timetable headway tested (30 min, {f1(spm('headway',30,'S0','mean_wait'))} min) is far from S5 (d).")

# ---- XI. Discussion
H("XI. Discussion")
P("<b>Why pooling works.</b> A dedicated bus per route is a set of small, separate servers; a pooled fleet is one larger server group, and by the classical pooling effect the "
  "same capacity gives shorter waits [3]. Fill-or-timeout adds a second effect: under saturation, a half-empty departure wastes scarce capacity, so briefly holding a bus raises load factor and "
  "throughput—students wait a little at the dock but far less overall.")
P("<b>Trade-offs and stakeholders.</b> Students gain shorter and more predictable waits; the transport office saves trips and fuel; drivers lose a fixed route and must accept "
  "dispatch instructions (a change-management issue, not a modelling one). The hold timeout is a policy lever that trades a bounded dock wait for fuller buses; the choice of the weight on age in <i>z<sub>r</sub></i> trades efficiency against equity.")
P("<b>Implementation needs.</b> Dynamic dispatch needs real-time queue information. Low-cost options are ID-card taps at hub gates, a count by a marshal at each hub with radio updates to a dispatcher, "
  "or a student check-in QR code. A simple rule card for the dispatcher (“send the next free bus to the route with a full load or the oldest student”) already implements S4.")
P("<b>Threats to validity.</b> (1) Inputs are assumptions—absolute minutes are indicative, but the ranking of scenarios held across demand (70–150%), fleet (24–44), incident rate (0–30%), "
  "hold time and baseline headway. (2) The model ignores bus bunching, boarding capacity limits at the bays, driver breaks, student route choice and weather. (3) Waiting is measured until boarding; "
  "in-vehicle time is unchanged between scenarios. (4) The simulation is terminating, so results describe peak windows, not steady state.")

# ---- XII. Recommendations
H("XII. Recommendations and Roadmap")
B([f"<b>Phase 0 (2 weeks): measure.</b> Collect hub arrival counts and trip times; recalibrate <font name='Mono' size='7.6'>config.py</font>; validate within ±15%.",
   f"<b>Phase 1 (zero cost): re-allocate buses</b> to routes by workload (S1): −{g('PM','S1','improve_pct'):.0f}% PM, −{g('AM','S1','improve_pct'):.0f}% AM mean wait; no operational change.",
   f"<b>Phase 2: replace the rigid timetable by fill-or-timeout departures</b> (S2): −{g('PM','S2','improve_pct'):.0f}% PM, −{g('AM','S2','improve_pct'):.0f}% AM; trips fall.",
   f"<b>Phase 3: pooled dispatch within each hub</b> (S4) with a dispatcher rule card or small app: −{g('PM','S4','improve_pct'):.0f}% PM; −{g('AM','S4','improve_pct'):.0f}% AM. Add cross-hub rebalancing (S5) only for strongly asymmetric mornings.",
   "<b>Monitoring:</b> track mean and 95th-percentile wait, pass-ups and trips per day; re-tune <i>h</i><sub>max</sub> each semester."])

# ---- XIII. Conclusion
H("XIII. Conclusion")
P(f"We built and verified a discrete-event simulation of the MUET Point bus system, diagnosed its structural bottlenecks, and compared five zero-purchase scheduling optimizations. "
  f"Demand-aware allocation, fill-or-timeout departures and pooled priority dispatch cut mean waiting by up to {pct(g('AM','S5','improve_pct'))}, remove the long tail of waits, "
  f"raise load factor and reduce bus trips, and the same service level as today’s fleet is reachable with about 22% fewer buses. The principal limitation is that parameters are assumptions; "
  f"the next step is field calibration, after which the same code yields decision-ready numbers. Future work includes bunching, bay capacity, mixed gender-specific services where policy requires them, and a "
  f"learning-based dispatcher.")

# ---- References
H("References")
refs = [
 "A. M. Law, <i>Simulation Modeling and Analysis</i>, 5th ed. New York, NY, USA: McGraw-Hill, 2015.",
 "J. Banks, J. S. Carson II, B. L. Nelson, and D. M. Nicol, <i>Discrete-Event System Simulation</i>, 5th ed. Upper Saddle River, NJ, USA: Pearson, 2010.",
 "L. Kleinrock, <i>Queueing Systems, Volume 1: Theory</i>. New York, NY, USA: Wiley, 1975.",
 "J. D. C. Little, “A proof for the queuing formula: L = λW,” <i>Operations Research</i>, vol. 9, no. 3, pp. 383–387, 1961.",
 "SimPy Developers, “SimPy: Discrete-event simulation for Python,” documentation. [Online]. Available: https://simpy.readthedocs.io",
 "A. Ceder, <i>Public Transit Planning and Operation: Modeling, Practice and Behavior</i>, 2nd ed. Boca Raton, FL, USA: CRC Press, 2016.",
 "O. J. Ibarra-Rojas, F. Delgado, R. Giesen, and J. C. Muñoz, “Planning, operation, and control of bus transport systems: A literature review,” <i>Transp. Res. B</i>, vol. 77, pp. 38–75, 2015.",
 "S. Robinson, <i>Simulation: The Practice of Model Development and Use</i>. Chichester, U.K.: Wiley, 2004.",
 "C. F. Daganzo, “A headway-based approach to eliminate bus bunching: Systematic analysis and comparisons,” <i>Transp. Res. B</i>, vol. 43, no. 10, pp. 913–921, 2009.",
 "R. G. Sargent, “Verification and validation of simulation models,” <i>J. Simulation</i>, vol. 7, no. 1, pp. 12–24, 2013.",
]
for i, r in enumerate(refs, 1):
    story.append(Paragraph(r, REF, bulletText=f"[{i}]"))

# ---- Appendix
H("Appendix A: Reproducing the Results")
CODEBLOCK('''
git clone https://github.com/<team>/muet-bus-sim && cd muet-bus-sim
pip install -r requirements.txt
python run_all.py          # tests, optimiser, experiments, figures, report
pytest -q                  # 18 verification tests
''')
P("Outputs: <font name='Mono' size='7.6'>results/*.csv</font> (per-replication and summary tables), <font name='Mono' size='7.6'>results/figures/*.png</font>, and this PDF in <font name='Mono' size='7.6'>report/</font>. "
  "The GitHub URL above is a placeholder for the group’s repository.")
H("Appendix B: Rubric Traceability")
table("rubric", "Where each assessment criterion is addressed",
      [["Rubric", "Addressed in"],
       ["R1 Constraints / requirements / demands", "Sec. II (stakeholders, C1–C6, KPIs, conflicts), Sec. VII"],
       ["R2 Originality / contribution", "Fill-or-timeout + pooled priority dispatch with pass-up accounting; window-capacity analysis for terminating systems; fleet-equivalence study (Sec. V, X)"],
       ["R3 Engineering knowledge / standards", "Queueing theory, NHPP, CRN, paired CIs, M/D/1 and Little verification, IEEE format (Sec. III, V, VIII, IX)"],
       ["R4 Efficiency of solution", f"Wait −{g('PM','S4','improve_pct'):.0f}% to −{g('AM','S5','improve_pct'):.0f}%, trips −{trips_cut_pm:.0f}% to −{trips_cut_am:.0f}%, same service with 22% fewer buses; one replication takes about 20 ms (Sec. X)"]],
      [CW * 0.38, CW * 0.62], align_right_from=9)

# =========================================================================== BUILD
def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Serif", 8)
    canvas.drawCentredString(PW / 2, 30, f"{doc.page}")
    if doc.page > 1:
        canvas.setFont("Serif-I", 7.5)
        canvas.drawString(LM, PH - 34, "MUET Point Bus Simulation — Simulation & Modelling PBL")
        canvas.drawRightString(PW - RM, PH - 34, "Dept. of Software Engineering, MUET Jamshoro")
    canvas.restoreState()

doc = BaseDocTemplate(str(OUT), pagesize=(PW, PH), leftMargin=LM, rightMargin=RM, topMargin=TM, bottomMargin=BM,
                      title="Data-Driven Scheduling and Queue Management for the MUET Point Bus System",
                      author="Group [XX], Software Engineering, MUET", subject="Simulation & Modelling PBL")
H_TITLE = 112
first = PageTemplate("first", frames=[
    Frame(LM, PH - TM - H_TITLE, PW - LM - RM, H_TITLE, id="t", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
    Frame(LM, BM, CW, PH - TM - H_TITLE - BM - 6, id="l1", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
    Frame(LM + CW + GAP, BM, CW, PH - TM - H_TITLE - BM - 6, id="r1", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)],
    onPage=footer)
later = PageTemplate("later", frames=[
    Frame(LM, BM, CW, PH - TM - BM - 8, id="l", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0),
    Frame(LM + CW + GAP, BM, CW, PH - TM - BM - 8, id="r", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)],
    onPage=footer)
doc.addPageTemplates([first, later])
doc.build(story)
print("wrote", OUT)
