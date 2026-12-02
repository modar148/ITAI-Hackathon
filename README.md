# Scooter rebalancing hackathon

Python 3.11+ foundation for five parallel tasks. The frozen interfaces and benchmark semantics are in [plans/01_PROJECT_PLAN.md](plans/01_PROJECT_PLAN.md). `benchmarks_v2/` is the supplied, unchanged benchmark archive. The supplied baseline is reference data, not a result from this code.

## Setup and checks

```bash
python -m pip install -r requirements.txt
python -m pytest tests/core -q
python -m pytest -q
python -m unittest discover -s benchmarks_v2 -p "test_*.py" -v
python main.py --smoke
```

`--smoke` uses the hand-written detour stop plan and test doubles in `core/testing.py`. It verifies an explicit path export through the official evaluator. It does **not** run the real allocator, router, optimizer, or simulator, or establish their performance. Normal commands fail with `NotImplementedError` until the task branches are merged.

```bash
python main.py --case benchmarks_v2/cases/edge_closure_detour.json --method greedy --output outputs/demo_greedy
python main.py --case benchmarks_v2/cases/edge_closure_detour.json --method optimized --output outputs/demo
python run_benchmarks.py --limit-per-group 3 --seed 42 --output outputs/benchmarks.csv
python run_benchmarks.py --all --seed 42 --iterations 500 --time-budget-s 2 --output outputs/full.csv
python -m streamlit run visualizer/app.py
```

`main.py` writes `solution.json` only for fully served explicit plans, plus `trace.json` and `summary.json`. The benchmark runner records failures in CSV and writes group summaries beside it. Outputs are ignored by Git. For reproducible optimization comparisons, use `--time-budget-s 0` with fixed iterations and seed.

## Ownership and integration

| Branch | Owned code and tests |
|---|---|
| `task/astar` | `routing/`, `tests/routing/` |
| `task/greedy` | `allocation/`, `tests/allocation/` |
| `task/annealing` | `optimization/`, `tests/optimization/` |
| `task/simulation` | `simulation/`, `tests/simulation/` |
| `task/visualizer` | `visualizer/`, `tests/visualizer/` |

The lead owns `core/`, `main.py`, `run_benchmarks.py`, and `tests/core/`. All developers branch from the same reviewed foundation commit. Merge order: A*, greedy, annealing, simulation, visualizer. Each branch can use the deterministic test doubles while other modules are stubs.

## Explicit design notes

- The plan's generic `fake_simulate` is implemented as a small closure-aware path attacher followed by the unchanged official evaluator. Its reroute log is kept separately because official explicit-path replay cannot infer rerouting decisions.
- The official evaluator is loaded from its file path by `core/io.py`, so no benchmark package files need editing.
- The benchmark report adds three `baseline_*` CSV columns and a `.summary.json` sidecar to preserve source metrics without modifying `baseline.csv`.
