import React, { useState } from "react";
import { ArrowDownToLine, ListTree, MapPin, Activity } from "lucide-react";
import { number, routeSheet } from "./playback";

function Table({ head, rows }) {
  return (
    <div className="table-scroll">
      <table>
        <thead>
          <tr>
            {head.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((v, j) => (
                <td key={j}>{v}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function save(name, data) {
  const url = URL.createObjectURL(
    new Blob([JSON.stringify(data, null, 2) + "\n"], {
      type: "application/json",
    }),
  );
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export default function Details({ data, run, frame, events, minute }) {
  const [tab, setTab] = useState("Station balance"),
    [truck, setTruck] = useState(data.trucks[0].id);
  const routes = run?.trace.routes ?? [],
    route = routes.find((r) => r.truck_id === truck) ?? routes[0];
  return (
    <section className="card detail-card">
      <div className="detail-top">
        <nav aria-label="Trace details">
          {[
            [MapPin, "Station balance"],
            [ListTree, "Route sheets"],
            [Activity, "Event log"],
          ].map(([Icon, name]) => (
            <button
              key={name}
              className={tab === name ? "selected" : ""}
              aria-pressed={tab === name}
              onClick={() => setTab(name)}
            >
              <Icon size={16} />
              {name}
            </button>
          ))}
        </nav>
        {run && (
          <div className="downloads">
            <button onClick={() => save("trace.json", run.trace)}>
              <ArrowDownToLine size={14} />
              trace.json
            </button>
            {run.solution != null && (
              <button onClick={() => save("solution.json", run.solution)}>
                <ArrowDownToLine size={14} />
                solution.json
              </button>
            )}
          </div>
        )}
      </div>
      {tab === "Station balance" && (
        <Table
          head={[
            "Station",
            "Node",
            "Current stock",
            "Target stock",
            "Difference",
          ]}
          rows={data.stations.map((s) => {
            const delta = frame.stock[s.id] - s.target;
            return [
              s.id,
              s.node_id,
              frame.stock[s.id],
              s.target,
              <span className={delta ? "delta off" : "delta"}>
                {delta > 0 ? "+" : ""}
                {delta}
              </span>,
            ];
          })}
        />
      )}
      {tab === "Route sheets" &&
        (route ? (
          <>
            <div className="route-select">
              <label>
                Truck{" "}
                <select
                  value={route.truck_id}
                  onChange={(e) => setTruck(e.target.value)}
                >
                  {routes.map((r) => (
                    <option key={r.truck_id}>{r.truck_id}</option>
                  ))}
                </select>
              </label>
              <span>
                {number(route.distance_km)} km · {number(route.minutes)} min
              </span>
            </div>
            {route.unserved_stops.length > 0 && (
              <p className="inline-warning">
                Unserved stops · {route.unserved_stops.join(" → ")}
              </p>
            )}
            {route.visits.length ? (
              <Table
                head={[
                  "Stop",
                  "Station",
                  "Minute",
                  "Pickup",
                  "Drop",
                  "Load",
                  "Actual roads",
                ]}
                rows={routeSheet(route).map((v, i) => [
                  i + 1,
                  v.station_id,
                  number(v.at_minute),
                  v.pickup,
                  v.drop,
                  v.load_after,
                  v.edges.join(" → ") || "At station",
                ])}
              />
            ) : (
              <p className="empty-row">
                No recorded station visits for this van.
              </p>
            )}
            {route.traversals.length > 0 && (
              <details className="legs">
                <summary>
                  Edge traversal times ({route.traversals.length})
                </summary>
                <Table
                  head={["Road", "Depart (min)", "Arrive (min)"]}
                  rows={route.traversals.map((l) => [
                    l.edge_id,
                    number(l.depart_minute),
                    number(l.arrive_minute),
                  ])}
                />
              </details>
            )}
          </>
        ) : (
          <p className="empty-row">
            Run the simulation to see recorded visits and road paths.
          </p>
        ))}
      {tab === "Event log" &&
        (events.length ? (
          <Table
            head={[
              "Minute",
              "Event",
              "Roads / replacement path",
              "Routing decision",
              "Playback",
            ]}
            rows={events.map((e) => [
              number(e.minute),
              e.type,
              e.detail,
              e.context ?? "—",
              e.minute <= minute ? "Occurred" : "Upcoming",
            ])}
          />
        ) : (
          <p className="empty-row">No closures or reroutes in this scenario.</p>
        ))}
    </section>
  );
}
