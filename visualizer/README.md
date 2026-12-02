# Fleet replay

Explore the scooter rebalancing benchmark in a local React dashboard. The Python process serves the UI, loads validated benchmark cases and invokes the shared solver. Plotly renders the directed road network. The browser moves vans and updates stock directly from the returned trace.

## Launch

From the repository root, with Python 3.11+ and Node.js 22.12+ installed:

```sh
npm --prefix visualizer ci
npm --prefix visualizer run build
python -m visualizer.app
```

Open [the local dashboard](http://127.0.0.1:8515). Use `--port` to choose another port. The production build includes React, Plotly and the font. Playback needs no internet connection. Rebuild after changing frontend files.

The top navigation has **Dashboard**, **Simulation guide**, and **Methods & metrics** pages. The guide explains the detour, closure replay, algorithm stages, and result fields. Page links use URL hashes, so browser back and forward work without restarting a run.

**Run settings** selects a case, difficulty and method. Optimized runs expose the seed, iteration limit and time budget. **Run simulation** calls `main.solve_case`. Fixture mode defaults off. **Run detour fixture** uses the hand-written control plan and the shared test simulator. An unavailable solver produces a visible error. After an injected closure, **Restore baseline** reruns the original method selected by the user; the replay itself uses greedy dispatch.

![Two vans at minute 2 of the detour fixture, with the X–D road closed.](demo/detour.png)

## 75-second control walkthrough

| Time | Show |
| --- | --- |
| 0–10 s | Click **Run detour fixture**. Identify the fixture label, the two vans and the schematic map. At minute 0 each van has collected six scooters. |
| 10–25 s | Step to minute 1. Both directions between X and D turn red. Van v0 is halfway along A_X. At minute 2 it reaches X and the event log shows the new X_C → C_D path. |
| 25–40 s | At minute 3 v1 has unloaded at D. Move the slider to minute 8. D holds 150/150, both loads are zero and the final metrics show 4.9 km and 8 minutes. Open **Route sheets** to inspect actual edges and visit times. |
| 40–65 s | In **Run settings**, keep fixture mode on and choose **edge_single_transfer**. Run it to see the 4-minute baseline. At minute 0 choose **Inject closure**, select X_D and D_X, and enter minute 1. **Replay from start** opens at minute 1. The copied case takes 8 minutes and the second van stays idle. |
| 65–75 s | Download **solution.json** and **trace.json**. **Restore baseline** returns to the original schedule. For a solver demonstration, turn fixture mode off after the routing, allocation and simulation implementations are integrated. |

In integrated mode, injected closures always use deterministic greedy dispatch. A closure affects entry into a directed edge. A van already traveling on it may finish. Dotted lines show the remaining *recorded* travel. Hover over road arrows to read the period-specific travel times and distances. Drag to pan and use the fit control to reset the map.

## Checks

```sh
python -m pytest tests/visualizer -q
npm --prefix visualizer test
```

Pytest also runs the JavaScript playback suite using Node. The browser receives a diagnostic trace for incomplete runs, including unserved stops and the failure reason when present. A solution download appears only when the simulator returns an explicit solution.
