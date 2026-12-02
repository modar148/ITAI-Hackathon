export const DETOUR = "edge_closure_detour";
export const COLORS = ["#c1f17b", "#bb9bff", "#6cd4ed", "#ffba62", "#ff8ba6"];
const EPS = 1e-9;

export function preparePlayback(data, trace) {
  const initialStock = Object.fromEntries(
    data.stations.map((s) => [s.id, s.available]),
  );
  const roads = new Map(data.edges.map((e) => [e.id, e]));
  const routes = new Map(trace?.routes.map((r) => [r.truck_id, r]));
  return function stateAt(minute) {
    const stock = { ...initialStock };
    const vans = data.trucks.map((truck) => {
      const route = routes.get(truck.id);
      let load = truck.initial_load;
      let node = truck.start_node_id;
      for (const visit of route?.visits ?? []) {
        if (visit.at_minute > minute + EPS) break;
        stock[visit.station_id] += visit.drop - visit.pickup;
        load = visit.load_after;
      }
      for (const leg of route?.traversals ?? []) {
        if (leg.depart_minute > minute + EPS) break;
        const road = roads.get(leg.edge_id);
        if (minute < leg.arrive_minute - EPS) {
          const progress = Math.max(
            0,
            (minute - leg.depart_minute) /
              (leg.arrive_minute - leg.depart_minute),
          );
          return {
            ...truck,
            load,
            node: progress <= EPS ? road.from : null,
            edge: road.id,
            progress,
          };
        }
        node = road.to;
      }
      return { ...truck, load, node, edge: null, progress: 0 };
    });
    const closed = new Set(
      data.events
        .filter((e) => e.at_minute <= minute + EPS)
        .flatMap((e) => e.edge_ids),
    );
    return { stock, vans, closed };
  };
}

export function timelineEnd(data, trace, closures = []) {
  if (!trace) return 0;
  let end = trace.makespan_minutes;
  if (!trace.complete || end === 0) {
    for (const event of eventsFor(data, trace))
      end = Math.max(end, event.minute);
  }
  return Math.max(end, ...closures.map((c) => c.minute));
}

export function eventsFor(data, trace) {
  const rows = data.events.map((e) => ({
    minute: e.at_minute,
    type: "Closure",
    detail: e.edge_ids.join(" · "),
  }));
  for (const route of trace?.routes ?? []) {
    for (const r of route.reroutes) {
      rows.push({
        minute: r.at_minute,
        type: "Reroute",
        detail: r.new_edge_ids?.join(" → ") || "No path",
        context:
          route.truck_id +
          " at " +
          r.node_id +
          " to " +
          r.station_id +
          " · blocked " +
          r.closed_edge_ids.join(", "),
      });
    }
  }
  return rows.sort(
    (a, b) => a.minute - b.minute || a.type.localeCompare(b.type),
  );
}

export function routeSheet(route) {
  let prev = 0;
  return route.visits.map((v) => {
    const edges = route.edge_ids.slice(prev, v.edges_traversed);
    prev = v.edges_traversed;
    return { ...v, edges };
  });
}

export function layout(data) {
  if (
    data.nodes.every((n) => Number.isFinite(n.x_km) && Number.isFinite(n.y_km))
  ) {
    return {
      points: Object.fromEntries(
        data.nodes.map((n) => [n.id, [n.x_km, n.y_km]]),
      ),
      schematic: false,
    };
  }
  const ids = data.nodes.map((n) => n.id).sort();
  if (JSON.stringify(ids) === JSON.stringify(["A", "B", "C", "D", "X"])) {
    return {
      points: {
        A: [0, 0.12],
        X: [1.15, 0.42],
        C: [2.15, 1.35],
        D: [3.05, 0.46],
        B: [4.1, 1.03],
      },
      schematic: true,
    };
  }
  return {
    points: Object.fromEntries(
      ids.map((id, i) => {
        const angle = (2 * Math.PI * i) / ids.length;
        return [id, [Math.cos(angle), Math.sin(angle)]];
      }),
    ),
    schematic: true,
  };
}

export function roadPoint([x, y], [ex, ey], progress) {
  const dx = ex - x,
    dy = ey - y,
    bend = 0.11 * Math.min(progress, 1 - progress);
  return [x + progress * dx - dy * bend, y + progress * dy + dx * bend];
}

const formatter = new Intl.NumberFormat("en", { maximumFractionDigits: 2 });
export const number = (value) => formatter.format(value);
