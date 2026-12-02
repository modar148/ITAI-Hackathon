"""Deterministic TEST DOUBLES only. Never import these in normal solving."""

from copy import deepcopy
from heapq import heappop, heappush
from pathlib import Path

from core.contracts import Case, EPS, PathFinder, PathResult, Plan, SimulationResult
from core.io import evaluate_official, load_case


def detour_case() -> Case:
    """Return a fresh copy of the supplied edge_closure_detour control."""
    return load_case(Path(__file__).resolve().parents[1] / "benchmarks_v2/cases/edge_closure_detour.json")


def detour_plan() -> Plan:
    """A hand-written feasible stop plan, independent of any allocator."""
    return {"routes": [
        {"truck_id": "v0", "stops": [{"station_id": "a", "pickup": 6},
                                      {"station_id": "d", "drop": 6}]},
        {"truck_id": "v1", "stops": [{"station_id": "b", "pickup": 6},
                                      {"station_id": "d", "drop": 6}]},
    ]}


def fake_path_for(case: Case) -> PathFinder:
    """Independent Dijkstra TEST DOUBLE using directed IDs and current closures."""
    period = case["period"]
    outgoing: dict[str, list[dict]] = {}
    for edge in case["edges"]:
        outgoing.setdefault(edge["from"], []).append(edge)
    for roads in outgoing.values():
        roads.sort(key=lambda edge: edge["id"])

    def path(source: str, target: str,
             closed: frozenset[str] = frozenset()) -> PathResult | None:
        if source == target:
            return PathResult((), 0.0, 0.0)
        queue = [(0.0, 0.0, (), source)]
        best: dict[str, tuple[float, float, tuple[str, ...]]] = {}
        while queue:
            minutes, km, ids, node = heappop(queue)
            cost = (minutes, km, ids)
            if node in best and best[node] <= cost:
                continue
            best[node] = cost
            if node == target:
                return PathResult(ids, minutes, km)
            for edge in outgoing.get(node, []):
                if edge["id"] not in closed:
                    heappush(queue, (minutes + edge["travel_minutes"][period],
                                     km + edge["distance_km"], ids + (edge["id"],), edge["to"]))
        return None

    return path


def fake_simulate(case: Case, plan: Plan, path: PathFinder) -> SimulationResult:
    """TEST DOUBLE: attach closure-aware paths, then use the official replay.

    This is deliberately separate from simulation.engine and is suitable only
    for wiring checks on small fixtures, not performance or algorithm claims.
    """
    roads = {edge["id"]: edge for edge in case["edges"]}
    stations = {station["id"]: station["node_id"] for station in case["stations"]}
    trucks = {truck["id"]: truck for truck in case["trucks"]}
    if set(plan) != {"routes"} or {r["truck_id"] for r in plan["routes"]} != set(trucks):
        raise ValueError("Test plan needs exactly one route per truck")
    explicit = deepcopy(plan)
    reroutes: dict[str, list[dict]] = {tid: [] for tid in trucks}
    for route in explicit["routes"]:
        tid = route["truck_id"]
        node = trucks[tid]["start_node_id"]
        minute = 0.0
        for stop in route["stops"]:
            if "edge_ids" in stop:
                raise ValueError("Test stop plan must omit edge_ids")
            sid = stop["station_id"]
            target = stations[sid]
            leg: list[str] = []
            closed = frozenset(eid for event in case["events"]
                                if event["at_minute"] <= minute + EPS for eid in event["edge_ids"])
            initial = path(node, target, closed)
            if initial is None:
                raise ValueError(f"TEST DOUBLE cannot reach {sid}")
            remaining = list(initial.edge_ids)
            while node != target:
                closed = frozenset(eid for event in case["events"]
                                    if event["at_minute"] <= minute + EPS for eid in event["edge_ids"])
                if not remaining or remaining[0] in closed:
                    blocked = sorted(closed.intersection(remaining))
                    replacement = path(node, target, closed)
                    if replacement is None:
                        raise ValueError(f"TEST DOUBLE cannot reach {sid}")
                    remaining = list(replacement.edge_ids)
                    reroutes[tid].append({"at_minute": minute, "node_id": node,
                                          "station_id": sid, "closed_edge_ids": blocked,
                                          "new_edge_ids": remaining.copy()})
                eid = remaining.pop(0)
                edge = roads[eid]
                if edge["from"] != node:
                    raise ValueError("TEST DOUBLE path is disconnected")
                minute += edge["travel_minutes"][case["period"]]
                node = edge["to"]
                leg.append(eid)
            stop["edge_ids"] = leg
    metrics = evaluate_official(case, explicit)
    # Explicit replay cannot infer a routing decision; retain the fake's log.
    for route in metrics["routes"]:
        route["reroutes"] = reroutes[route["truck_id"]]
    metrics["reroute_count"] = sum(map(len, reroutes.values()))
    return SimulationResult(explicit, metrics)
