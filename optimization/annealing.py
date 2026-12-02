"""Bounded simulated annealing over paired pickup and drop stops."""

from collections.abc import Callable
from copy import deepcopy
from functools import cache
from math import exp, isfinite
from random import Random
from time import perf_counter
from typing import NamedTuple

from core.contracts import EPS, Case, PathFinder, PathResult, Plan


class _Job(NamedTuple):
    source: str
    destination: str
    quantity: int


def _parse_plan(initial: Plan, trucks: dict, stations: dict) -> tuple[dict[str, list[_Job]], bool]:
    if (not isinstance(initial, dict) or set(initial) != {"routes"}
            or not isinstance(initial["routes"], list)):
        raise ValueError("Initial plan must contain a routes list")

    remaining = {sid: station["available"] - station["target"] for sid, station in stations.items()}
    routes: dict[str, list[_Job]] = {}
    for route in initial["routes"]:
        if not isinstance(route, dict) or set(route) != {"truck_id", "stops"}:
            raise ValueError("Each route must have truck_id and stops")
        truck_id = route["truck_id"]
        if not isinstance(truck_id, str) or truck_id not in trucks or truck_id in routes:
            raise ValueError(f"Unknown or duplicate truck: {truck_id!r}")
        stops = route["stops"]
        if not isinstance(stops, list) or len(stops) % 2:
            raise ValueError(f"Truck {truck_id}: expected adjacent pickup/drop pairs")

        jobs = []
        for pickup, drop in zip(stops[::2], stops[1::2]):
            for stop in (pickup, drop):
                if not isinstance(stop, dict) or set(stop) - {"station_id", "pickup", "drop"}:
                    raise ValueError(f"Truck {truck_id}: invalid stop fields")
                station_id = stop.get("station_id")
                if not isinstance(station_id, str) or station_id not in stations:
                    raise ValueError(f"Truck {truck_id}: unknown station {station_id!r}")
                if type(stop.get("pickup", 0)) is not int or type(stop.get("drop", 0)) is not int:
                    raise ValueError(f"Truck {truck_id}: stop quantities must be integers")

            quantity = pickup.get("pickup", 0)
            if (quantity <= 0 or drop.get("drop", 0) != quantity
                    or pickup.get("drop", 0) != 0 or drop.get("pickup", 0) != 0):
                raise ValueError(f"Truck {truck_id}: pickup/drop pairs must have equal positive quantities")
            if quantity > trucks[truck_id]["capacity"]:
                raise ValueError(f"Truck {truck_id}: pickup exceeds capacity")
            source, destination = pickup["station_id"], drop["station_id"]
            if remaining[source] < quantity or remaining[destination] > -quantity:
                raise ValueError(f"Truck {truck_id}: transfer {source!r} to {destination!r} exceeds surplus or deficit")
            remaining[source] -= quantity
            remaining[destination] += quantity
            jobs.append(_Job(source, destination, quantity))
        routes[truck_id] = jobs

    if routes.keys() != trucks.keys():
        raise ValueError("Initial plan must include every truck, including idle trucks")
    return routes, not any(remaining.values())


def _score(routes: dict[str, list[_Job]], trucks: dict, station_nodes: dict[str, str],
           path: Callable[[str, str], PathResult | None], deadline: float) -> tuple[float, float] | str:
    distance = makespan = 0.0
    for truck_id, jobs in routes.items():
        truck = trucks[truck_id]
        node = truck["start_node_id"]
        minutes = 0.0
        for source, destination, quantity in jobs:
            if quantity > truck["capacity"]:
                return f"Truck {truck_id}: pickup exceeds capacity"
            for station in (source, destination):
                target = station_nodes[station]
                leg = path(node, target)
                if leg is None:
                    return f"Truck {truck_id}: station {station!r} is unreachable from {node!r}"
                distance += leg.distance_km
                minutes += leg.minutes
                if minutes > deadline + EPS:
                    return f"Truck {truck_id}: estimated deadline exceeded at {station!r}"
                node = target
        makespan = max(makespan, minutes)
    return distance, makespan


