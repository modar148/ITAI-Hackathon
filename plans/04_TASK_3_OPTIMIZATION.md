# Task 3 — Simulated annealing optimization
**Branch:** `task/annealing` | **Own:** `optimization/`, `tests/optimization/`

## Mission
Improve the greedy allocation and route order without violating capacity, target balances or estimated deadline. Read `01_PROJECT_PLAN.md`. Implement the algorithm manually, use injected path callable, and do not import another task's module.

## Public API
```python
# optimization/annealing.py
def optimize(case: Case, initial: Plan, path: PathFinder, *,
             seed: int = 42, iterations: int = 500,
             time_budget_s: float = 2.0) -> Plan: ...
```
The initial plan contains adjacent pickup/drop pairs of equal positive quantity (Task 2 contract) and idle routes. Return a new valid plan. Do not mutate input. Treat zero iterations as returning a copy. `time_budget_s=0` disables time cap; negative limits are invalid.

## Implementation plan
1. Parse each route to a list of jobs `(source,destination,quantity)`. Validate recognized station/truck IDs, equal pickup/drop quantities, positive count <= capacity, all vans present and correct pair shape. Internal representation should be easy to copy. If initial plan is partial, return unchanged copy for MVP (do not worsen completion). Validate its operations before returning.
2. Implement `score` using injected fastest-path costs, no future closures. For each van walk start -> pickup -> drop -> ...; check reachability, deadline, and loads. Verify aggregated station net changes match targets and restrict pickups to original surplus and drops to original deficit, so no chronological stock race is introduced. Return invalid sentinel for malformed/infeasible candidates. Score `(distance, makespan)` plus energy `distance + 0.02*makespan` (0.02 km/min chosen for tuning). Optionally memoize pairwise costs per run.
3. Build a neighbor by one randomly selected move:
   - Relocate a complete job to any boundary in same or another truck.
   - Swap two jobs within or across routes.
   - Swap destinations of two equal-quantity jobs, maintaining global transfer quantities. Skip no-op moves.
   Preserve feasibility. Interleaving pickup/drop operations is NOT needed for MVP and is optional only if full prefix/stock checks are added without changing public schema.
4. Initialize current and best from greedy. Use seeded `random.Random(seed)`. Derive `T0` from scale of objective (e.g. max(0.1, 0.1*energy)); geometric schedule down to small positive T. Accept improvement or equal energy; otherwise use `rng.random() < exp(-(new-old)/T)`. Reject invalid/unreachable/late candidate before acceptance. Best is compared lexicographically by `(distance,makespan)` regardless of energy; retain it separately.
5. Stop after iteration cap or wall-clock cap (check `perf_counter`); terminate quickly for zero/one useful job if no move possible. Return best including greedy incumbent, never a worse *static* feasible result. Dynamic conditions may still change actual cost, and must be measured separately.
6. Optional after MVP: hill climbing with same score/neighbors for comparison, or larger neighborhoods (split/recombine quantities). Do not alter shared interfaces or implement genetic algorithms/ACO before core works.

## Tests / independent acceptance
Create hand-written feasible multi-job plans, use `core.testing.fake_path_for(case)`. Do not depend on Task 2 being merged.
- Deliberately inefficient route on small weighted graph: optimization with fixed seed/iterations improves or retains static lexicographic score. Test at least one deterministic improvement.
- Swaps and relocations preserve every station net change and capacity; destination swap only for equal quantity. Multiple vans, idle van, no jobs, single job, unreachable candidate, deadline rejection.
- Repeat with fixed seed and `time_budget_s=0`: same plan. No mutation; malformed pair input handled clearly. Partial feasible initial plan returns unchanged.
- Verify static score is never worse than initial for complete feasible plans. Run a small closure-free reference through official evaluator using automatic paths and compare distance/makespan.
- Run `python -m pytest tests/optimization -q`, record iterations, seed, runtime and actual results.

## Done
Deliver self-contained SA module and tests. MR includes pseudocode and actual test outputs. Defense explanation: representation, neighborhood, objective, Metropolis probability, cooling, stopping conditions, no global optimum guarantee, static versus dynamic performance.

Course source: Week 6 slides 4–13 and Tutorial 6 slides 10–13; Week 5 hill climbers for optional baseline.
