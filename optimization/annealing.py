"""Task 3 optimizer interface; implementation belongs on task/annealing."""

from core.contracts import Case, PathFinder, Plan


def optimize(case: Case, initial: Plan, path: PathFinder, *,
             seed: int = 42, iterations: int = 500,
             time_budget_s: float = 2.0) -> Plan:
    """Return the best statically feasible stop plan found within the budget."""
    raise NotImplementedError("Task 3: optimize")
