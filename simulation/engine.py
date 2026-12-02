"""Execute a fleet stop plan in simulation time and record its actual paths."""

from collections import deque
from dataclasses import dataclass, field
from heapq import heapify, heappop, heappush
from sys import float_info
from typing import Any

from core.contracts import Case, EPS, PathFinder, Plan, SimulationResult


@dataclass(frozen=True, slots=True)
class _Road:
    source: str
    target: str
    minutes: float
    distance_km: float


@dataclass(slots=True)
class _TruckRun:
    stops: list[dict[str, Any]]
    capacity: int
    load: int
    minutes: float = 0.0
    distance_km: float = 0.0
    remaining: deque[str] | None = None
    leg_edges: list[str] = field(default_factory=list)
    served_stops: list[dict] = field(default_factory=list)
    edge_ids: list[str] = field(default_factory=list)
    traversals: list[dict] = field(default_factory=list)
    visits: list[dict] = field(default_factory=list)
    reroutes: list[dict] = field(default_factory=list)


def _index(items: Any, label: str) -> dict[str, dict]:
    if not isinstance(items, list):
        raise ValueError(f"Expected a list of {label} records")
    records = {}
    for item in items:
        key = item.get("id") if isinstance(item, dict) else None
        if not isinstance(key, str) or not key or key in records:
            raise ValueError(f"Invalid or repeated {label} ID: {key!r}")
        records[key] = item
    return records


def _known_id(value: Any, records: dict, label: str) -> str:
    if not isinstance(value, str) or value not in records:
        raise ValueError(f"Unknown {label}: {value!r}")
    return value


