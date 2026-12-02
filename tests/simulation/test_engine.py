from copy import deepcopy
from pathlib import Path
from unittest import TestCase

from core.contracts import PathResult
from core.io import load_case, load_json
from core.testing import detour_case, detour_plan, fake_path_for
from main import _verify
from simulation.engine import simulate

BENCHMARK = Path(__file__).resolve().parents[2] / "benchmarks_v2"
CONTROLS = (
    "edge_balanced",
    "edge_capacity_multiple_trips",
    "edge_closure_at_junction",
    "edge_closure_detour",
    "edge_closure_during_traversal",
    "edge_parallel_vans",
    "edge_single_transfer",
    "edge_submitted_detour",
    "edge_traffic_changes_path",
)


class SimulationTests(TestCase):
    def assert_conservation(self, case, metrics):
        stock = {station["id"]: station["available"] for station in case["stations"]}
        loads = {truck["id"]: truck["initial_load"] for truck in case["trucks"]}
        capacities = {truck["id"]: truck["capacity"] for truck in case["trucks"]}
        total = sum(stock.values()) + sum(loads.values())
        visits = sorted((visit["at_minute"], route["truck_id"], index, visit)
                        for route in metrics["routes"] for index, visit in enumerate(route["visits"]))
        for _, truck_id, _, visit in visits:
            station_id = visit["station_id"]
            stock[station_id] += visit["drop"] - visit["pickup"]
            loads[truck_id] += visit["pickup"] - visit["drop"]
            self.assertEqual(loads[truck_id], visit["load_after"])
            self.assertGreaterEqual(stock[station_id], 0)
            self.assertTrue(0 <= loads[truck_id] <= capacities[truck_id])
            self.assertEqual(sum(stock.values()) + sum(loads.values()), total)
        self.assertEqual(metrics["final_stock"], stock)
        self.assertEqual({route["truck_id"]: route["load"] for route in metrics["routes"]}, loads)

    def test_all_nine_controls_match_official_explicit_replay(self):
        for case_id in CONTROLS:
            with self.subTest(case_id=case_id):
                case = load_case(BENCHMARK / "cases" / f"{case_id}.json")
                reference = load_json(BENCHMARK / "reference" / f"{case_id}.json")
                plan = reference["solution"]
                for route in plan["routes"]:
                    for stop in route["stops"]:
                        stop.pop("edge_ids", None)
                original_case, original_plan = deepcopy(case), deepcopy(plan)

                result = simulate(case, plan, fake_path_for(case))

                self.assertTrue(result.metrics["complete"])
                self.assertTrue(_verify(case, result))
                self.assert_conservation(case, result.metrics)
                self.assertEqual(case, original_case)
                self.assertEqual(plan, original_plan)
                # This reference supplies a path explicitly, whereas the simulator chooses its own.
                if case_id != "edge_submitted_detour":
                    for field, expected in reference["expected"].items():
                        self.assertAlmostEqual(result.metrics[field], expected)

    def test_detour_replans_on_arrival_and_exports_the_driven_prefix(self):
        case = detour_case()
        find = fake_path_for(case)
        calls = []

        def path(source, target, closed):
            calls.append((source, target, closed))
            return find(source, target, closed)

        result = simulate(case, detour_plan(), path)

        first, second = result.metrics["routes"]
        self.assertEqual(calls, [("A", "D", frozenset()), ("B", "D", frozenset()),
                                 ("X", "D", frozenset({"D_X", "X_D"}))])
        self.assertEqual(first["traversals"], [
            {"edge_id": "A_X", "depart_minute": 0, "arrive_minute": 2},
            {"edge_id": "X_C", "depart_minute": 2, "arrive_minute": 5},
            {"edge_id": "C_D", "depart_minute": 5, "arrive_minute": 8},
        ])
        self.assertEqual(first["reroutes"], [
            {"at_minute": 2, "node_id": "X", "station_id": "d", "closed_edge_ids": ["X_D"],
             "new_edge_ids": ["X_C", "C_D"]},
        ])
        self.assertEqual(second["traversals"], [
            {"edge_id": "B_D", "depart_minute": 0, "arrive_minute": 3},
        ])
        self.assertEqual(result.metrics["vehicle_minutes"], 11)
        self.assertEqual(result.metrics["final_stock"]["d"], 150)
        stops = result.solution["routes"][0]["stops"]
        self.assertEqual(stops[0]["edge_ids"], [])
        self.assertEqual(stops[1]["edge_ids"], ["A_X", "X_C", "C_D"])

    def test_closure_on_a_later_part_of_the_leg_triggers_replanning(self):
        case = detour_case()
        case["period"] = "evening"
        case["events"] = [{"at_minute": 1, "edge_ids": ["C_D"]}]

        result = simulate(case, detour_plan(), fake_path_for(case))

        route = result.metrics["routes"][0]
        self.assertEqual(route["edge_ids"], ["A_X", "X_D"])
        self.assertEqual(route["reroutes"], [
            {"at_minute": 2, "node_id": "X", "station_id": "d", "closed_edge_ids": ["C_D"],
             "new_edge_ids": ["X_D"]},
        ])
        self.assertTrue(_verify(case, result))

    def test_unreachable_detour_preserves_load_and_other_trucks_continue(self):
        case = detour_case()
        case["events"][0]["edge_ids"].append("X_C")

        result = simulate(case, detour_plan(), fake_path_for(case))

        self.assertIsNone(result.solution)
        self.assertFalse(result.metrics["complete"])
        self.assertIn("unreachable", result.metrics["failure_reason"])
        first, second = result.metrics["routes"]
        self.assertEqual(first["edge_ids"], ["A_X"])
        self.assertEqual(first["load"], 6)
        self.assertEqual(first["unserved_stops"], ["d"])
        self.assertIsNone(first["reroutes"][0]["new_edge_ids"])
        self.assertEqual(second["edge_ids"], ["B_D"])
        self.assertEqual(second["unserved_stops"], [])
        self.assertEqual(result.metrics["final_stock"]["d"], 144)
        self.assert_conservation(case, result.metrics)

    def test_deadline_prevents_entry_but_allows_arrival_on_the_boundary(self):
        case, plan = detour_case(), detour_plan()
        case["deadline_minutes"] = 7

        late = simulate(case, plan, fake_path_for(case))

        self.assertIsNone(late.solution)
        self.assertIn("deadline", late.metrics["failure_reason"])
        self.assertFalse(late.metrics["complete"])
        route = late.metrics["routes"][0]
        self.assertEqual(route["edge_ids"], ["A_X", "X_C"])
        self.assertEqual(route["minutes"], 5)
        self.assertEqual(route["unserved_stops"], ["d"])
        self.assert_conservation(case, late.metrics)

        case["deadline_minutes"] = 8
        on_time = simulate(case, plan, fake_path_for(case))
        self.assertTrue(on_time.metrics["complete"])
        self.assertTrue(_verify(case, on_time))

    def test_simultaneous_visits_use_id_order_and_drop_before_pickup(self):
        case = detour_case()
        case["events"] = []
        case["trucks"].reverse()
        next(edge for edge in case["edges"] if edge["id"] == "B_D")["travel_minutes"]["morning"] = 4
        for station, available, target in zip(case["stations"], (144, 6, 0), (138, 12, 0)):
            station.update(available=available, target=target)
        plan = {"routes": [
            {"truck_id": "v1", "stops": [{"station_id": "d", "pickup": 2}, {"station_id": "b", "drop": 2}]},
            {"truck_id": "v0", "stops": [{"station_id": "a", "pickup": 6},
                                         {"station_id": "d", "drop": 6, "pickup": 4},
                                         {"station_id": "b", "drop": 4}]},
        ]}

        result = simulate(case, plan, fake_path_for(case))

        van1, van0 = result.metrics["routes"]
        self.assertEqual(van1["visits"][0]["at_minute"], 4)
        self.assertEqual(van0["visits"][1]["at_minute"], 4)
        self.assertEqual(van0["visits"][1]["load_after"], 4)
        self.assertTrue(result.metrics["complete"])
        self.assertTrue(_verify(case, result))
        self.assert_conservation(case, result.metrics)

    def test_invalid_load_stock_and_capacity_raise_value_error(self):
        case = detour_case()
        case["stations"][0]["available"] = 11
        for stop, message in (({"drop": 1}, "insufficient load"),
                              ({"pickup": 12}, "insufficient stock"),
                              ({"pickup": 11}, "capacity exceeded")):
            with self.subTest(stop=stop):
                plan = {"routes": [{"truck_id": "v0", "stops": [{"station_id": "a", **stop}]}]}
                with self.assertRaisesRegex(ValueError, message):
                    simulate(case, plan, fake_path_for(case))

    def test_wrong_direction_is_unreachable_or_rejected_if_returned_by_router(self):
        case = detour_case()
        case["events"] = []
        case["edges"] = [edge for edge in case["edges"] if edge["id"] == "A_X"]
        case["trucks"][0]["start_node_id"] = "X"
        plan = {"routes": [{"truck_id": "v0", "stops": [{"station_id": "a", "pickup": 6}]}]}

        result = simulate(case, plan, fake_path_for(case))

        self.assertIsNone(result.solution)
        self.assertEqual(result.metrics["routes"][0]["traversals"], [])
        self.assertEqual(result.metrics["routes"][0]["unserved_stops"], ["a"])
        with self.assertRaisesRegex(ValueError, "disconnected"):
            simulate(case, plan, lambda *_: PathResult(("A_X",), 2, 1))

    def test_unbalanced_noop_is_exportable_and_lists_idle_trucks(self):
        case = detour_case()

        result = simulate(case, {"routes": []}, fake_path_for(case))

        self.assertFalse(result.metrics["complete"])
        self.assertEqual(result.metrics["unmet_target"], 12)
        self.assertEqual(result.solution, {"routes": [{"truck_id": "v0", "stops": []},
                                                      {"truck_id": "v1", "stops": []}]})
        self.assertTrue(_verify(case, result))

    def test_invalid_plans_raise_value_error(self):
        case = detour_case()
        path = fake_path_for(case)
        invalid_routes = [
            [{"truck_id": "missing", "stops": []}],
            [{"truck_id": "v0", "stops": []}, {"truck_id": "v0", "stops": []}],
            [{"truck_id": "v0", "stops": [{"station_id": "A"}]}],
            [{"truck_id": "v0", "stops": [{"station_id": "a", "pickup": -1}]}],
            [{"truck_id": "v0", "stops": [{"station_id": "a", "pickup": True}]}],
            [{"truck_id": "v0", "stops": [{"station_id": "a", "edge_ids": []}]}],
        ]
        for routes in invalid_routes:
            with self.subTest(routes=routes):
                with self.assertRaises(ValueError):
                    simulate(case, {"routes": routes}, path)
