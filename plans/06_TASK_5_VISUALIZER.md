# Task 5 — Interactive city visualizer and demo
**Branch:** `task/visualizer` | **Own:** `visualizer/`, `tests/visualizer/`

## Mission
Create a simple, attractive local dashboard that proves the core functionality during defense. Read `01_PROJECT_PLAN.md`. Build independently using `core.testing.detour_case`, `detour_plan`, and `fake_simulate` (or saved fixture traces). Clearly label mock data. When merged, connect the actual `main.solve_case` and never silently use mocks during a real run.

## Technology / launch
Python Streamlit + Plotly. No separate frontend/backend, database, external maps, JavaScript build tooling or API keys. Launch from repository root:
```bash
python -m streamlit run visualizer/app.py
```
Use exact trace format in common plan. Keep pure helper functions separate from Streamlit UI where practical. Import `main.solve_case` lazily for real execution, and catch explicit `NotImplementedError` on your individual branch with a clear message to use fixture mode.

## Implementation plan
1. Sidebar: benchmark case selector (all cases searchable, easy/medium/hard/control filters), method greedy/optimized, seed/iterations/time budget, Run button, fixture-mode toggle (default OFF in integrated app). Use `core.io.load_case`. Store result/case in session_state so slider changes never rerun optimization. Optional upload of valid case JSON.
2. Main map: use `x_km,y_km` where present. For missing coordinates use deterministic circular layout or small hard-coded control-case layout, explicitly labeled schematic; not fake geographic data. Draw graph edges (direction arrows or directional hover), station markers with current/target and balance, intersections, vans with distinct colors, and active/remaining route traces. Closed edges red/dashed, traffic weights visible via hover; differentiate directed reverse edges in hover or offsets. Keep figure readable on 64-node maps.
3. Playback: time slider from 0 to makespan (or event horizon for incomplete/no-op); add step controls and optional play/pause if time allows. At time t reconstruct stock from initial stock + visits with at_minute<=t, and truck load from last visit. Reconstruct van position by interpolating along its current traversed edge using depart/arrive times; at exact arrival show destination. Before first edge use start; after last edge hold at last node. Handle stationary visits, no trips, concurrent trucks, incomplete run. Reconstruct closed IDs from events with at_minute<=t. Do not modify real trace.
4. Display cards: total distance, makespan, unmet target, completion, number of reroutes, optionally solver runtime. Clearly distinguish final metrics from current playback values. Add truck route table (ordered station visits, pickup/drop, times, actual edge IDs, load), and station table (current/target/difference). Show event log and route changes including old closed edge and new path. Display failure_reason/unserved stops when incomplete.
5. Dynamic demo: default recommended fixture `edge_closure_detour` has closure at minute 1, reroute at minute 2. Display pre-event route for this case by optional dashed planned preview from actual router on initial state only after merge; actual traveled path always from trace. Show red blocked edge, reroute message, new path, updated metrics. Add a closure control (core): select directed edge(s) and a minute greater than zero, before deadline and preferably after the current playback time; add event to deep-copied case and re-run with greedy method so dispatch policy does not anticipate closure. Allow selecting both directions of a road where applicable. When starting from a greedy replay, the deterministic initial stop plan is unchanged and the trace prefix before the new event should match; restore the slider to the injection time to show the subsequent detour. Clearly label this as deterministic replay from start, not a live mutation of an already-computed trace. Use the existing scheduled event demo as a fallback if the control encounters an error.
6. Allow download of `solution.json` if present and `trace.json` for verification. Show explicit path output and actual numbers; do not invent success metrics. Optional side-by-side greedy/optimized results after merge.

## Tests / independent acceptance
Use fixture trace or test double to exercise pure helpers without real teammate modules.
- `state_at` (or equivalent) stock/load at 0, 1, 2, 3, 8 in detour. v0 at X at 2, v1 done at 3, final D target=150, red X_D/D_X from minute 1.
- Interpolation midway A_X; no coordinates, idle vans, empty routes, no-op/partial trace, multiple truck positions, same-time visits.
- UI manual smoke: launch app, switch case, run mock fixture, move slider, inspect route table and closure log, inject a closure and inspect the new replay, download files. Record screenshots if helpful. After merge turn fixture OFF and run real engine on detour and a hard scenario.
- Run `python -m pytest tests/visualizer -q`. Keep runtime tests independent of launching Streamlit.

## Done
MR with launch command, screenshot(s), actual tests and a 60–90 sec live demo script. Prioritize a correct slider, clearly visible closure and actual route trace over cosmetic animation. Do not edit main.py, core or other modules; coordinate integration through lead.

Course linkage: Week 3 PEAS (performance measures, environment, actuators, sensors); Week 14 slides 23–24 require route sheet, metrics, road blocking and simulation demonstration. Visualizer itself is an engineering component, not a new AI algorithm.
