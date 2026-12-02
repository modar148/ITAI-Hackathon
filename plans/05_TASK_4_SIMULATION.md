# Task 4 — Parallel simulation and dynamic replanning
**Branch:** `task/simulation` | **Own:** `simulation/`, `tests/simulation/`

## Mission
Execute any internal stop plan on the city graph with real event timing. Produce a complete trace for visualization and actual explicit edge paths for the official evaluator. Read `01_PROJECT_PLAN.md` for exact schema and constraints. Use injected path callable; no dependency on real A* or allocation modules.

## Public API
```python
# simulation/engine.py
def simulate(case: Case, plan: Plan, path: PathFinder) -> SimulationResult: ...
```
Return `SimulationResult(solution, metrics)` per frozen contract. Do not wrap the official evaluator as the actual simulator. It is the independent checker only.

## Implementation plan
1. Index roads, stations, trucks; validate plan shape, IDs, nonnegative integer pickup/drop, and no internal `edge_ids`. Missing truck entries may be rejected per internal contract; initialize all trucks including idle. Initialize shared stock, ordered closure events, global closed set, per-truck current node, load, elapsed time, stop index, remaining planned leg, actual leg edge list, traversal/visit/reroute logs.
2. Use `heapq` of `(next_decision_minute, truck_id)` initialized at 0. A popped truck is at its node and free to act; apply all due events (`at_minute <= t + EPS`) before any new edge entry. If a truck is already on an edge when closure occurs, its scheduled arrival remains unchanged. Process simultaneous actions in ascending truck ID; instantaneous consecutive stops for a truck can be processed together (official semantics).
3. At a stop, if already at station and leg finished: validate `drop <= load`, `pickup <= stock + drop`, and `0 <= load-drop+pickup <= capacity`. Apply drop then pickup, append visit with cumulative edges_traversed, attach actual leg edge IDs to that stop's explicit output (empty list for same node), advance stop index. Keep all other vans' stocks shared. If no stops remain, record finish time and do not advance idle time.
4. For a new leg use `path(node, target, closed)`. If a later closure intersects the remaining planned edges at the next decision point, log a reroute (minute, node, station, relevant closed IDs, new path or null) and call path again with updated closed set. Do not look ahead to future events. If no path, mark all remaining stops unserved, retain load/current stock, end this truck. Do not replan the entire fleet in MVP.
5. Before entering next edge ensure directed continuity and edge is open; validate duration using case period. If arrival would exceed deadline, do not enter; mark remaining stops unserved and stop truck. Otherwise append traversal `{edge_id,depart_minute,arrive_minute}`, update distance, and schedule arrival. Store committed destination and only act there when arrival is popped. This is a parallel simulation, not one truck after another.
6. Assemble metrics exactly per common plan: final_stock, unmet=sum(max(0,target-stock)), coverage, distance, vehicle_minutes, makespan=max(minutes), reroute_count and complete. Keep physical trace on partial failures. Bad plans (capacity/stock violations, unknown IDs) raise ValueError; unreachable or deadline failure is an incomplete result. If any stops unserved, solution=None; if all served, export actual explicit paths even if target incomplete. Never add trace fields to export.
7. Assert conservation `sum(stock)+sum(truck.load)==initial total` after each operation in tests. No input mutations. Code comments explain event ordering and difference between a planned path and actual traversals.

## Tests / independent acceptance
Use `core.testing.fake_path_for(case)`, `detour_case()`, `detour_plan()` and supplied `reference/*.json` stop plans. These are isolated simulator tests, not our fleet algorithm.
- Detour reference: closure at minute 1; v0 enters A_X at 0, arrives X at 2; replan X_C,C_D, arrives D at 8. v1 finishes 3. 4.9 km, makespan 8, vehicle_minutes 11, one reroute, zero unmet; explicit path passes official evaluator.
- All 9 controls: load/stock, balanced, simultaneous actions, multiple trips, traffic-specific weights, closure exactly at entry, closure during traversal, and supplied explicit reference routes. Strip reference `edge_ids` when testing internal planning; an explicitly chosen reference path may differ from our fastest path, so compare our export against official replay rather than demanding same distance for that case.
- Create unreachable and deadline scenarios: diagnostic trace, no invalid entry, load conserved, solution None. Insufficient stock/load and capacity raise ValueError. Directionality and no mutation.
- For successful exports compare official physical metrics, visits, traversals, final loads (not reroute count; explicit replay cannot infer route changes).
- Run `python -m pytest tests/simulation -q`. Record results.

## Done
Open MR with test outputs and a clear trace example. Be ready to explain priority queue, parallel vans, closure semantics and A* replanning. No editing UI or optimizer.
