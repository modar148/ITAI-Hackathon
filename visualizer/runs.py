"""Resolve a benchmark run only when the user requests it."""

from copy import deepcopy
from functools import lru_cache
from math import isfinite
from pathlib import Path
from time import perf_counter

from core.contracts import Case, SimulationResult
from core.io import load_case, load_json

BENCHMARK = Path(__file__).resolve().parents[1] / "benchmarks_v2"
DETOUR = "edge_closure_detour"
FIXTURES = (DETOUR, "edge_single_transfer")


def run_case(case: Case, *, fixture: bool, method: str, seed: int,
             iterations: int, time_budget_s: float) -> SimulationResult:
    if not fixture:
        from main import solve_case

        return solve_case(case, method=method, seed=seed, iterations=iterations,
                          time_budget_s=time_budget_s)

    from core.testing import detour_plan, fake_path_for, fake_simulate

    if case["id"] == DETOUR:
        plan = detour_plan()
    elif case["id"] == "edge_single_transfer":
        # The supplied control plan omits idle trucks; the trace includes them.
        plan = load_json(BENCHMARK / "reference/edge_single_transfer.json")["solution"]
        active = {route["truck_id"] for route in plan["routes"]}
        plan["routes"].extend({"truck_id": truck["id"], "stops": []}
                              for truck in case["trucks"] if truck["id"] not in active)
    else:
        raise ValueError("Fixture mode supports the detour and single-transfer controls.")
    return fake_simulate(case, plan, fake_path_for(case))


def with_closure(case: Case, edge_ids: list[str], minute: float, *, after: float) -> Case:
    """Return a new case with a future, permanent closure on directed roads."""
    if not isfinite(minute) or not max(0, after) < minute < case["deadline_minutes"]:
        raise ValueError("Choose a minute after playback and before the case deadline.")
    selected = set(edge_ids)
    if not selected or not selected.issubset(road["id"] for road in case["edges"]):
        raise ValueError("Select one or more directed roads.")
    closed = {edge for event in case["events"] if event["at_minute"] <= minute
              for edge in event["edge_ids"]}
    if selected <= closed:
        raise ValueError("Those roads will already be closed at the selected minute.")
    replay = deepcopy(case)
    replay["events"].append({"at_minute": minute, "edge_ids": sorted(selected - closed)})
    replay["events"].sort(key=lambda event: event["at_minute"])
    return replay


@lru_cache(maxsize=1)
def catalog() -> dict:
    return {entry["id"]: entry for entry in load_json(BENCHMARK / "manifest.json")["cases"]}


def lookup(case_id: str) -> Case:
    if not isinstance(case_id, str) or case_id not in catalog():
        raise ValueError("Select an existing benchmark case.")
    return load_case(BENCHMARK / catalog()[case_id]["file"])


def simulate_request(request: dict) -> dict:
    case = lookup(request["case_id"])
    method = request.get("method", "greedy")
    fixture = request.get("fixture", False)
    seed = request.get("seed", 42)
    iterations = request.get("iterations", 500)
    budget = request.get("time_budget_s", 2.0)
    if type(fixture) is not bool or method not in ("greedy", "optimized"):
        raise ValueError("Choose a supported run mode and method.")
    if type(seed) is not int or type(iterations) is not int or iterations < 0:
        raise ValueError("Use an integer seed and a nonnegative iteration count.")
    if type(budget) not in (int, float) or not isfinite(budget) or budget < 0:
        raise ValueError("The time budget must be a nonnegative number.")

    changes = request.get("closures", [])
    for change in changes:
        case = with_closure(case, change["edge_ids"], change["minute"], after=change["after"])
    if changes:
        method = "greedy"
    started = perf_counter()
    result = run_case(case, fixture=fixture, method=method, seed=seed, iterations=iterations,
                      time_budget_s=budget)
    return dict(case=case, trace=result.metrics, solution=result.solution, fixture=fixture,
                method="fixed plan" if fixture else method, closures=changes,
                runtime_ms=round((perf_counter() - started) * 1000, 1))
