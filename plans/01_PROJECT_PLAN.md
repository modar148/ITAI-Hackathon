# Smart scooter rebalancing — common project plan
**Hackathon | 5 developers | frozen integration contract v1**

Read this file plus your assigned task file before coding. The benchmark format and interfaces below are authoritative for all branches. This is a proposed design, not measured performance.

## 1. Problem and success criteria

Given a weighted directed city graph, 150–200 scooters, 2–5 initially empty vans of capacity 10, station current/target stocks, a traffic period, a deadline, and timed road closures, decide station visits and pickup/drop quantities, find traffic-aware paths, and replan as roads close. Deliver a working visual simulation and benchmark evidence.

- Hard constraints: no negative stock, no negative or over-capacity van load, no closed-edge entry, no teleporting, deadline respected. Full success requires every station at target, all vans empty, all stops served.
- Primary quality metric among complete valid plans: total distance (km). Secondary: makespan (max van elapsed minutes). Report both, not their sum. Also report unmet target, reroutes, runtime, and completion rate.
- A* finds fastest paths under the current traffic snapshot. Greedy builds a feasible candidate; simulated annealing improves station assignment and visiting order. This is a heuristic for the combined routing problem, not a proof of global optimality.
- No forecasting, scooter rider simulation, charging management, real maps, databases, auth or network APIs in the MVP. Targets are provided by the benchmark; recharging is automatic and loading/unloading instantaneous. No return to depot.
- Mid-run replan the path to the next station. Global reassignment after closure is optional future work, not an MVP dependency.

## 2. Source of truth: benchmark v2

The uploaded `benchmarks_v2.zip` contains 1,000 JSON cases: 331 easy (8 nodes, 2 vans), 330 medium (24 nodes, 3 vans), 330 hard (64 nodes, 5 vans), and 9 controls (5 nodes). It includes `benchmark.py`, `generate.py`, `test_benchmark.py`, `manifest.json`, `reference/`, and `results/baseline.csv`. The supplied baseline CSV records all 1,000 greedy cases complete; no-op completes 1. These are provided baseline results, not our own measurements.

Extract as `benchmarks_v2/` at repo root. Do not modify its evaluator, cases, reference answers or baseline CSV; don't use saved greedy solutions as our algorithm. README's example paths use `benchmarks/`; actual archive folder is `benchmarks_v2/`.

Exact input fields:
- `version: 2`, `id`, `difficulty`, `period`, `day_type: weekday`, `deadline_minutes`, `distance_model: weighted_graph`, optional metadata.
- `nodes: [{id, x_km?, y_km?}]`; coordinates may be absent.
- `edges: [{id, from, to, distance_km, travel_minutes: {morning, daytime, evening, night}}]`. Reverse road is a different directed edge. Intersection need not be a station.
- `stations: [{id, node_id, available, target}]`; total available = total target.
- `trucks: [{id, start_node_id, capacity, initial_load}]`.
- `events: [{at_minute, edge_ids}]`, permanent closures in this version. At the same timestamp closures apply before new edge entries. Vans already traversing a newly closed edge may finish it. Fixed `period` throughout a case; no period roll-over.
- Deadline is elapsed minutes from start. Maximum windows: morning 180, daytime 420, evening 300, night 540. Use case's actual deadline.

Stop-plan/official export schema:
```json
{"routes":[{"truck_id":"v0","stops":[
  {"station_id":"a","pickup":6},
  {"station_id":"d","drop":6,"edge_ids":["A_X","X_C","C_D"]}
]}]}
```
`pickup`/`drop` default to zero; drop happens before pickup. `edge_ids` when present is the exact path from previous stop/start to this stop; empty list is valid for same-node stops. The internal stop plan MUST omit edge_ids (only simulator attaches actual paths). Emit a route for every truck, even idle ones. No extra keys in evaluator solution JSON. The official evaluator automatically routes stops if `edge_ids` omitted; that mode is ONLY for baseline comparison/debug, not proof our A* works. Our successful export specifies actual `edge_ids` for every stop.

## 3. Algorithm design

**Task 1 — A*:** use `f=g+h` with travel minutes as g. Safe heuristic with coordinates: straight-line distance times minimum across directed edges of (edge minutes / coordinate displacement), ignoring zero displacement. If coordinates incomplete or no positive bound, h=0. Track best pair (minutes, km) and tie-break by shorter km, use stable deterministic traversal. Because h lower-bounds minutes, continue processing entries with f <= best goal minutes (within numerical tolerance) to handle distance ties. Cache by source, target, closed set (case and period fixed in instance). No lookahead to future closure events.

