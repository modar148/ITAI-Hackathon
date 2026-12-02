"""Task 1 router interface; implementation belongs on task/astar."""

from core.contracts import Case, PathResult


class RoadRouter:
    def __init__(self, case: Case) -> None:
        """Prepare a traffic-aware directed graph for one case."""
        raise NotImplementedError("Task 1: RoadRouter")

    def path(self, source: str, target: str,
             closed: frozenset[str] = frozenset()) -> PathResult | None:
        """Return the fastest available directed path, or None."""
        raise NotImplementedError("Task 1: RoadRouter.path")
