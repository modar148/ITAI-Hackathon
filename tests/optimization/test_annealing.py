from copy import deepcopy

import pytest

from core.io import evaluate_official
from core.testing import detour_case, detour_plan, fake_path_for
from optimization import annealing
from optimization.annealing import optimize


def _job(source, destination, quantity):
    return [{"station_id": source, "pickup": quantity},
            {"station_id": destination, "drop": quantity}]


def _plan(first, second):
    return {"routes": [{"truck_id": "v0", "stops": first},
                       {"truck_id": "v1", "stops": second}]}


def _case(balances, starts, legs, *, deadline):
    return {
        "period": "morning",
        "deadline_minutes": deadline,
        "stations": [{"id": node, "node_id": node, "available": max(balance, 0), "target": max(-balance, 0)}
                     for node, balance in balances.items()],
        "trucks": [{"id": f"v{index}", "start_node_id": node, "capacity": 10, "initial_load": 0}
                   for index, node in enumerate(starts)],
        "edges": [{"id": f"{source}_{target}", "from": source, "to": target,
                   "distance_km": distance, "travel_minutes": {"morning": minutes}}
                  for source, target, distance, minutes in legs],
    }


def test_improves_official_metrics_by_using_idle_truck():
    case = detour_case()
    case["events"] = []
    initial = _plan(_job("a", "d", 6) + _job("b", "d", 6), [])
    before = deepcopy(initial)
    path = fake_path_for(case)

    result = optimize(case, initial, path, seed=42, iterations=100, time_budget_s=0)
    assert result == optimize(case, initial, path, seed=42, iterations=100, time_budget_s=0)
    assert initial == before
    assert result == detour_plan()

    original = evaluate_official(case, initial)
    optimized = evaluate_official(case, result)
    assert original["complete"] and optimized["complete"]
    assert [(metrics["distance_km"], metrics["makespan_minutes"])
            for metrics in (original, optimized)] == [(5.0, 10.0), (3.5, 4.0)]


@pytest.mark.parametrize("quantity", [5, 6])
def test_destination_swap_requires_equal_quantities(quantity):
    case = _case({"A": quantity, "B": 6, "C": -6, "D": -quantity}, ("A", "B"),
                 [("A", "C", 1, 1), ("B", "D", 1, 1), ("A", "D", 6, 6), ("B", "C", 6, 6)],
                 deadline=10)
    initial = _plan(_job("A", "D", quantity), _job("B", "C", 6))
    result = optimize(case, initial, fake_path_for(case), iterations=100, time_budget_s=0)
    expected = _plan(_job("A", "C", 6), _job("B", "D", 6)) if quantity == 6 else initial
    assert result == expected


def test_job_swap_between_trucks():
    case = _case({"A": 3, "B": 6, "C": -3, "D": -6}, ("A", "B"),
                 [("A", "B", 4, 4), ("B", "A", 4, 4), ("A", "C", 1, 1), ("B", "D", 1, 1)],
                 deadline=10)
    initial = _plan(_job("B", "D", 6), _job("A", "C", 3))
    assert optimize(case, initial, fake_path_for(case), iterations=100, time_budget_s=0) == _plan(
        _job("A", "C", 3), _job("B", "D", 6))


def test_rejects_relocation_to_a_truck_without_capacity():
    case = _case({"A": 6, "D": -6}, ("S", "A"), [("S", "A", 3, 3), ("A", "D", 1, 1)], deadline=5)
    case["trucks"][1]["capacity"] = 5
    initial = _plan(_job("A", "D", 6), [])
    assert optimize(case, initial, fake_path_for(case), iterations=30, time_budget_s=0) == initial


