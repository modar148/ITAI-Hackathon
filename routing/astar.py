"""Fastest directed paths with an admissible A* time heuristic."""

from dataclasses import dataclass
from functools import lru_cache
from heapq import heappop, heappush
from math import hypot, isfinite

from core.contracts import Case, EPS, PathResult


@dataclass(frozen=True)
class _Edge:
    id: str
    source: str
    target: str
    minutes: float
    km: float


def _better(candidate: tuple[float, float], incumbent: tuple[float, float]) -> bool:
    """Compare time first, then distance when times tie within tolerance."""
    return (candidate[0] < incumbent[0] - EPS or
            (abs(candidate[0] - incumbent[0]) <= EPS and
             candidate[1] < incumbent[1] - EPS))


class RoadRouter:
    def __init__(self, case: Case) -> None:
        """Copy one case's directed graph and fixed traffic-period weights."""
        try:
            period = case["period"]
            if period not in ("morning", "daytime", "evening", "night"):
                raise ValueError(f"Unknown traffic period: {period}")
            nodes = {node["id"]: node for node in case["nodes"]}
            if len(nodes) != len(case["nodes"]) or not nodes:
                raise ValueError("Node IDs must be unique and nonempty")
            self._nodes = frozenset(nodes)
            self._outgoing: dict[str, list[_Edge]] = {node: [] for node in nodes}
            self._edge_ids: set[str] = set()
            for road in case["edges"]:
                edge = _Edge(road["id"], road["from"], road["to"],
                             float(road["travel_minutes"][period]), float(road["distance_km"]))
                if (edge.id in self._edge_ids or edge.source not in nodes or
                        edge.target not in nodes or edge.source == edge.target or
                        not isfinite(edge.minutes) or edge.minutes <= 0 or
                        not isfinite(edge.km) or edge.km <= 0):
                    raise ValueError(f"Invalid directed edge: {edge.id}")
                self._edge_ids.add(edge.id)
                self._outgoing[edge.source].append(edge)
            for edges in self._outgoing.values():
                edges.sort(key=lambda edge: edge.id)
        except (KeyError, TypeError, OverflowError) as error:
            raise ValueError(f"Invalid road graph: {error}") from error

        # A missing or unusable coordinate disables the heuristic for the graph.
        self._coordinates: dict[str, tuple[float, float]] = {}
        try:
            for node_id, node in nodes.items():
                x, y = float(node["x_km"]), float(node["y_km"])
                if not isfinite(x) or not isfinite(y):
                    raise ValueError("Non-finite coordinate")
                self._coordinates[node_id] = (x, y)
        except (KeyError, TypeError, ValueError, OverflowError):
            self._coordinates.clear()

        bounds = []
        if self._coordinates:
            for edges in self._outgoing.values():
                for edge in edges:
                    a, b = self._coordinates[edge.source], self._coordinates[edge.target]
                    displacement = hypot(a[0] - b[0], a[1] - b[1])
                    if displacement > 0:
                        coefficient = edge.minutes / displacement
                        if isfinite(coefficient) and coefficient > 0:
                            bounds.append(coefficient)
        self._minutes_per_coordinate_km = min(bounds) if bounds else 0.0
        self._search = lru_cache(maxsize=16_384)(self._search_uncached)

    def _heuristic(self, node: str, target: str) -> float:
        # Every edge costs at least k times its coordinate displacement;
        # triangle inequality makes this a safe lower bound on remaining time.
        if not self._minutes_per_coordinate_km:
            return 0.0  # With h=0, this A* search is Dijkstra's algorithm.
        a, b = self._coordinates[node], self._coordinates[target]
        return self._minutes_per_coordinate_km * hypot(a[0] - b[0], a[1] - b[1])

    def path(self, source: str, target: str,
             closed: frozenset[str] = frozenset()) -> PathResult | None:
        """Return fastest time, breaking ties by km, or None if unreachable."""
        if source not in self._nodes or target not in self._nodes:
            raise ValueError(f"Unknown node: {source if source not in self._nodes else target}")
        try:
            blocked = frozenset(closed)
        except TypeError as error:
            raise ValueError("closed must contain edge IDs") from error
        unknown = blocked - self._edge_ids
        if unknown:
            raise ValueError(f"Unknown closed edge ID: {sorted(map(str, unknown))[0]}")
        if source == target:
            return PathResult((), 0.0, 0.0)
        return self._search(source, target, blocked)

    def _search_uncached(self, source: str, target: str,
                         closed: frozenset[str]) -> PathResult | None:
        best: dict[str, tuple[float, float]] = {source: (0.0, 0.0)}
        parent: dict[str, _Edge] = {}
        queue = [(self._heuristic(source, target), 0.0, 0.0, source)]
        best_goal: tuple[float, float] | None = None
        while queue:
            estimate, minutes, km, node = heappop(queue)
            if best_goal is not None and estimate > best_goal[0] + EPS:
                break
            if _better(best[node], (minutes, km)):
                continue  # An improved entry has already replaced this one.
            if node == target:
                if best_goal is None or _better((minutes, km), best_goal):
                    best_goal = (minutes, km)
                # Continue through equal-time possibilities for the km tie-break.
                continue
            for edge in self._outgoing[node]:
                if edge.id in closed:
                    continue
                following = edge.target
                cost = (minutes + edge.minutes, km + edge.km)
                if following not in best or _better(cost, best[following]):
                    best[following] = cost
                    parent[following] = edge
                    heappush(queue, (cost[0] + self._heuristic(following, target),
                                     cost[0], cost[1], following))
        if best_goal is None:
            return None
        route = []
        node = target
        while node != source:
            edge = parent[node]
            route.append(edge.id)
            node = edge.source
        # The shortest-time path need not be the shortest-distance path.
        return PathResult(tuple(reversed(route)), *best_goal)