def _neighbor(routes: dict[str, list[_Job]], rng: Random) -> dict[str, list[_Job]] | None:
    positions = [(truck_id, index) for truck_id, jobs in routes.items() for index in range(len(jobs))]
    candidate = {truck_id: jobs.copy() for truck_id, jobs in routes.items()}
    move = rng.randrange(3) if len(positions) > 1 else 0
    if move == 0:
        truck_id, index = rng.choice(positions)
        job = candidate[truck_id].pop(index)
        target_jobs = candidate[rng.choice(list(candidate))]
        target_jobs.insert(rng.randrange(len(target_jobs) + 1), job)
    else:
        (first, i), (second, j) = rng.sample(positions, 2)
        left, right = candidate[first][i], candidate[second][j]
        if move == 1:
            candidate[first][i], candidate[second][j] = right, left
        else:
            # Only equal quantities preserve the total delivered to each destination.
            if left.quantity != right.quantity:
                return None
            candidate[first][i] = _Job(left.source, right.destination, left.quantity)
            candidate[second][j] = _Job(right.source, left.destination, right.quantity)
    return candidate if candidate != routes else None


def optimize(case: Case, initial: Plan, path: PathFinder, *,
             seed: int = 42, iterations: int = 500,
             time_budget_s: float = 2.0) -> Plan:
    """Return the best statically feasible stop plan found within the budget."""
    if type(iterations) is not int or iterations < 0:
        raise ValueError("iterations must be a nonnegative integer")
    if (type(time_budget_s) not in (int, float) or time_budget_s < 0
            or (isinstance(time_budget_s, float) and not isfinite(time_budget_s))):
        raise ValueError("time_budget_s must be a finite nonnegative number")
    started = perf_counter() if time_budget_s else 0.0

    trucks = {truck["id"]: truck for truck in case["trucks"]}
    stations = {station["id"]: station for station in case["stations"]}
    station_nodes = {sid: station["node_id"] for sid, station in stations.items()}
    current, complete = _parse_plan(initial, trucks, stations)
    deadline = case["deadline_minutes"]

    @cache
    def static_path(source: str, target: str) -> PathResult | None:
        return path(source, target, frozenset())

    initial_score = _score(current, trucks, station_nodes, static_path, deadline)
    if isinstance(initial_score, str):
        raise ValueError(f"Invalid initial plan: {initial_score}")

    job_count = sum(map(len, current.values()))
    if not iterations or not complete or not job_count or (job_count == 1 and len(trucks) == 1):
        return deepcopy(initial)

    rng = Random(seed)
    best, best_score = current, initial_score
    current_energy = initial_score[0] + 0.02 * initial_score[1]
    start_temperature = max(0.1, 0.1 * current_energy)
    for iteration in range(iterations):
        if time_budget_s and perf_counter() - started >= time_budget_s:
            break
        candidate = _neighbor(current, rng)
        if candidate is None:
            continue
        score = _score(candidate, trucks, station_nodes, static_path, deadline)
        if isinstance(score, str):
            continue
        if score < best_score:
            best, best_score = candidate, score

        energy = score[0] + 0.02 * score[1]
        temperature = start_temperature * 0.01 ** (iteration / max(1, iterations - 1))
        delta = energy - current_energy
        if delta <= 0 or rng.random() < exp(-delta / temperature):
            current, current_energy = candidate, energy

    if best_score == initial_score:
        return deepcopy(initial)
    routes = []
    for truck_id, jobs in best.items():
        stops = []
        for source, destination, quantity in jobs:
            stops.extend(({"station_id": source, "pickup": quantity},
                          {"station_id": destination, "drop": quantity}))
        routes.append({"truck_id": truck_id, "stops": stops})
    return {"routes": routes}
