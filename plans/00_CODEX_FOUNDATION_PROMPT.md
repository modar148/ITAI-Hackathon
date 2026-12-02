# Codex prompt — build the common foundation FIRST

Run this prompt once, on `main`, before anyone starts their individual branch. Supply `01_PROJECT_PLAN.md`, `benchmarks_v2.zip` (or its extracted directory) and this file. Keep the existing benchmark files unchanged.

## Copy/paste prompt

You are building the shared foundation for a five-person university AI hackathon: scooter rebalancing and routing. Read `01_PROJECT_PLAN.md` completely. Its interface contracts, directory ownership, output formats, and benchmark semantics are binding.

Implement ONLY the common infrastructure described in the Foundation section, not the five teammates' algorithms or the real visualizer. The five developers must start independently from the same commit, so make every module importable and create deterministic, genuinely usable test doubles and a small contract fixture.

Use Python 3.11+ (standard library for the core), pytest for tests, Streamlit and Plotly for the eventual local visualizer. No database, backend server, authentication, Docker, external map service, or solver libraries. Keep code short, typed where useful, with clear English comments.

1. Inspect the actual benchmark README, evaluator, tests and a few input/reference JSON files. Extract to `benchmarks_v2/` if needed. Do not edit the evaluator or benchmark inputs. Use exact field names, including `daytime`, and preserve directed edge IDs.
2. Create the directory tree, `core/contracts.py`, `core/io.py`, `core/testing.py`, package init files, `requirements.txt`, `.gitignore`, README, `main.py`, `run_benchmarks.py`, and `tests/core/` exactly as specified. Define the shared dataclasses/type aliases and public signatures. Use plain JSON dictionaries for cases and stop plans. Add fixtures and separate fake implementations for pathfinding, a feasible hand-written stop plan and a simulation trace. Make fake and real paths unmistakably distinct.
3. Create stubs in the five owned modules with the exact public signatures, docstrings, and explicit `NotImplementedError` (visualizer can be a placeholder). Do not implement the real algorithms on main. Do not silently substitute fakes in normal execution.
4. Implement the thin orchestration in `main.py` (argument parsing, dependencies passed explicitly, greedy -> optional optimizer -> simulation, explicit export, external evaluator verification). Implement `run_benchmarks.py` as the batch runner using the same orchestration, reading baseline.csv, deterministic case selection, time measurement and failure capture. Real execution can fail clearly until modules are merged; `--smoke` must demonstrate the wiring with test doubles without claiming a real result. The smoke case is the provided detour control fixture.
5. Provide shared evaluator adapter using the supplied benchmark.py (use a package-safe import or subprocess; no modifications to benchmark files). Tests must check contract signatures, real case loading, benchmark export schema and the fake detour case against the official evaluator. Run `python -m pytest tests/core -q`, `python -m pytest -q`, `python main.py --smoke`, and the benchmark's own tests with the correct working directory. Report actual results and failures.
6. Ensure generated outputs are ignored by Git. Add a short README with setup commands, CLI examples, file ownership, branch names and integration order. Save any design deviations explicitly; do not make silent changes to interfaces. Do not create a commit or push to GitLab unless asked.

Stop when the foundation is complete. List created files, commands actually run, test results, and remaining stubs. Do not proceed into Task 1–5. The team lead will review and commit this foundation, then distribute the same commit and task files to each developer.