@pytest.mark.parametrize(("alternate", "accepted"), [
    pytest.param(None, False, id="unreachable"),
    pytest.param((1, 6), False, id="shorter-but-late"),
    pytest.param((3, 2), True, id="same-distance-quicker"),
    pytest.param((2.9, 10), True, id="shorter-despite-higher-annealing-energy"),
])
def test_single_job_relocation_retains_best_feasible_score(alternate, accepted):
    deadline = 4 if not accepted else 15
    legs = [("S", "A", 3, 3), ("A", "D", 1, 1)]
    if alternate is not None:
        legs.append(("X", "A", *alternate))
    case = _case({"A": 6, "D": -6}, ("S", "X"), legs, deadline=deadline)
    job = _job("A", "D", 6)
    initial = _plan(job, [])
    found = fake_path_for(case)
    checked = set()

    def path(source, target, closed=frozenset()):
        assert not closed
        checked.add((source, target))
        return found(source, target, closed)

    result = optimize(case, initial, path, iterations=30, time_budget_s=0)
    assert ("X", "A") in checked
    assert result == (_plan([], job) if accepted else initial)


@pytest.mark.parametrize("mode", ["zero-iterations", "partial", "no-jobs"])
def test_returns_independent_copy(mode):
    case = detour_case()
    if mode == "partial":
        # Moving this job to v0 would cut the distance, but b still has a surplus.
        initial = _plan([], _job("a", "d", 6))
    elif mode == "no-jobs":
        initial = _plan([], [])
        for station in case["stations"]:
            station["target"] = station["available"]
    else:
        initial = _plan(_job("a", "d", 6) + _job("b", "d", 6), [])

    result = optimize(case, initial, fake_path_for(case),
                      iterations=0 if mode == "zero-iterations" else 100, time_budget_s=0)
    assert result == initial
    assert result is not initial
    for copied, original in zip(result["routes"], initial["routes"]):
        assert copied["stops"] is not original["stops"]
        if original["stops"]:
            assert copied["stops"][0] is not original["stops"][0]


@pytest.mark.parametrize(("option", "value"), [
    ("iterations", -1), ("iterations", 0.5), ("iterations", False),
    ("time_budget_s", -1), ("time_budget_s", float("nan")), ("time_budget_s", float("inf")),
])
def test_invalid_budgets_fail_clearly(option, value):
    case = detour_case()
    with pytest.raises(ValueError, match=option):
        optimize(case, detour_plan(), fake_path_for(case), **{option: value})


@pytest.mark.parametrize(("stops", "message"), [
    (_job("a", "d", 6)[:1], "pickup/drop pairs"),
    ([{"station_id": "a", "pickup": 5}, {"station_id": "d", "drop": 6}], "equal positive"),
    (_job("a", "d", True), "integers"),
    (_job("unknown", "d", 1), "unknown station"),
    (_job("a", "d", 11), "capacity"),
    (_job("a", "d", 4) + _job("a", "d", 4), "surplus or deficit"),
])
def test_invalid_operations_fail_even_for_partial_or_zero_iterations(stops, message):
    case = detour_case()
    with pytest.raises(ValueError, match=message):
        optimize(case, _plan(stops, []), fake_path_for(case), iterations=0)


@pytest.mark.parametrize("trucks", [("v0",), ("v0", "v0"), ("v0", "unknown")])
def test_requires_exactly_one_route_per_known_truck(trucks):
    case = detour_case()
    initial = {"routes": [{"truck_id": truck, "stops": []} for truck in trucks]}
    with pytest.raises(ValueError, match="truck"):
        optimize(case, initial, fake_path_for(case))


@pytest.mark.parametrize(("legs", "message"), [([], "unreachable"), ([("A", "D", 1, 5)], "deadline")])
def test_rejects_statically_infeasible_initial_plan(legs, message):
    case = _case({"A": 6, "D": -6}, ("A", "D"), legs, deadline=4)
    with pytest.raises(ValueError, match=message):
        optimize(case, _plan(_job("A", "D", 6), []), fake_path_for(case), iterations=0)


def test_wall_clock_budget_stops_search(monkeypatch):
    case = detour_case()
    initial = _plan(_job("a", "d", 6) + _job("b", "d", 6), [])
    clock = iter([100.0, 101.0])
    monkeypatch.setattr(annealing, "perf_counter", lambda: next(clock))
    assert optimize(case, initial, fake_path_for(case), iterations=100, time_budget_s=1) == initial

    def unexpected_clock():
        pytest.fail("time_budget_s=0 must not check elapsed time during search")

    monkeypatch.setattr(annealing, "perf_counter", unexpected_clock)
    assert optimize(case, initial, fake_path_for(case), iterations=100, time_budget_s=0) == detour_plan()
