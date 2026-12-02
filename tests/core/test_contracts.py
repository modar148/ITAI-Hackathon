"""Foundation checks against frozen APIs and supplied benchmark semantics."""

import inspect
from pathlib import Path

import pytest

from allocation.greedy import build_plan
from core.contracts import PathResult
from core.io import evaluate_official, load_case, load_json
from core.testing import detour_case, detour_plan, fake_path_for, fake_simulate
from main import _run_case, _verify, solve_case
from optimization.annealing import optimize
from routing.astar import RoadRouter
from simulation.engine import simulate

ROOT = Path(__file__).resolve().parents[2]


def test_frozen_signatures():
    assert list(inspect.signature(RoadRouter.__init__).parameters) == ["self", "case"]
    assert str(inspect.signature(RoadRouter.path)).endswith("-> core.contracts.PathResult | None")
    assert list(inspect.signature(build_plan).parameters) == ["case", "path"]
    assert list(inspect.signature(optimize).parameters) == ["case", "initial", "path", "seed", "iterations", "time_budget_s"]
    assert list(inspect.signature(simulate).parameters) == ["case", "plan", "path"]
    assert list(inspect.signature(solve_case).parameters) == ["case", "method", "seed", "iterations", "time_budget_s"]


def test_real_case_and_directed_paths():
    case = load_case(ROOT / "benchmarks_v2/cases/easy_daytime_s100.json")
    assert case["period"] == "daytime"
    assert "daytime" in case["edges"][0]["travel_minutes"]
    detour = detour_case()
    path = fake_path_for(detour)
    assert path("A", "A") == PathResult((), 0.0, 0.0)
    assert path("X", "D", frozenset({"X_D"})).edge_ids == ("X_C", "C_D")
    assert path("D", "X", frozenset({"D_X"})).edge_ids == ("D_C", "C_X")


def test_fake_detour_explicit_export_matches_official():
    case = detour_case()
    plan = detour_plan()
    fixture = load_json(ROOT / "tests/core/fixtures/detour_contract.json")
    assert plan == fixture["plan"]
    assert all("edge_ids" not in stop for route in plan["routes"] for stop in route["stops"])
    result = fake_simulate(case, plan, fake_path_for(case))
    assert result.solution is not None
    assert set(result.solution) == {"routes"}
    assert all(set(route) == {"truck_id", "stops"} for route in result.solution["routes"])
    assert all("edge_ids" in stop for route in result.solution["routes"] for stop in route["stops"])
    assert result.solution["routes"][0]["stops"][1]["edge_ids"] == fixture["expected"]["v0_delivery_edge_ids"]
    assert result.metrics["reroute_count"] == 1
    assert result.metrics["complete"] is True
    assert result.metrics["distance_km"] == pytest.approx(fixture["expected"]["distance_km"])
    assert result.metrics["makespan_minutes"] == fixture["expected"]["makespan_minutes"]
    assert evaluate_official(case, result.solution)["complete"] is True
    assert _verify(case, result)


def test_wiring_does_not_call_optimizer_in_greedy_mode():
    case = detour_case()
    result = _run_case(case, method="greedy", seed=42, iterations=1, time_budget_s=0,
                       router_factory=fake_path_for,
                       planner=lambda _case, _path: detour_plan(),
                       optimizer=lambda *_args, **_kwargs: pytest.fail("optimizer was called"),
                       simulator=fake_simulate)
    assert result.metrics["complete"]


@pytest.mark.parametrize("method", ["greedy", "optimized"])
def test_real_modules_solve_detour_with_verified_explicit_paths(method):
    case = detour_case()
    result = solve_case(case, method=method)
    assert result.solution is not None
    assert result.metrics["complete"] is True
    assert result.metrics["distance_km"] == pytest.approx(4.9)
    assert result.metrics["makespan_minutes"] == 8
    assert _verify(case, result)
