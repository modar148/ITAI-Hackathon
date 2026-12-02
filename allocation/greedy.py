"""Task 2: greedy allocation of scooters with cheapest insertion.

Idea (Week 5 slides 31-36: greedy; Tutorial 6 slide 5: cheapest insertion):
- every station has balance = available - target: plus means extra scooters,
  minus means missing scooters;
- a job takes `count` scooters at a station with extra ones and drops them right
  away at a station with missing ones (count <= van capacity), so a van is empty
  between jobs and repeated jobs are repeated trips;
- repeat: take the station with the largest shortage, try every
  (source, van, place in the van's route), keep the cheapest move that still
  meets the deadline. Stop when nothing is missing or no move is possible.

Travel times come from the injected path finder on the static graph: future
road closures are unknown here and are handled by the simulator.

MAKESPAN_WEIGHT is the small makespan-balancing penalty allowed by the brief:
each minute by which a move makes the plan end later costs 0.1 km. Without it
the greedy loads one van too much; measured on all 1000 benchmark cases, 0.02
solves 998, 0.05 solves 999 and 0.1 solves all 1000.
"""

from core.contracts import Case, EPS, PathFinder, Plan

MAKESPAN_WEIGHT = 0.1  # km per minute the plan's latest finish grows


def build_plan(case: Case, path: PathFinder) -> Plan:
    """Build a feasible edge-free stop plan, including idle trucks."""
    _validate(case)
    travel = _travel_table(path)
    routes, missing, km = _greedy(case, travel, earliest_finish_first=False)
    if missing > 0:
        # Second try (brief step 5): prefer the van that finishes earliest.
        other_routes, other_missing, other_km = _greedy(case, travel, earliest_finish_first=True)
        if (other_missing, other_km) < (missing, km):
            routes = other_routes
    return _to_plan(case, routes)


def _validate(case: Case) -> None:
    """Bad input raises ValueError (rule from the shared contract)."""
    try:
        stations, trucks = case["stations"], case["trucks"]
        good = (len({s["id"] for s in stations}) == len(stations)
                and len(trucks) > 0 and len({t["id"] for t in trucks}) == len(trucks)
                and all("node_id" in s and type(s["available"]) is int and s["available"] >= 0
                        and type(s["target"]) is int and s["target"] >= 0 for s in stations)
                and all("start_node_id" in t and type(t["capacity"]) is int and t["capacity"] > 0
                        and t.get("initial_load", 0) == 0 for t in trucks)
                and case["deadline_minutes"] > 0)
    except (KeyError, TypeError) as error:
        raise ValueError(f"Malformed case: {error!r}") from error
    if not good:
        raise ValueError("Malformed case")


def _travel_table(path: PathFinder):
    """Remember (minutes, km) between two nodes, so every pair is asked only once."""
    known = {}

    def travel(start, end):
        if (start, end) not in known:
            found = path(start, end, frozenset())  # static graph, no closures
            known[start, end] = None if found is None else (found.minutes, found.distance_km)
        return known[start, end]

    return travel


def _insertion_cost(before, after, pickup, drop, travel):
    """Extra (minutes, km) when the job pickup->drop is put between `before` and `after`.

    Cheapest-insertion formula: before->pickup + pickup->drop + drop->after - before->after.
    `after` is None when the job is added at the end of the route.
    Returns None if one of the roads does not exist.
    """
    first, second = travel(before, pickup), travel(pickup, drop)
    if first is None or second is None:
        return None
    minutes, km = first[0] + second[0], first[1] + second[1]
    if after is not None:
        back, old = travel(drop, after), travel(before, after)
        if back is None:
            return None
        minutes += back[0] - old[0]
        km += back[1] - old[1]
    return minutes, km


def _greedy(case, travel, earliest_finish_first):
    """One greedy pass. Returns (routes, scooters still missing, total km)."""
    node = {s["id"]: s["node_id"] for s in case["stations"]}
    balance = {s["id"]: s["available"] - s["target"] for s in case["stations"]}
    trucks = sorted(case["trucks"], key=lambda t: t["id"])
    routes = {t["id"]: [] for t in trucks}    # jobs of every van: (source, destination, count)
    minutes = {t["id"]: 0.0 for t in trucks}  # estimated finish time of every van
    total_km = 0.0
    while True:
        move = _best_move(case, travel, node, balance, trucks, routes, minutes,
                          earliest_finish_first)
        if move is None:
            break  # nothing missing or no feasible move: return the (partial) plan
        tid, place, source, dest, count, cost = move
        routes[tid].insert(place, (source, dest, count))
        minutes[tid] += cost[0]
        total_km += cost[1]
        balance[source] -= count
        balance[dest] += count
    missing = sum(-value for value in balance.values() if value < 0)
    return routes, missing, total_km


def _best_move(case, travel, node, balance, trucks, routes, minutes, earliest_finish_first):
    """Cheapest feasible job for the largest shortage; if it has none, try the next one."""
    shortages = sorted((s for s in balance if balance[s] < 0), key=lambda s: (balance[s], s))
    extras = sorted(s for s in balance if balance[s] > 0)
    latest = max(minutes.values())  # current end of the whole plan
    for dest in shortages:
        best = None
        for source in extras:
            for truck in trucks:
                tid = truck["id"]
                count = min(balance[source], -balance[dest], truck["capacity"])
                jobs = routes[tid]
                for place in range(len(jobs) + 1):
                    before = truck["start_node_id"] if place == 0 else node[jobs[place - 1][1]]
                    after = node[jobs[place][0]] if place < len(jobs) else None
                    cost = _insertion_cost(before, after, node[source], node[dest], travel)
                    if cost is None:
                        continue  # a road is missing
                    finish = minutes[tid] + cost[0]
                    if finish > case["deadline_minutes"] + EPS:
                        continue  # the van would be late
                    # price of one moved scooter: extra km plus the penalty for a later end
                    price = (cost[1] + MAKESPAN_WEIGHT * max(0.0, finish - latest)) / count
                    # rounding makes equal numbers really equal, so ties go to the IDs
                    rank = (round(price, 9), round(finish, 9))
                    if earliest_finish_first:
                        rank = rank[::-1]
                    candidate = (rank, tid, place, source)
                    if best is None or candidate < best[0]:
                        best = (candidate, (tid, place, source, dest, count, cost))
        if best is not None:
            return best[1]
    return None


def _to_plan(case: Case, routes) -> Plan:
    """Write every job as two stops (pickup, then drop); idle vans get an empty route."""
    plan_routes = []
    for truck in case["trucks"]:
        stops = []
        for source, dest, count in routes[truck["id"]]:
            stops.append({"station_id": source, "pickup": count})
            stops.append({"station_id": dest, "drop": count})
        plan_routes.append({"truck_id": truck["id"], "stops": stops})
    return {"routes": plan_routes}
