# Scooter rebalancing hackathon

Python 3.11+ scooter rebalancing application. The frozen interfaces and benchmark semantics are in [plans/01_PROJECT_PLAN.md](plans/01_PROJECT_PLAN.md). `benchmarks_v2/` is the supplied, unchanged benchmark archive. The supplied baseline is reference data, not a result from this code.

## Setup and checks

```bash
python -m pip install -r requirements.txt
python -m pytest tests/core -q
python -m pytest -q
python -m unittest discover -s benchmarks_v2 -p "test_*.py" -v
python main.py --smoke
```

`--smoke` uses the hand-written detour stop plan and test doubles in `core/testing.py`. It verifies an explicit path export through the official evaluator; use the normal case commands for real solver results.

```bash
python main.py --case benchmarks_v2/cases/edge_closure_detour.json --method greedy --output outputs/demo_greedy
python main.py --case benchmarks_v2/cases/edge_closure_detour.json --method optimized --output outputs/demo
python run_benchmarks.py --limit-per-group 3 --seed 42 --output outputs/benchmarks.csv
python run_benchmarks.py --all --seed 42 --iterations 500 --time-budget-s 2 --output outputs/full.csv
```

`main.py` writes `solution.json` for fully served explicit plans, plus `trace.json` and `summary.json`. The benchmark runner records failures in CSV and writes group summaries beside it. Extract `benchmarks_v2/results/baseline.csv` from the supplied archive before running it. For reproducible optimization comparisons, use `--time-budget-s 0` with fixed iterations and seed.

## Replay a simulation

For the interactive local dashboard, install and build the frontend, then run its Python launcher:

```bash
npm --prefix visualizer ci
npm --prefix visualizer run build
python -m visualizer.app
```

Open `http://127.0.0.1:8515` for the dashboard, simulation guide, and methods and metrics pages. The dashboard can run real benchmark cases, replay closures, and download trace and solution JSON. See [visualizer/README.md](visualizer/README.md) for its controls. This merged dashboard uses React, Plotly, and a local Python HTTP server, which is an explicit deviation from the original Streamlit-only plan.

The shared hackathon visualizer in [visualizer/vizualizator.html](visualizer/vizualizator.html) loads a benchmark case and the matching `trace.json`. It shows actual traversals, visits, loads and reroutes, including runs with unserved stops. Load the case first. The timeline lets you jump to the closure at minute 1 and the reroute at minute 2 in `edge_closure_detour`.

To open a self-contained replay, generate `outputs/replay.html` and open it in your browser.

```bash
python -m visualizer.replay --demo
python -m visualizer.replay --case benchmarks_v2/cases/edge_closure_detour.json --trace outputs/demo/trace.json
```

The demo runs `simulation.engine.simulate` with a fixed control plan and the test pathfinder. The official evaluator checks the resulting explicit route. For a different closure, simulate the updated case and reopen its replay.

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