**Task 2 — greedy + insertion:** balances `available-target`; use positive supply and negative demand. Build capacity-sized jobs, selecting source, deficit, truck and quantity based on incremental travel cost and deadline. Start with adjacent pickup/drop pairs (loads reset to zero between jobs). Try cheapest feasible insertion of whole pairs into route boundaries, minimizing added km with finish time as tie-break or deadline guard. Track residual balance globally and allow repeated trips. Stop cleanly if no feasible move. All station targets are known, not predicted. No shared stock race if only surpluses are picked and only deficits receive at most their deficit.

**Task 3 — simulated annealing:** optimize copies of the initial stop plan. Neighborhoods relocate a complete pickup/drop pair, swap pairs, or re-pair destinations of equal-quantity jobs on different routes; optional interleaving with capacity validation. Start from complete candidate whenever possible, preserve total station changes, reject infeasible plans. Static scoring via injected A* with no closed roads, comparing distance and makespan. Use `C = distance_km + 0.02 * makespan_minutes` as search energy (0.02 km/min is a chosen tuning parameter, not a requirement); keep the best candidate by lexicographic distance then makespan. Accept worsening moves with `exp(-delta/T)`, geometric cooling, seeded RNG and bounded iteration/time budget. Optional hill climbing for comparison. No closure lookahead. Return the best statically feasible candidate (including the original greedy plan); if the greedy plan is incomplete, return it unchanged for the MVP. The runner selects the requested method before executing events. Static scoring cannot guarantee dynamic deadline feasibility.

**Task 4 — discrete event simulation:** independent trucks run concurrently on a priority queue of arrival/decision times, tie-break by truck ID. Apply due closures before dispatch; when an edge is entered it is committed until arrival. At each junction compare cached remaining path with new closed set, and re-run A* if needed. Apply drop then pickup and check stock/load. Keep actual traversal and visit logs. Do not mutate input. If blocked/unreachable or deadline cannot be met, stop that truck at its current node and mark unserved stops; never invent travel or drop. Emit evaluator-compatible metrics and successful explicit paths. This is a model of execution, not vehicle motion control.

**Task 5 — visualizer:** local Streamlit+Plotly dashboard showing directed roads, congestion/closures, current and target scooter stocks, van location/load/routes and animation timeline. Use the actual simulator trace for playback. Demo automatic closure at minute 1 on `edge_closure_detour` and provide a control to inject a new closure at a chosen future minute into a copy of the input and run again (greedy mode, same deterministic dispatch plan). Label rerun as replay from start; never pretend the replay is a live intervention on already-completed simulation.

Course links: Week 5 slides 31–36 greedy, 37–57 hill climbing; Week 6 slides 4–13 simulated annealing, 14–24 A*; Tutorial 6 slide 5 lists cheapest insertion and slides 10–13 cover simulated annealing for TSP; Week 3 slides 9–10 PEAS. Our fleet-specific insertion, scoring and event model are engineering adaptations. Week 14 slides 21–25 define brief and outputs.

## 4. Foundation: repository tree and ownership

Build once on `main` before branching. Each task only edits its owned directory and its own test subdirectory. Shared contract changes require the lead's approval and a common patch merged first, not competing branch edits.

```
benchmarks_v2/             # supplied data, read-only
core/                     # foundation only
  __init__.py
  contracts.py
  io.py
  testing.py              # deterministic fakes, fixtures, no real solver
routing/                  # Task 1
  __init__.py
  astar.py
allocation/               # Task 2
  __init__.py
  greedy.py
optimization/             # Task 3
  __init__.py
  annealing.py
simulation/               # Task 4
  __init__.py
  engine.py
visualizer/               # Task 5
  __init__.py
  app.py
tests/
  core/                   # foundation
  routing/
  allocation/
  optimization/
  simulation/
  visualizer/
main.py                   # foundation orchestration; lead owns
run_benchmarks.py          # foundation benchmark harness; lead owns
requirements.txt
README.md
.gitignore
plans/                    # these Markdown documents
outputs/                  # ignored generated results
```

Python 3.11+; standard library core (`dataclasses`, `heapq`, `math`, `random`, `json`, `csv`, `pathlib`). Dependencies pytest, Streamlit, Plotly. No solver libraries. Use type hints and short comments explaining non-obvious algorithms. Each task may add files within its directory. Foundation creates stubs with exact signatures and fake implementations in `core/testing.py`.

## 5. Frozen Python contracts (copy exactly into foundation)

