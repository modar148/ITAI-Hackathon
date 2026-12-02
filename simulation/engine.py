"""Task 4 simulator interface; implementation belongs on task/simulation."""

from core.contracts import Case, PathFinder, Plan, SimulationResult


def simulate(case: Case, plan: Plan, path: PathFinder) -> SimulationResult:
    """Execute a stop plan with timed closures and export actual paths."""
    raise NotImplementedError("Task 4: simulate")
