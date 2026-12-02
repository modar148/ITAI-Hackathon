# Task 1 — A* routing and path cost cache
**Branch:** `task/astar` | **Own:** `routing/`, `tests/routing/`

## Mission
Provide the traffic-aware shortest-path engine used by allocation, optimization and simulation. The goal is the fastest path in the current road snapshot, with physical distance as the tie-break. Read `01_PROJECT_PLAN.md` first; use its contracts without edits. Work independently on real benchmark cases; no other teammate's module is required.

## Public API
Implement in `routing/astar.py`:
```python
class RoadRouter:
    def __init__(self, case: Case) -> None: ...
    def path(self, source: str, target: str,
             closed: frozenset[str] = frozenset()) -> PathResult | None: ...
```
Import `Case`, `PathResult`, `EPS` from `core.contracts`. Return edge IDs (not node IDs), total minutes and km. Return `None` if unreachable. Same valid source/target returns `PathResult((), 0.0, 0.0)`. Unknown node or unknown closed edge ID -> ValueError.

## Implementation plan
1. Index nodes and edges by ID. Build directed outgoing adjacency lists sorted by edge ID for deterministic traversal. Preserve asymmetric travel times and reverse IDs. Do not treat junctions as stations.
2. Select `travel_minutes[case["period"]]`; use `daytime`, not `day`. Store graph once, never mutate case.
3. Compute a safe heuristic coefficient `k = min(minutes_e / euclidean_length_e)` over edges with positive coordinate displacement. If any node lacks usable coordinates or no positive coefficient exists, use zero. `h(n)=k*euclidean(n,target)`. The triangle inequality and edge-wise lower bound make this admissible and consistent. Do not assume raw coordinate distance is travel time.
4. Implement A* manually with `heapq`: maintain best `(g_minutes, g_km)` per node, parent edge, and queue entries ordered by `(g_minutes+h, g_minutes, g_km, node_id)` (or equivalent). Skip stale entries, skip closed IDs, relax by lexicographic cost. Continue while queue's minimum f can still tie the best goal minutes, to ensure the km tie-break. Reconstruct the ordered edge IDs from parents. Use tolerance consistently for floating equality and goal termination. Avoid approximate rounding of actual costs.
5. Cache results, including unreachable, by `(source,target,frozenset(closed))` in this graph instance. Cap cache size if needed (e.g. 16,384). Distinct closed sets cannot reuse stale paths. Never look at future `case["events"]`.
6. Add short comments explaining admissibility, why Dijkstra is A* with h=0, and why shortest time is distinct from shortest distance.

## Tests / independent acceptance
- `edge_closure_detour.json`: A->D open = A_X,X_D, 4 minutes, 2 km; closing X_D and D_X yields A_X,X_C,C_D, 8 minutes, 3.4 km.
- `edge_traffic_changes_path.json` or a copy of detour with events cleared and period evening: shortest A->D uses X_C,C_D, not X_D. Test original morning too.
- Asymmetric directed roads; disconnected path; valid empty path; missing coordinates; tie on minutes with different km; caching with changing closures and no mutations.
- Test against official `RoadGraph.path` on sampled easy/medium/hard pairs and closure sets (oracle for tests only). Compare optimal minutes and km, not arbitrary equal-cost edge ordering.
- Run `python -m pytest tests/routing -q`. Report actual results.

## Done
The method is importable on your branch alone and fulfills contract. No use of networkx/official router for the implementation. No work on greedy, simulator or UI. Open a merge request with a short summary of how A* works, limitations and tests, then prepare a 30–60 sec explanation for defense.

Course source: Week 6 Lecture slides 14–24 (A*, heuristic and optimality).
