"""Thin orchestration for the five owned modules."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from typing import Callable

from core.contracts import Case, PathFinder, Plan, SimulationResult
from core.io import evaluate_official, load_case, write_json


def _verify(case: Case, result: SimulationResult) -> bool:
    if result.solution is None:
        return False
    routes = result.solution.get("routes")
    truck_ids = [truck["id"] for truck in case["trucks"]]
    if (set(result.solution) != {"routes"} or not isinstance(routes, list)
            or len(routes) != len(truck_ids)
            or any(not isinstance(route, dict) for route in routes)
            or sorted(route.get("truck_id") for route in routes) != sorted(truck_ids)):
        raise ValueError("Explicit export needs exactly one route per truck")
    for route in routes:
        if set(route) != {"truck_id", "stops"} or not isinstance(route["stops"], list):
            raise ValueError("Invalid explicit route fields")
        for stop in route["stops"]:
            if (not isinstance(stop, dict)
                    or set(stop) - {"station_id", "pickup", "drop", "edge_ids"}
                    or "edge_ids" not in stop or not isinstance(stop["edge_ids"], list)):
                raise ValueError("Every exported stop needs an explicit edge_ids list")
    official = evaluate_official(case, result.solution)
    actual = result.metrics

    def compare(expected: object, observed: object, location: str) -> None:
        if isinstance(expected, (int, float)) and not isinstance(expected, bool):
            if not isinstance(observed, (int, float)) or abs(expected - observed) > 1e-6:
                raise ValueError(f"Official mismatch at {location}: {expected!r} != {observed!r}")
        elif isinstance(expected, dict):
            if not isinstance(observed, dict):
                raise ValueError(f"Official mismatch at {location}: expected object")
            for key, value in expected.items():
                if key not in {"reroute_count", "reroutes"}:
                    compare(value, observed.get(key), f"{location}.{key}")
        elif isinstance(expected, list):
            if not isinstance(observed, list) or len(expected) != len(observed):
                raise ValueError(f"Official mismatch at {location}: list length")
            for index, value in enumerate(expected):
                compare(value, observed[index], f"{location}[{index}]")
        elif expected != observed:
            raise ValueError(f"Official mismatch at {location}: {expected!r} != {observed!r}")

    compare(official, actual, "metrics")
    return True


def _run_case(case: Case, *, method: str, seed: int, iterations: int,
              time_budget_s: float, router_factory: Callable[[Case], PathFinder],
              planner: Callable[[Case, PathFinder], Plan],
              optimizer: Callable[..., Plan],
              simulator: Callable[[Case, Plan, PathFinder], SimulationResult]) -> SimulationResult:
    if method not in {"greedy", "optimized"}:
        raise ValueError("method must be greedy or optimized")
    path = router_factory(case)
    initial = planner(case, path)
    chosen = (optimizer(case, initial, path, seed=seed, iterations=iterations,
                        time_budget_s=time_budget_s) if method == "optimized" else initial)
    for plan in (initial, chosen):
        if (not isinstance(plan, dict) or set(plan) != {"routes"}
                or not isinstance(plan["routes"], list)
                or any(not isinstance(route, dict) or set(route) != {"truck_id", "stops"}
                       or not isinstance(route["stops"], list)
                       or any(not isinstance(stop, dict) or "edge_ids" in stop
                              for stop in route["stops"])
                       for route in plan["routes"])):
            raise ValueError("Internal stop plans must omit edge_ids")
    result = simulator(case, chosen, path)
    _verify(case, result)
    return result


def solve_case(case: Case, *, method: str = "optimized",
               seed: int = 42, iterations: int = 500,
               time_budget_s: float = 2.0) -> SimulationResult:
    """Run the selected real method and verify any explicit export."""
    from allocation.greedy import build_plan
    from optimization.annealing import optimize
    from routing.astar import RoadRouter
    from simulation.engine import simulate

    return _run_case(case, method=method, seed=seed, iterations=iterations,
                     time_budget_s=time_budget_s,
                     router_factory=lambda c: RoadRouter(c).path,
                     planner=build_plan, optimizer=optimize, simulator=simulate)


def _write_output(folder: Path, result: SimulationResult, *, method: str,
                  runtime_ms: float, smoke: bool = False) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    solution_path = folder / "solution.json"
    if result.solution is None:
        solution_path.unlink(missing_ok=True)
    else:
        write_json(solution_path, result.solution)
    write_json(folder / "trace.json", result.metrics)
    write_json(folder / "summary.json", {"method": method,
                "verified": result.solution is not None, "runtime_ms": runtime_ms,
                "smoke_test_double": smoke})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path)
    parser.add_argument("--method", choices=("greedy", "optimized"), default="optimized")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--iterations", type=int, default=500)
    parser.add_argument("--time-budget-s", type=float, default=2.0)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--smoke", action="store_true", help="Run only the detour control with TEST DOUBLES")
    args = parser.parse_args()
    if args.iterations < 0 or args.time_budget_s < 0:
        parser.error("iteration and time budgets must be nonnegative")
    if not args.smoke and args.case is None:
        parser.error("--case is required unless --smoke is set")
    if args.smoke and args.case is not None:
        parser.error("--smoke uses the fixed detour control; omit --case")
    started = perf_counter()
    try:
        if args.smoke:
            from core.testing import detour_case, detour_plan, fake_path_for, fake_simulate
            case = detour_case()
            result = _run_case(case, method="greedy", seed=args.seed,
                               iterations=args.iterations, time_budget_s=args.time_budget_s,
                               router_factory=fake_path_for,
                               planner=lambda _case, _path: detour_plan(),
                               optimizer=lambda _case, initial, _path, **_kw: initial,
                               simulator=fake_simulate)
            method = "smoke_test_double"
        else:
            case = load_case(args.case)
            result = solve_case(case, method=args.method, seed=args.seed,
                                iterations=args.iterations, time_budget_s=args.time_budget_s)
            method = args.method
        runtime_ms = (perf_counter() - started) * 1000
        if args.output:
            _write_output(args.output, result, method=method, runtime_ms=runtime_ms,
                          smoke=args.smoke)
        print(json.dumps({"case_id": case["id"], "method": method,
                          "verified": result.solution is not None,
                          "complete": result.metrics["complete"],
                          "distance_km": result.metrics["distance_km"],
                          "makespan_minutes": result.metrics["makespan_minutes"],
                          "runtime_ms": runtime_ms}, indent=2))
        return 0
    except (ValueError, KeyError, TypeError, OSError, NotImplementedError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    raise SystemExit(main())
