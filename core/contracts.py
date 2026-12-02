"""Frozen interfaces shared by the five owned modules."""

from dataclasses import dataclass
from typing import Protocol, Any

Case = dict[str, Any]
Plan = dict[str, Any]  # Plain routes/stops dictionary; no edge_ids internally.
EPS = 1e-9


@dataclass(frozen=True)
class PathResult:
    edge_ids: tuple[str, ...]
    minutes: float
    distance_km: float


class PathFinder(Protocol):
    def __call__(self, source: str, target: str,
                 closed: frozenset[str] = frozenset()) -> PathResult | None: ...


@dataclass(frozen=True)
class SimulationResult:
    solution: Plan | None  # Explicit paths if all stops served; otherwise None.
    metrics: dict[str, Any]