`core/contracts.py`:
```python
from dataclasses import dataclass
from typing import Protocol, Any

Case = dict[str, Any]
Plan = dict[str, Any]   # exact routes/stops shape above, no edge_ids internally
EPS = 1e-9

@dataclass(frozen=True)
class PathResult:
    edge_ids: tuple[str, ...]
    minutes: float
    distance_km: float

class PathFinder(Protocol):
    def __call__(self, source: str, target: str,
                 closed: frozenset[str] = frozenset()) -> PathResult | None: ...

@dataclass(frozen=True)
class SimulationResult:
    solution: Plan | None  # explicit path export if all stops served; else None
    metrics: dict[str, Any]
```
Treat all inputs as read-only. Functions return new objects. For `source==target`, return empty path with zero costs; unreachable returns None.

Public module APIs:
```python
# routing/astar.py
class RoadRouter:
    def __init__(self, case: Case) -> None: ...
    def path(self, source: str, target: str,
             closed: frozenset[str] = frozenset()) -> PathResult | None: ...

# allocation/greedy.py
def build_plan(case: Case, path: PathFinder) -> Plan: ...

# optimization/annealing.py
def optimize(case: Case, initial: Plan, path: PathFinder, *,
             seed: int = 42, iterations: int = 500,
             time_budget_s: float = 2.0) -> Plan: ...

# simulation/engine.py
def simulate(case: Case, plan: Plan, path: PathFinder) -> SimulationResult: ...

# main.py
def solve_case(case: Case, *, method: str = "optimized",
               seed: int = 42, iterations: int = 500,
               time_budget_s: float = 2.0) -> SimulationResult: ...
```

No direct imports between owned modules; inject `RoadRouter(case).path` through the caller. Exception policy: bad input or malformed plan -> ValueError; algorithmically unreachable case -> incomplete result/plan, not crash. Stubs -> NotImplementedError. Do not modify shared data in place. `core/io.py` provides `load_case(path) -> Case`, `load_json(path) -> dict`, `write_json(path, value) -> None`, `evaluate_official(case, solution) -> dict` using unchanged benchmark. Use UTF-8/UTF-8-sig for reading. `core/testing.py` provides `detour_case() -> Case`, `detour_plan() -> Plan`, `fake_path_for(case) -> PathFinder` (independent Dijkstra or fixture lookup), `fake_simulate(case, plan, path) -> SimulationResult` (official evaluator-backed test double, explicitly not our simulator). Fake modules are only for tests or smoke mode.

### Trace contract (simulator -> visualizer / benchmark harness)

`SimulationResult.metrics` follows the official evaluator's fields:
```
unmet_target: int
target_coverage: float
makespan_minutes: float
distance_km: float
vehicle_minutes: float
reroute_count: int
complete: bool
final_stock: {station_id: int}
routes: [
  {truck_id, edge_ids: [str],
   traversals: [{edge_id, depart_minute, arrive_minute}],
   visits: [{station_id, at_minute, pickup, drop, load_after, edges_traversed}],
   minutes: float, distance_km: float, load: int,
   reroutes: [{at_minute, node_id, station_id, closed_edge_ids: [str],
               new_edge_ids: [str] | null}],
   unserved_stops: [station_id]}
]
```
May add `failure_reason` (string or null) at top of metrics. Do not put trace fields inside solution. Every truck has one trace entry (including idle). If all stops served but targets not met, still export the valid explicit stop plan with `complete=false`. If there are unserved stops, return `solution=None`; save diagnostic trace but do not submit a misleading complete solution. Official evaluator may reject a path that exceeds deadline; our simulator should never depart into an edge whose arrival exceeds deadline. Do not compare reroute counts between explicit official replay (which cannot infer our replan decisions) and our actual trace; compare physical results and visit/traversal logs.

## 6. Orchestration, CLI and output

`solve_case`: create router, build initial greedy plan, optionally optimize, then simulate the selected stop plan. The requested method is fixed before simulation; do not choose a route based on future closures or reference answers. In optimized mode, the optimizer itself keeps the greedy incumbent and can return it if no static improvement exists. Verify any explicit candidate via official evaluator; a mismatch is a validation failure (raise ValueError with details), not a successful result. A returned result with explicit solution has passed official verification; solution=None is unverified diagnostic output. Compare physical fields (complete, final_stock, loads, distance, makespan, vehicle_minutes, actual traversals and visits) within 1e-6 for floats; reroutes are excluded from equality. No official greedy fallback disguised as our algorithm. Run both methods separately in the benchmark harness, not as an oracle that selects the better result after observing closures. `method=greedy` bypasses optimization entirely.

