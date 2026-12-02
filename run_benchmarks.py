"""Batch runner for our two methods, with supplied baseline joined for context."""

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, median
from time import perf_counter

from core.io import load_case, write_json
from main import solve_case

ROOT = Path(__file__).resolve().parent
FIELDS = ("case_id", "difficulty", "period", "method", "status", "verified",
          "complete", "unmet_target", "distance_km", "makespan_minutes",
          "vehicle_minutes", "reroute_count", "runtime_ms", "error",
          "baseline_complete", "baseline_distance_km", "baseline_makespan_minutes")


def select_cases(paths: list[Path], limit_per_group: int | None) -> list[Path]:
    """All nine controls plus the first sorted N in each difficulty/period."""
    selected: list[Path] = []
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for path in sorted(paths):
        case = load_case(path)
        group = (case["difficulty"], case["period"])
        if case["difficulty"] == "edge" or limit_per_group is None or counts[group] < limit_per_group:
            selected.append(path)
            counts[group] += 1
    return selected


def baseline_rows(path: Path) -> dict[str, dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return {row["case_id"]: row for row in csv.DictReader(stream)
                if row["method"] == "greedy"}


def aggregate(rows: list[dict], baseline: dict[str, dict[str, str]]) -> list[dict]:
    """Summarize groups; distance comparisons use shared verified completions."""
    groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
    own_greedy = {r["case_id"]: r for r in rows if r["method"] == "greedy"}
    for row in rows:
        groups[(row["difficulty"], row["period"], row["method"])].append(row)
    output = []
    for (difficulty, period, method), group in sorted(groups.items()):
        valid = [r for r in group if r.get("verified") is True and r.get("complete") is True]
        shared = [r for r in valid if baseline.get(r["case_id"], {}).get("complete") == "True"
                  and (method == "greedy" or (own_greedy.get(r["case_id"], {}).get("verified") is True
                       and own_greedy[r["case_id"]].get("complete") is True))]
        times = [r["runtime_ms"] for r in group]
        def stats(field: str) -> tuple[float | None, float | None]:
            values = [float(r[field]) for r in shared]
            return (mean(values), median(values)) if values else (None, None)
        distances = stats("distance_km")
        makespans = stats("makespan_minutes")
        def improvement(reference: list[float], current: list[float]) -> float | None:
            return 100 * (mean(reference) - mean(current)) / mean(reference) if reference and mean(reference) else None
        current = [float(r["distance_km"]) for r in shared]
        base = [float(baseline[r["case_id"]]["distance_km"]) for r in shared]
        own = [float(own_greedy[r["case_id"]]["distance_km"]) for r in shared]
        output.append({"difficulty": difficulty, "period": period, "method": method,
                       "cases": len(group), "shared_complete_valid_cases": len(shared),
                       "errors": sum(r["status"] == "error" for r in group),
                       "incomplete": sum(r.get("complete") is False for r in group),
                       "verification_rate": len([r for r in group if r.get("verified") is True]) / len(group),
                       "completion_rate": len(valid) / len(group),
                       "mean_distance_km": distances[0], "median_distance_km": distances[1],
                       "mean_makespan_minutes": makespans[0], "median_makespan_minutes": makespans[1],
                       "distance_improvement_over_baseline_pct": improvement(base, current),
                       "distance_improvement_over_own_greedy_pct": improvement(own, current),
                       "mean_runtime_ms": mean(times), "median_runtime_ms": median(times)})
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--all", action="store_true")
    selection.add_argument("--limit-per-group", type=int, default=3)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--iterations", type=int, default=500)
    parser.add_argument("--time-budget-s", type=float, default=2.0)
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/benchmarks.csv")
    args = parser.parse_args()
    if args.limit_per_group is not None and args.limit_per_group < 0:
        parser.error("--limit-per-group must be nonnegative")
    if args.iterations < 0 or args.time_budget_s < 0:
        parser.error("budgets must be nonnegative")
    paths = select_cases(list((ROOT / "benchmarks_v2/cases").glob("*.json")),
                         None if args.all else args.limit_per_group)
    baseline = baseline_rows(ROOT / "benchmarks_v2/results/baseline.csv")
    rows: list[dict] = []
    for path in paths:
        case = load_case(path)
        for method in ("greedy", "optimized"):
            row = {"case_id": case["id"], "difficulty": case["difficulty"],
                   "period": case["period"], "method": method,
                   "status": "error", "verified": False}
            base = baseline.get(case["id"], {})
            row.update(baseline_complete=base.get("complete", ""),
                       baseline_distance_km=base.get("distance_km", ""),
                       baseline_makespan_minutes=base.get("makespan_minutes", ""))
            started = perf_counter()
            try:
                result = solve_case(case, method=method, seed=args.seed,
                                    iterations=args.iterations, time_budget_s=args.time_budget_s)
                row.update({key: result.metrics[key] for key in
                            ("complete", "unmet_target", "distance_km", "makespan_minutes",
                             "vehicle_minutes", "reroute_count")})
                row.update(status="ok", verified=result.solution is not None, error="")
            except Exception as error:  # Keep a failed case from aborting the batch.
                row["error"] = f"{type(error).__name__}: {error}"
            row["runtime_ms"] = (perf_counter() - started) * 1000
            rows.append(row)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    summary = {"sample_size": len(paths), "run_count": len(rows), "seed": args.seed,
               "iterations": args.iterations, "time_budget_s": args.time_budget_s,
               "groups": aggregate(rows, baseline)}
    write_json(args.output.with_suffix(".summary.json"), summary)
    print(json.dumps({"sample_size": len(paths), "runs": len(rows),
                      "errors": sum(r["status"] == "error" for r in rows),
                      "output": str(args.output)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
