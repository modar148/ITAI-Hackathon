"""Task 2 checks: greedy allocation with cheapest pair insertion."""

import os
from copy import deepcopy
from pathlib import Path

import pytest

from allocation.greedy import _greedy, _insertion_cost, _travel_table, build_plan
from core.io import evaluate_official, load_case
from core.testing import fake_path_for

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "benchmarks_v2" / "cases"


def control(name: str):
    return load_case(CASES / f"{name}.json")


def control_with(stations, trucks=None, deadline=180):
    """The 5-node control graph with our own stations, trucks and deadline."""
    case = deepcopy(control("edge_balanced"))
    case["stations"] = [{"id": sid, "node_id": node, "available": available, "target": target}
                        for sid, node, available, target in stations]
    if trucks is not None:
        case["trucks"] = [{"id": tid, "start_node_id": node, "capacity": 10, "initial_load": 0}
                          for tid, node in trucks]
    case["deadline_minutes"] = deadline
    return case


def check_plan(case, plan):
    """Contract and safety invariants; returns the number of moved scooters."""
    assert set(plan) == {"routes"}
    assert [route["truck_id"] for route in plan["routes"]] == [t["id"] for t in case["trucks"]]
    balance = {s["id"]: s["available"] - s["target"] for s in case["stations"]}
    capacity = {t["id"]: t["capacity"] for t in case["trucks"]}
    picked = dict.fromkeys(balance, 0)
    dropped = dict.fromkeys(balance, 0)
    for route in plan["routes"]:
        assert set(route) == {"truck_id", "stops"}
        stops = route["stops"]
        assert len(stops) % 2 == 0
        load = 0
        for pickup, drop in zip(stops[::2], stops[1::2]):
            # every job is an adjacent pickup/drop pair with the same integer quantity
            assert set(pickup) == {"station_id", "pickup"} and set(drop) == {"station_id", "drop"}
            count = pickup["pickup"]
            assert type(count) is int and count > 0 and drop["drop"] == count
            load += count
            assert load <= capacity[route["truck_id"]]
            load -= count
            picked[pickup["station_id"]] += count
            dropped[drop["station_id"]] += count
        assert load == 0
    for sid, value in balance.items():
        # only surplus is picked up and only deficit is filled: stock never goes negative
        assert picked[sid] <= max(value, 0)
        assert dropped[sid] <= max(-value, 0)
    return sum(picked.values())


def test_balanced_case_keeps_every_truck_idle():
    case = control("edge_balanced")
    plan = build_plan(case, fake_path_for(case))
    assert plan == {"routes": [{"truck_id": "v0", "stops": []}, {"truck_id": "v1", "stops": []}]}
    assert evaluate_official(case, plan)["complete"] is True


def test_single_transfer_matches_reference():
    case = control("edge_single_transfer")
    plan = build_plan(case, fake_path_for(case))
    assert plan["routes"][0]["stops"] == [{"station_id": "a", "pickup": 6},
                                          {"station_id": "d", "drop": 6}]
    assert plan["routes"][1]["stops"] == []
    metrics = evaluate_official(case, plan)
    assert metrics["complete"] is True
    assert metrics["distance_km"] == pytest.approx(2.0)
    assert metrics["makespan_minutes"] == pytest.approx(4.0)


def test_repeated_trips_respect_capacity():
    case = control("edge_capacity_multiple_trips")
    plan = build_plan(case, fake_path_for(case))
    assert check_plan(case, plan) == 20
    assert evaluate_official(case, plan)["complete"] is True
    # 35 scooters with capacity 10 need four trips (10 + 10 + 10 + 5)
    bigger = control_with([("a", "A", 35, 0), ("d", "D", 115, 150)], trucks=[("v0", "A"), ("v1", "A")])
    plan = build_plan(bigger, fake_path_for(bigger))
    assert check_plan(bigger, plan) == 35
    quantities = sorted(stop["pickup"] for route in plan["routes"]
                        for stop in route["stops"] if "pickup" in stop)
    assert quantities == [5, 10, 10, 10]
    assert evaluate_official(bigger, plan)["complete"] is True


def test_two_vans_with_different_starts_work_in_parallel():
    case = control("edge_parallel_vans")
    plan = build_plan(case, fake_path_for(case))
    assert plan["routes"][0]["stops"][0] == {"station_id": "a", "pickup": 6}
    assert plan["routes"][1]["stops"][0] == {"station_id": "b", "pickup": 6}
    metrics = evaluate_official(case, plan)
    assert metrics["complete"] is True
    assert metrics["distance_km"] == pytest.approx(3.5)


def test_multiple_surplus_and_deficit_stations():
    case = control_with([("a", "A", 12, 0), ("b", "B", 8, 0), ("c", "C", 0, 9), ("d", "D", 130, 141)],
                        trucks=[("v0", "A"), ("v1", "B")])
    plan = build_plan(case, fake_path_for(case))
    assert check_plan(case, plan) == 20
    metrics = evaluate_official(case, plan)
    assert metrics["complete"] is True
    assert metrics["final_stock"] == {"a": 0, "b": 0, "c": 9, "d": 141}