def _quantity(value: Any, label: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{label} must be a nonnegative integer")
    return value


def _number(value: Any, label: str, *, allow_zero: bool = False) -> float:
    if (type(value) not in (int, float) or not 0 <= value <= float_info.max
            or (value == 0 and not allow_zero)):
        raise ValueError(f"Invalid {label}: {value!r}")
    return float(value)


def _roads_for(case: Case, nodes: dict) -> dict[str, _Road]:
    period = case.get("period")
    if not isinstance(period, str) or not period:
        raise ValueError("Invalid case period")
    roads = {}
    for edge_id, edge in _index(case.get("edges"), "edge").items():
        weights = edge.get("travel_minutes")
        if not isinstance(weights, dict):
            raise ValueError(f"{edge_id}: expected travel_minutes by period")
        roads[edge_id] = _Road(
            _known_id(edge.get("from"), nodes, f"source node on {edge_id}"),
            _known_id(edge.get("to"), nodes, f"target node on {edge_id}"),
            _number(weights.get(period), f"{period} travel minutes on {edge_id}"),
            _number(edge.get("distance_km"), f"distance on {edge_id}"),
        )
    return roads


def _closures(case: Case, roads: dict[str, _Road]) -> list[tuple[float, frozenset[str]]]:
    events = case.get("events")
    if not isinstance(events, list):
        raise ValueError("Expected a list of closure events")
    closures = []
    for event in events:
        if not isinstance(event, dict) or not isinstance(event.get("edge_ids"), list):
            raise ValueError("Expected edge_ids in closure event")
        minute = _number(event.get("at_minute"), "closure minute", allow_zero=True)
        edge_ids = frozenset(_known_id(eid, roads, "closed edge") for eid in event["edge_ids"])
        closures.append((minute, edge_ids))
    return sorted(closures, key=lambda event: event[0])


def _read_plan(plan: Plan, trucks: dict, stations: dict) -> dict[str, list[dict]]:
    if (not isinstance(plan, dict) or set(plan) != {"routes"}
            or not isinstance(plan["routes"], list)):
        raise ValueError("Plan must contain only a routes list")
    plans = {}
    for route in plan["routes"]:
        if not isinstance(route, dict) or set(route) != {"truck_id", "stops"}:
            raise ValueError("Each route must contain truck_id and stops")
        truck_id = _known_id(route["truck_id"], trucks, "truck")
        stops = route["stops"]
        if truck_id in plans or not isinstance(stops, list):
            raise ValueError(f"{truck_id}: repeated route or invalid stops list")
        for stop in stops:
            if not isinstance(stop, dict) or set(stop) - {"station_id", "pickup", "drop"}:
                raise ValueError(f"{truck_id}: internal stops take station_id and optional pickup and drop")
            station_id = _known_id(stop.get("station_id"), stations, "station")
            _quantity(stop.get("pickup", 0), f"{truck_id}: pickup at {station_id}")
            _quantity(stop.get("drop", 0), f"{truck_id}: drop at {station_id}")
        plans[truck_id] = stops
    return plans


def _find_leg(path: PathFinder, roads: dict[str, _Road], source: str, target: str,
              closed: frozenset[str]) -> deque[str] | None:
    if source == target:
        return deque()
    result = path(source, target, closed)
    if result is None:
        return None

    node = source
    remaining = deque()
    for edge_id in result.edge_ids:
        edge = roads[_known_id(edge_id, roads, "edge in path")]
        if edge.source != node or edge_id in closed:
            raise ValueError(f"Path uses disconnected or closed edge {edge_id!r} from {node!r}")
        remaining.append(edge_id)
        node = edge.target
    if node != target:
        raise ValueError(f"Path from {source!r} does not reach {target!r}")
    return remaining


def _serve_stop(run: _TruckRun, stop: dict, stock: dict[str, int],
                minute: float, truck_id: str) -> None:
    station_id = stop["station_id"]
    pickup, drop = stop.get("pickup", 0), stop.get("drop", 0)
    if drop > run.load:
        raise ValueError(f"{truck_id}: insufficient load at {station_id}")
    if pickup > stock[station_id] + drop:
        raise ValueError(f"{truck_id}: insufficient stock at {station_id}")
    load = run.load - drop + pickup
    if load > run.capacity:
        raise ValueError(f"{truck_id}: capacity exceeded at {station_id}")

    stock[station_id] += drop - pickup
    run.load = load
    run.visits.append({"station_id": station_id, "at_minute": minute,
                       "pickup": pickup, "drop": drop, "load_after": load,
                       "edges_traversed": len(run.edge_ids)})
    # Export the whole driven leg, including any prefix before the reroute.
    run.served_stops.append({**stop, "edge_ids": run.leg_edges})
    run.leg_edges = []
    run.remaining = None


def simulate(case: Case, plan: Plan, path: PathFinder) -> SimulationResult:
    """Replay trucks concurrently, routing with only the closures known so far."""
    if not isinstance(case, dict):
        raise ValueError("Case must be an object")
    nodes = _index(case.get("nodes"), "node")
    roads = _roads_for(case, nodes)
    stations = _index(case.get("stations"), "station")
    trucks = _index(case.get("trucks"), "truck")
    plans = _read_plan(plan, trucks, stations)
    deadline = _number(case.get("deadline_minutes"), "deadline", allow_zero=True)
    events = _closures(case, roads)
    station_nodes = {sid: _known_id(station.get("node_id"), nodes, f"node for {sid}")
                     for sid, station in stations.items()}
    stock = {sid: _quantity(station.get("available"), f"stock at {sid}")
             for sid, station in stations.items()}
    targets = {sid: _quantity(station.get("target"), f"target at {sid}")
               for sid, station in stations.items()}

    runs = {}
    queue = []
    for truck_id, truck in trucks.items():
        node = _known_id(truck.get("start_node_id"), nodes, f"start node for {truck_id}")
        capacity = _quantity(truck.get("capacity"), f"capacity for {truck_id}")
        load = _quantity(truck.get("initial_load"), f"initial load for {truck_id}")
        if load > capacity:
            raise ValueError(f"{truck_id}: initial load exceeds capacity")
        runs[truck_id] = _TruckRun(plans.get(truck_id, []), capacity, load)
        queue.append((0.0, truck_id, node))
    heapify(queue)

    closed: frozenset[str] = frozenset()
    next_event = 0
    failures = []
    while queue:
        # Arrival commits the truck's next position. Equal times are ordered by truck ID.
        minute, truck_id, node = heappop(queue)
        run = runs[truck_id]
        run.minutes = minute
        # Closures at this time affect the next entry, including one made immediately on arrival.
        while next_event < len(events) and events[next_event][0] <= minute + EPS:
            closed = closed.union(events[next_event][1])
            next_event += 1

        while len(run.served_stops) < len(run.stops):
            stop = run.stops[len(run.served_stops)]
            station_id = stop["station_id"]
            target = station_nodes[station_id]
            if run.remaining is None:
                run.remaining = _find_leg(path, roads, node, target, closed)
            elif blocked := closed.intersection(run.remaining):
                run.remaining = _find_leg(path, roads, node, target, closed)
                run.reroutes.append({"at_minute": minute, "node_id": node,
                                     "station_id": station_id, "closed_edge_ids": sorted(blocked),
                                     "new_edge_ids": (list(run.remaining)
                                                      if run.remaining is not None else None)})

            if run.remaining is None:
                failures.append(f"{truck_id}: {station_id} is unreachable from {node} at minute {minute:g}")
                break
            if not run.remaining:
                _serve_stop(run, stop, stock, minute, truck_id)
                continue

            edge_id = run.remaining.popleft()
            road = roads[edge_id]
            arrival = minute + road.minutes
            if arrival > deadline + EPS:
                failures.append(f"{truck_id}: deadline prevents entry to {edge_id} at minute {minute:g}")
                break
            run.leg_edges.append(edge_id)
            run.edge_ids.append(edge_id)
            run.distance_km += road.distance_km
            run.traversals.append({"edge_id": edge_id, "depart_minute": minute, "arrive_minute": arrival})
            heappush(queue, (arrival, truck_id, road.target))
            break

    routes = [{"truck_id": tid, "edge_ids": run.edge_ids, "traversals": run.traversals,
               "visits": run.visits, "minutes": run.minutes, "distance_km": run.distance_km,
               "load": run.load, "reroutes": run.reroutes,
               "unserved_stops": [stop["station_id"] for stop in run.stops[len(run.served_stops):]]}
              for tid, run in runs.items()]
    served_all = all(not route["unserved_stops"] for route in routes)
    unmet = sum(max(0, target - stock[sid]) for sid, target in targets.items())
    total_target = sum(targets.values())
    metrics = {"unmet_target": unmet, "target_coverage": 1 - unmet / total_target if total_target else 1.0,
               "makespan_minutes": max((run.minutes for run in runs.values()), default=0.0),
               "distance_km": sum((run.distance_km for run in runs.values()), 0.0),
               "vehicle_minutes": sum((run.minutes for run in runs.values()), 0.0),
               "reroute_count": sum(len(run.reroutes) for run in runs.values()),
               "complete": served_all and stock == targets and all(run.load == 0 for run in runs.values()),
               "final_stock": stock, "routes": routes}
    if failures:
        metrics["failure_reason"] = "\n".join(failures)
    solution = None
    if served_all:
        solution = {"routes": [{"truck_id": tid, "stops": run.served_stops} for tid, run in runs.items()]}
    return SimulationResult(solution, metrics)
