"""Independent checks of the Task 1 router and benchmark path semantics."""

from copy import deepcopy
from pathlib import Path

import pytest

from core.contracts import PathResult
from core.io import _benchmark, load_case
from core.testing import detour_case
from routing.astar import RoadRouter

ROOT = Path(__file__).resolve().parents[2]


def test_detour_and_closure_snapshot():
    case = detour_case()
    original = deepcopy(case)
    router = RoadRouter(case)
    assert router.path("A", "D") == PathResult(("A_X", "X_D"), 4.0, 2.0)
    detour = router.path("A", "D", frozenset({"X_D", "D_X"}))
    assert detour is not None
    assert detour.edge_ids == ("A_X", "X_C", "C_D")
    assert (detour.minutes, detour.distance_km) == pytest.approx((8, 3.4))
    reverse = router.path("D", "A", frozenset({"D_X"}))
    assert reverse is not None
    assert reverse.edge_ids == ("D_C", "C_X", "X_A")
    assert (reverse.minutes, reverse.distance_km) == pytest.approx((8, 3.4))
    assert router.path("A", "D") == PathResult(("A_X", "X_D"), 4.0, 2.0)
    assert case == original  # Neither construction nor queries change the input.


def test_traffic_period_and_missing_coordinates():
    case = detour_case()  # Control nodes intentionally have no coordinates.
    case["period"] = "evening"
    router = RoadRouter(case)
    path = router.path("A", "D")
    assert path is not None
    assert path.edge_ids == ("A_X", "X_C", "C_D")
    assert (path.minutes, path.distance_km) == pytest.approx((8, 3.4))


def test_empty_unreachable_and_invalid_ids():
    router = RoadRouter(detour_case())
    assert router.path("A", "A") == PathResult((), 0.0, 0.0)
    assert router.path("A", "D", frozenset({"A_X"})) is None
    with pytest.raises(ValueError, match="Unknown node"):
        router.path("missing", "A")
    with pytest.raises(ValueError, match="Unknown node"):
        router.path("A", "missing")
    with pytest.raises(ValueError, match="Unknown closed edge"):
        router.path("A", "A", frozenset({"not_an_edge"}))


def test_equal_time_chooses_shorter_km_and_time_has_priority():
    case = detour_case()
    case["edges"].append({"id": "A_D", "from": "A", "to": "D", "distance_km": 5,
                          "travel_minutes": {period: 4 for period in
                                             ("morning", "daytime", "evening", "night")}})
    assert RoadRouter(case).path("A", "D") == PathResult(("A_X", "X_D"), 4.0, 2.0)
    case["edges"][-1]["travel_minutes"]["morning"] = 3
    assert RoadRouter(case).path("A", "D") == PathResult(("A_D",), 3.0, 5.0)


def test_cache_separates_closed_sets():
    router = RoadRouter(detour_case())
    open_path = router.path("A", "D")
    assert router.path("A", "D") is open_path
    blocked_path = router.path("A", "D", frozenset({"X_D"}))
    assert blocked_path is not open_path
    assert router.path("A", "D", frozenset({"X_D"})) is blocked_path
    assert router._search.cache_info().hits == 2


@pytest.mark.parametrize("difficulty", ["easy", "medium", "hard"])
def test_sampled_benchmark_paths_match_official_costs(difficulty: str):
    path = sorted((ROOT / "benchmarks_v2/cases").glob(f"{difficulty}_daytime_*.json"))[0]
    case = load_case(path)
    router = RoadRouter(case)
    official = _benchmark().RoadGraph(case)
    nodes = [node["id"] for node in case["nodes"]]
    pairs = [(nodes[0], nodes[-1]), (nodes[len(nodes) // 2], nodes[0]),
             (nodes[-1], nodes[len(nodes) // 3])]
    closures = (frozenset(), frozenset({case["edges"][0]["id"]}),
                frozenset(edge["id"] for edge in case["edges"][:3]))
    for source, target in pairs:
        for closed in closures:
            actual = router.path(source, target, closed)
            expected = official.path(source, target, closed)
            if expected is None:
                assert actual is None
            else:
                assert actual is not None
                assert actual.minutes == pytest.approx(expected[1])
                assert actual.distance_km == pytest.approx(expected[2])
                roads = {edge["id"]: edge for edge in case["edges"]}
                cursor = source
                for edge_id in actual.edge_ids:
                    edge = roads[edge_id]
                    assert edge_id not in closed and edge["from"] == cursor
                    cursor = edge["to"]
                assert cursor == target
                assert sum(roads[e]["travel_minutes"][case["period"]]
                           for e in actual.edge_ids) == pytest.approx(actual.minutes)
                assert sum(roads[e]["distance_km"] for e in actual.edge_ids) == pytest.approx(actual.distance_km)
                # Equal-cost alternatives may legitimately have different IDs.
