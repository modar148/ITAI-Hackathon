# Task 2 — Greedy allocation and route construction
**Branch:** `task/greedy` | **Own:** `allocation/`, `tests/allocation/`

## Mission
Turn station surplus/deficit into a feasible fleet stop plan with capacity-safe repeated trips. Read `01_PROJECT_PLAN.md` first. Use the injected PathFinder; do not import the real A* module or wait for Task 1.

## Public API
```python
# allocation/greedy.py
def build_plan(case: Case, path: PathFinder) -> Plan: ...
```
Use exact benchmark stop-plan fields. Emit all trucks including idle. No `edge_ids`, no extra keys. No mutation of `case`; path inputs are node IDs, stop inputs are station IDs.

## Implementation plan
1. Index stations and trucks. Compute `balance[s]=available-target`. Positive means supply, negative means deficit; total balance zero for valid cases. Initial plans contain no stops. Track each truck's route of jobs `(source_station, dest_station, count)` in execution order.
2. Start with empty routes and use greedy selection. For a selected deficit (largest magnitude first, tie by ID), enumerate positive surplus stations, trucks and insertion positions at boundaries between existing jobs. Each candidate job has `q=min(supply, deficit, capacity)`; if budget tight, restrict to append candidates and best few insertions. Path cost from prior endpoint to pickup, pickup to drop, then next job's pickup (if any), minus replaced leg. A truck's first leg starts at its own `start_node_id`. Never add a fictitious return to depot.
3. Use injected `path(..., frozenset())` for static planning; future closures are unknown. Compute incremental minutes and km, reject unreachable legs and routes whose estimated finish exceeds deadline. Choose smallest added km per scooter, then estimated completion time (or a small documented makespan-balancing penalty), then stable IDs. Prefer candidates that allow all transfers. If no candidate for a deficit, try other deficits; terminate if no progress anywhere.
4. Commit best insertion; decrement supply, increase negative balance by q. Every job is pickup followed immediately by drop, so each truck starts/ends job empty and never exceeds capacity. Do not reserve more than remaining surplus or allocate more than remaining deficit. Repeat until balances are zero or no feasible move.
5. If initial greedy stalls, optional inexpensive second construction with earliest-delivery-first ranking; retain more complete candidate, then shorter static distance. No use of saved official greedy routes or future closures. If infeasible, return the partial valid stop plan instead of lying or looping.
6. Serialize each job into `{"station_id": source, "pickup": q}`, `{"station_id": dest, "drop": q}`. Keep the pair boundaries intact for Task 3; no combining stops in MVP. All quantities Python integers.

## Tests / independent acceptance
Use `core.testing.fake_path_for(case)`; it is a test dependency, never the runtime planner.
- Balanced case: all routes empty; no unnecessary movements.
- Single transfer, multiple trips (>10), two vans at different starts, and multiple surplus/deficit stations. Check per-truck load prefix and final load, global station net deltas, no negative stock, deadline estimated.
- Use `edge_capacity_multiple_trips.json`, `edge_parallel_vans.json` and small sample across groups. Run `core.io.evaluate_official(case, plan)` in automatic mode to validate complete/partial outcomes, not to choose paths during construction.
- Unreachable graph or tiny deadline: returns finite partial plan, no infinite loop. Same seed-independent input returns same result; no mutation.
- Hand-made insertion example: show inserting a whole pair between existing jobs can reduce added distance compared with appending; check exact arithmetic. Include at least one test where different station IDs map to same node.
- Run `python -m pytest tests/allocation -q`; report measured results, including any incomplete cases.

## Done
Pure module, no dependency on another task. Open MR with a concise greedy/insertion explanation and test results. Explain how repeated jobs satisfy capacity, why greedy is not globally optimal and how a deadline can prevent complete allocation.

Course source: Week 5 slides 31–36 greedy; Tutorial 6 slide 5 lists cheapest insertion. Pair-based adaptation is our design.