CLI (run from repository root):
```bash
python -m pip install -r requirements.txt
python main.py --smoke
python main.py --case benchmarks_v2/cases/edge_closure_detour.json --method optimized --output outputs/demo
python main.py --case benchmarks_v2/cases/edge_closure_detour.json --method greedy --output outputs/demo_greedy
python run_benchmarks.py --limit-per-group 3 --seed 42 --output outputs/benchmarks.csv
python run_benchmarks.py --all --seed 42 --iterations 500 --time-budget-s 2 --output outputs/full.csv
python -m streamlit run visualizer/app.py
python -m pytest -q
python -m unittest discover -s benchmarks_v2 -p "test_*.py" -v
```
`main.py` output directory: `solution.json` when explicit export exists, `trace.json` (metrics always), `summary.json` (method, verification status, solver runtime). Remove stale solution.json when no export. `run_benchmarks.py` runs our greedy and optimized separately per case, includes supplied baseline metrics joined by case_id, and records status/error rather than aborting suite. Limit mode includes ALL 9 edge cases plus first N sorted cases per (difficulty, period); full mode includes all 1,000. Record actual sample size and seed. Both iteration and wall-clock caps configurable; for reproducible comparisons disable wall-clock cap via `time_budget_s=0` and fix iterations/seed (runtime measured separately).

Report columns: case_id, difficulty, period, method, status, verified, complete, unmet_target, distance_km, makespan_minutes, vehicle_minutes, reroute_count, runtime_ms, error. Separate aggregate by group: completion/verification rates, means/medians of distance and makespan on shared complete valid cases only, % improvement over supplied greedy and own greedy, average/median runtime. No fabricated results. Count errors and incomplete cases. Preserve baseline source and never overwrite it.

## 7. Team workflow / timebox

| Task | Branch | Deliverable |
|---|---|---|
| 1 | `task/astar` | A* router + tests |
| 2 | `task/greedy` | Greedy allocation/insertion + tests |
| 3 | `task/annealing` | SA optimizer + tests |
| 4 | `task/simulation` | Dynamic simulator + tests |
| 5 | `task/visualizer` | Dashboard + tests/demo |

Lead runs foundation prompt now, verifies smoke/tests, commits common base to private GitLab main. All five branch from that commit; nobody waits for another module because dependencies are injected and test doubles supplied. Each developer receives this plan and only their task plan, and runs its targeted tests before opening merge request. All five may read the entire repo but only edit owned files. Use `git switch -c task/...` on base; no force push. Lead merges 1,2,3,4,5 (order is for easier integration, not a development dependency), runs full tests and fixes only actual integration errors. If one module lags, prioritize greedy + A* + simulator + visualizer; allow CLI greedy mode without calling optimizer. Never use a fake in defense.

Relative schedule from now: 0–45 min foundation; next 3–4 h parallel MVP; reserve 1–2 h integration and edge cases; then sample/full benchmarks as time permits, presentation and demo rehearsal. Start slides early; do not wait for full-suite completion. Lecture 14 deadlines: team allocation PDF Dec 2 19:00, presentation Dec 3 08:50, defense from Dec 3 11:00 (times as announced). Plan around actual remaining time.

## 8. Acceptance and defense checklist

- Run all 9 provided control cases; compare official evaluator and own explicit path results for successful exports. Use supplied reference stop plans to isolate routing/simulator tests (not as algorithm outputs). Reference metrics are for those particular plans, not a universal optimum.
- `edge_closure_detour` reference plan: v0 A_X -> X_C -> C_D; v1 B_D. Closure at 1, reroute at 2; 8 min makespan, 4.9 km, zero unmet, one own reroute. Compare with no-closure reference path (4 min, 3.5 km).
- Check balanced case, repeated trips, period-dependent path, closure during edge and exactly at arrival, no reachable path, insufficient load, deadline, and multi-van parallelism.
- Demo shows allocation, ordered station visits, concrete road paths, closure and replanning, final metrics and station target satisfaction. Record own benchmark evidence; explain greedy, A*, SA and tradeoffs.
- Presentation (Week 14 slides 17–20): member responsibilities/individual contributions (inactive members if any), algorithm explanation, pros/cons, future work, benchmark results, GitLab source link, other teams' extra functionality if used. Private repo until deadline, public afterwards. 10 min presentation + 5 min Q&A; working prototype demonstration mandatory.
- Limitations to state: fixed demand targets, no loading time/charging model, fastest-leg routing vs globally shortest-distance fleet tradeoff, SA no global optimum guarantee, no global reassignment after closures in MVP, static planning vs dynamic execution.
