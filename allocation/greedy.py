"""Task 2 allocation interface; implementation belongs on task/greedy."""

from core.contracts import Case, PathFinder, Plan


def build_plan(case: Case, path: PathFinder) -> Plan:
    """Build a feasible edge-free stop plan, including idle trucks."""
    raise NotImplementedError("Task 2: build_plan")
