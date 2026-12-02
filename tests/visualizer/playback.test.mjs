import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import {
  preparePlayback,
  timelineEnd,
  routeSheet,
  roadPoint,
  eventsFor,
  layout,
} from "../../visualizer/src/playback.js";

const root = fileURLToPath(new URL("../../", import.meta.url));
const { data, trace } = JSON.parse(
  execFileSync(
    process.env.PYTHON ?? "python3",
    [
      "-c",
      `
import json
from core.testing import detour_case, detour_plan, fake_path_for, fake_simulate
case=detour_case()
print(json.dumps(dict(data=case,trace=fake_simulate(case,detour_plan(),fake_path_for(case)).metrics)))
`,
    ],
    { cwd: root, encoding: "utf8" },
  ),
);

for (const [t, node, edge, fraction, other, loads, stock] of [
  [0, "A", "A_X", 0, "B", [6, 6], 138],
  [1, null, "A_X", 0.5, null, [6, 6], 138],
  [2, "X", "X_C", 0, null, [6, 6], 138],
  [3, null, "X_C", 1 / 3, "D", [6, 0], 144],
  [8, "D", null, 0, "D", [0, 0], 150],
]) {
  test("detour at minute " + t, () => {
    const source = structuredClone(trace);
    const frame = preparePlayback(data, trace)(t);
    assert.deepEqual(frame.stock, { a: 0, b: 0, d: stock });
    assert.deepEqual(
      frame.vans.map((v) => v.load),
      loads,
    );
    assert.equal(frame.vans[0].node, node);
    assert.equal(frame.vans[0].edge, edge);
    assert.equal(frame.vans[0].progress, fraction);
    assert.equal(frame.vans[1].node, other);
    assert.deepEqual([...frame.closed].sort(), t === 0 ? [] : ["D_X", "X_D"]);
    assert.deepEqual(trace, source);
  });
}
test("geometry reaches exact endpoints and distinguishes opposite directions", () => {
  const { points, schematic } = layout(data),
    a = points.A,
    x = points.X;
  assert.ok(schematic);
  assert.deepEqual(roadPoint(a, x, 0), a);
  assert.deepEqual(roadPoint(a, x, 1), x);
  assert.notDeepEqual(roadPoint(a, x, 0.5), roadPoint(x, a, 0.5));
  const other = {
    nodes: [
      { id: "s", x_km: 2, y_km: 4 },
      { id: "q", x_km: 4, y_km: 3 },
    ],
  };
  assert.deepEqual(layout(other), {
    points: { s: [2, 4], q: [4, 3] },
    schematic: false,
  });
  delete other.nodes[1].y_km;
  assert.ok(layout(other).schematic);
  assert.deepEqual(layout(other), layout({ nodes: other.nodes.toReversed() }));
});
test("same-time and stationary visits are processed in order and idle vans hold", () => {
  const result = structuredClone(trace);
  const r = result.routes[0];
  Object.assign(r, {
    traversals: [],
    edge_ids: [],
    visits: [
      {
        station_id: "a",
        at_minute: 0,
        pickup: 4,
        drop: 0,
        load_after: 4,
        edges_traversed: 0,
      },
      {
        station_id: "a",
        at_minute: 0,
        pickup: 0,
        drop: 1,
        load_after: 3,
        edges_traversed: 0,
      },
    ],
  });
  result.routes = [r];
  const frame = preparePlayback(data, result)(5);
  assert.equal(frame.stock.a, 3);
  assert.equal(frame.vans[0].load, 3);
  assert.equal(frame.vans[1].node, "B");
  assert.equal(frame.vans[1].load, 0);
  assert.deepEqual(
    routeSheet(r).map((v) => v.edges),
    [[], []],
  );
});
test("incomplete playback holds at the last actual node and extends to event horizon", () => {
  const result = structuredClone(trace),
    c = structuredClone(data);
  const r = result.routes[0];
  r.traversals = r.traversals.slice(0, 1);
  r.visits = r.visits.slice(0, 1);
  r.unserved_stops = ["d"];
  result.complete = false;
  result.makespan_minutes = 3;
  c.events.push({ at_minute: 9.5, edge_ids: ["A_X"] });
  const state = preparePlayback(c, result);
  assert.equal(state(7).vans[0].node, "X");
  assert.equal(state(7).stock.d, 144);
  assert.equal(timelineEnd(c, result), 9.5);
  // Scrubbing backwards always starts from the original case stock.
  assert.equal(state(1).stock.d, 138);
  assert.equal(
    timelineEnd(
      { ...c, events: [] },
      { complete: true, makespan_minutes: 0, routes: [] },
    ),
    0,
  );
});
test("route sheet and event log reflect actual paths and decisions", () => {
  assert.deepEqual(routeSheet(trace.routes[0])[1].edges, ["A_X", "X_C", "C_D"]);
  const events = eventsFor(data, trace);
  assert.deepEqual(
    events.map((e) => [e.minute, e.type]),
    [
      [1, "Closure"],
      [2, "Reroute"],
    ],
  );
  assert.match(events[1].context, /blocked X_D/);
  assert.equal(timelineEnd(data, trace, [{ minute: 10 }]), 10);
});