def test_station_ids_sharing_one_node():
    # a1 and a2 are different stations on the same node A: the transfer leg is free
    case = control_with([("a1", "A", 5, 0), ("a2", "A", 0, 5), ("z", "D", 150, 150)],
                        trucks=[("v0", "B"), ("v1", "D")])
    plan = build_plan(case, fake_path_for(case))
    assert plan["routes"][0]["stops"] == []
    assert plan["routes"][1]["stops"] == [{"station_id": "a1", "pickup": 5},
                                          {"station_id": "a2", "drop": 5}]
    metrics = evaluate_official(case, plan)
    assert metrics["complete"] is True
    assert metrics["distance_km"] == pytest.approx(2.0)  # only the approach D -> X -> A


def line_case():
    """Hand-worked line T-P1-D1-P2-D2-P3-D3, 1 km and 1 minute per hop, one truck at T."""
    names = ["T", "P1", "D1", "P2", "D2", "P3", "D3"]
    edges = []
    for left, right in zip(names, names[1:]):
        for a, b in ((left, right), (right, left)):
            edges.append({"id": f"{a}_{b}", "from": a, "to": b, "distance_km": 1.0,
                          "travel_minutes": {"morning": 1.0}})
    stations = [("p1", "P1", 10, 0), ("d1", "D1", 0, 10), ("p2", "P2", 5, 0),
                ("d2", "D2", 0, 5), ("p3", "P3", 10, 0), ("d3", "D3", 0, 10)]
    return {"period": "morning", "deadline_minutes": 100, "events": [],
            "nodes": [{"id": name} for name in names], "edges": edges,
            "stations": [{"id": s, "node_id": n, "available": a, "target": t}
                         for s, n, a, t in stations],
            "trucks": [{"id": "v0", "start_node_id": "T", "capacity": 10, "initial_load": 0}]}


def test_insertion_between_jobs_beats_appending():
    case = line_case()
    travel = _travel_table(fake_path_for(case))
    # Route after the first two jobs: T -> P1 -> D1 -> P3 -> D3 (1 + 1 + 3 + 1 = 6 km).
    # Adding the pair P2 -> D2:
    assert _insertion_cost("D3", None, "P2", "D2", travel) == (4.0, 4.0)   # append: 3 + 1
    assert _insertion_cost("D1", "P3", "P2", "D2", travel) == (0.0, 0.0)   # between: 1 + 1 + 1 - 3
    assert _insertion_cost("T", "P1", "P2", "D2", travel) == (6.0, 6.0)    # front: 3 + 1 + 3 - 1
    plan = build_plan(case, fake_path_for(case))
    assert plan["routes"][0]["stops"] == [
        {"station_id": "p1", "pickup": 10}, {"station_id": "d1", "drop": 10},
        {"station_id": "p2", "pickup": 5}, {"station_id": "d2", "drop": 5},
        {"station_id": "p3", "pickup": 10}, {"station_id": "d3", "drop": 10},
    ]
    assert check_plan(case, plan) == 25


def test_unreachable_supply_gives_empty_plan():
    case = control("edge_single_transfer")
    case["edges"] = [edge for edge in case["edges"] if "A" not in (edge["from"], edge["to"])]
    plan = build_plan(case, fake_path_for(case))
    assert all(route["stops"] == [] for route in plan["routes"])


def test_tight_deadline_returns_valid_partial_plan():
    # 30 scooters, two trucks at A, every trip A -> D takes 4 minutes, deadline 4:
    # each truck fits exactly one job, the third job would finish at minute 12.
    case = control_with([("a", "A", 30, 0), ("d", "D", 120, 150)],
                        trucks=[("v0", "A"), ("v1", "A")], deadline=4)
    plan = build_plan(case, fake_path_for(case))
    assert check_plan(case, plan) == 20
    metrics = evaluate_official(case, plan)
    assert metrics["complete"] is False
    assert metrics["unmet_target"] == 10
    assert metrics["makespan_minutes"] <= 4
    # a deadline shorter than any trip gives no jobs at all
    tiny = control("edge_single_transfer")
    tiny["deadline_minutes"] = 1
    plan = build_plan(tiny, fake_path_for(tiny))
    assert all(route["stops"] == [] for route in plan["routes"])
    assert evaluate_official(tiny, plan)["unmet_target"] == 6


def test_deterministic_and_does_not_mutate_case():
    case = load_case(CASES / "hard_daytime_s100.json")
    original = deepcopy(case)
    first = build_plan(case, fake_path_for(case))
    second = build_plan(case, fake_path_for(case))
    assert first == second
    assert case == original


def test_bad_input_raises_value_error():
    case = control("edge_single_transfer")
    case["trucks"][0]["capacity"] = 0
    with pytest.raises(ValueError):
        build_plan(case, fake_path_for(case))
    with pytest.raises(ValueError):
        build_plan({"stations": []}, fake_path_for(control("edge_balanced")))


SAMPLE = sorted({f"{difficulty}_{period}_s100"
                 for difficulty in ("easy", "medium", "hard")
                 for period in ("morning", "daytime", "evening", "night")})


@pytest.mark.parametrize("name", SAMPLE)
def test_sample_across_groups_is_complete_and_valid(name):
    case = load_case(CASES / f"{name}.json")
    plan = build_plan(case, fake_path_for(case))
    check_plan(case, plan)
    metrics = evaluate_official(case, plan)  # automatic mode: validation only
    assert metrics["complete"] is True


@pytest.mark.parametrize("change", [
    lambda case: case["stations"].append(dict(case["stations"][0])),        # repeated station ID
    lambda case: case["trucks"].append(dict(case["trucks"][0])),            # repeated truck ID
    lambda case: case.update(trucks=[]),                                    # no trucks
    lambda case: case["stations"][0].update(available=-1),                  # negative stock
    lambda case: case["stations"][0].update(target=1.5),                    # non-integer target
    lambda case: case["trucks"][0].update(initial_load=3),                  # loaded truck
    lambda case: case.update(deadline_minutes=0),                           # no time at all
])
def test_each_malformed_field_raises_value_error(change):
    case = deepcopy(control("edge_single_transfer"))
    change(case)
    with pytest.raises(ValueError):
        build_plan(case, fake_path_for(control("edge_single_transfer")))


def test_insertion_with_unreachable_return_leg_is_rejected():
    def leg(source, target):
        return None if (source, target) == ("D", "N") else (1.0, 1.0)
    assert _insertion_cost("S", "N", "P", "D", leg) is None    # drop -> next pickup missing
    assert _insertion_cost("S", None, "P", "D", leg) == (2.0, 2.0)  # appending needs no return leg


@pytest.mark.parametrize("name", ["hard_morning_s101", "hard_morning_s36", "hard_morning_s45"])
def test_tight_morning_cases_survive_closures(name):
    # Regression: without the makespan penalty these plans finished at minute
    # 178-179 of 180, and the detours after the closures broke the deadline.
    case = load_case(CASES / f"{name}.json")
    plan = build_plan(case, fake_path_for(case))
    check_plan(case, plan)
    assert evaluate_official(case, plan)["complete"] is True


@pytest.mark.skipif(os.environ.get("FULL_BENCHMARK") != "1",
                    reason="slow: set FULL_BENCHMARK=1 to check all 1000 cases")
def test_all_benchmark_cases_complete():
    failures = []
    for path in sorted(CASES.glob("*.json")):
        case = load_case(path)
        plan = build_plan(case, fake_path_for(case))
        check_plan(case, plan)
        try:
            if not evaluate_official(case, plan)["complete"]:
                failures.append(case["id"])
        except ValueError as error:
            failures.append(f"{case['id']}: {error}")
    assert failures == []


def blocking_case():
    """Hand-worked case: the cheapest-km choice blocks the second job, earliest finish does not.

    Roads (km, minutes) in both directions: V0-P1 (1, 1), V1-P1 (0.1, 6), P1-Q1 (2, 2),
    V1-P2 (1, 1), P2-Q2 (1, 1). Deadline 8 minutes, trucks v0 at V0 and v1 at V1.
    """
    roads = [("V0", "P1", 1, 1), ("V1", "P1", 0.1, 6), ("P1", "Q1", 2, 2),
             ("V1", "P2", 1, 1), ("P2", "Q2", 1, 1)]
    edges = []
    for a, b, km, minutes in roads:
        for x, y in ((a, b), (b, a)):
            edges.append({"id": f"{x}_{y}", "from": x, "to": y, "distance_km": km,
                          "travel_minutes": {"morning": minutes}})
    return {"period": "morning", "deadline_minutes": 8, "events": [],
            "nodes": [{"id": n} for n in ("V0", "V1", "P1", "Q1", "P2", "Q2")], "edges": edges,
            "stations": [{"id": "p1", "node_id": "P1", "available": 10, "target": 0},
                         {"id": "q1", "node_id": "Q1", "available": 0, "target": 10},
                         {"id": "p2", "node_id": "P2", "available": 9, "target": 0},
                         {"id": "q2", "node_id": "Q2", "available": 0, "target": 9}],
            "trucks": [{"id": "v0", "start_node_id": "V0", "capacity": 10, "initial_load": 0},
                       {"id": "v1", "start_node_id": "V1", "capacity": 10, "initial_load": 0}]}


def test_second_construction_rescues_a_blocked_first_pass():
    case = blocking_case()
    travel = _travel_table(fake_path_for(case))
    # First pass: v1 takes q1 (2.1 km, finishes at minute 8); nobody can reach q2 in time.
    assert _greedy(case, travel, earliest_finish_first=False)[1] == 9
    # Second pass (brief step 5): v0 takes q1 (finishes at 3), v1 is free for q2.
    assert _greedy(case, travel, earliest_finish_first=True)[1] == 0
    plan = build_plan(case, fake_path_for(case))
    assert plan == {"routes": [
        {"truck_id": "v0", "stops": [{"station_id": "p1", "pickup": 10}, {"station_id": "q1", "drop": 10}]},
        {"truck_id": "v1", "stops": [{"station_id": "p2", "pickup": 9}, {"station_id": "q2", "drop": 9}]},
    ]}
