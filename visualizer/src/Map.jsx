import React, {
  memo,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Focus, Minus, Plus, Layers } from "lucide-react";
import { COLORS, layout, number, roadPoint } from "./playback";

// Only the scatter bundle is needed; the console can render while it loads.
const plotlyModule = import("plotly.js-basic-dist-min").then(
  (module) => module.default,
);

function project(points, width, height, zoom) {
  const coords = Object.values(points);
  const xs = coords.map((p) => p[0]),
    ys = coords.map((p) => p[1]);
  const xmin = Math.min(...xs),
    xmax = Math.max(...xs),
    ymin = Math.min(...ys),
    ymax = Math.max(...ys);
  const scale =
    Math.min(
      (width - 74) / Math.max(xmax - xmin, 0.01),
      (height - 116) / Math.max(ymax - ymin, 0.01),
    ) * zoom;
  return Object.fromEntries(
    Object.entries(points).map(([id, [x, y]]) => [
      id,
      [
        width / 2 + (x - (xmin + xmax) / 2) * scale,
        height / 2 - 5 - (y - (ymin + ymax) / 2) * scale,
      ],
    ]),
  );
}

const StaticRoads = memo(function StaticRoads({
  roads,
  period,
  width,
  height,
  dense,
}) {
  const element = useRef(null);
  useEffect(() => {
    const el = element.current;
    let cancelled = false;
    function draw(Plotly) {
      if (cancelled) return;
      const x = [],
        y = [],
        ax = [],
        ay = [],
        angles = [],
        info = [];
      for (const { edge, a, b, mid } of roads.values()) {
        x.push(a[0], mid[0], b[0], null);
        y.push(a[1], mid[1], b[1], null);
        const point = roadPoint(a, b, 0.64);
        ax.push(point[0]);
        ay.push(point[1]);
        angles.push((Math.atan2(b[0] - mid[0], mid[1] - b[1]) * 180) / Math.PI);
        info.push([
          edge.id,
          edge.from,
          edge.to,
          edge.travel_minutes[period],
          edge.distance_km,
        ]);
      }
      Plotly.react(
        el,
        [
          {
            x,
            y,
            type: "scatter",
            mode: "lines",
            line: { color: "#718584", width: dense ? 1.1 : 2 },
            hoverinfo: "skip",
          },
          {
            x: ax,
            y: ay,
            type: "scatter",
            mode: "markers",
            marker: {
              symbol: "triangle-up",
              angle: angles,
              color: "#afbfba",
              size: dense ? 6 : 8,
            },
            customdata: info,
            hovertemplate:
              "<b>%{customdata[0]}</b><br>%{customdata[1]} → %{customdata[2]}<br>%{customdata[3]} min · %{customdata[4]} km<extra></extra>",
          },
        ],
        {
          width,
          height,
          margin: { l: 0, r: 0, b: 0, t: 0 },
          paper_bgcolor: "rgba(0,0,0,0)",
          plot_bgcolor: "rgba(0,0,0,0)",
          xaxis: { range: [0, width], visible: false, fixedrange: true },
          yaxis: { range: [height, 0], visible: false, fixedrange: true },
          hoverlabel: { bgcolor: "#f5f7ef", font: { color: "#172122", family: "DM Sans Variable, DM Sans, Arial, sans-serif", size: 14 } },
          hoverdistance: 14,
          showlegend: false,
          dragmode: false,
        },
        { displayModeBar: false, responsive: false },
      );
    }
    plotlyModule.then(draw);
    return () => {
      cancelled = true;
    };
  }, [roads, width, height, period, dense]);
  useEffect(() => {
    const el = element.current;
    return () => {
      plotlyModule.then((Plotly) => {
        if (el?.data) Plotly.purge(el);
      });
    };
  }, []);
  return (
    <div
      ref={element}
      className="plot-base"
      aria-label="Directed roads with travel times on hover"
    />
  );
});

export default function CityMap({ data, trace, frame, minute }) {
  const host = useRef(null);
  const [size, setSize] = useState([800, 340]),
    [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState([0, 0]),
    drag = useRef(null);
  const { points, schematic } = useMemo(() => layout(data), [data]);
  useLayoutEffect(() => {
    const obs = new ResizeObserver(([e]) =>
      setSize([
        Math.round(e.contentRect.width),
        Math.round(e.contentRect.height),
      ]),
    );
    obs.observe(host.current);
    return () => obs.disconnect();
  }, []);
  const [width, height] = size;
  const nodes = useMemo(() => {
    const projected = project(points, width, height, zoom);
    for (const p of Object.values(projected)) {
      p[0] += offset[0];
      p[1] += offset[1];
    }
    return projected;
  }, [points, width, height, zoom, offset]);
  const roads = useMemo(
    () =>
      new Map(
        data.edges.map((edge) => {
          const a = nodes[edge.from],
            b = nodes[edge.to],
            mid = roadPoint(a, b, 0.5);
          return [edge.id, { edge, a, b, mid, path: `M${a}L${mid}L${b}` }];
        }),
      ),
    [nodes, data],
  );
  const routePaths = useMemo(
    () =>
      (trace?.routes ?? []).map((route) => ({
        tid: route.truck_id,
        legs: route.traversals.map((l) => ({
          ...l,
          road: roads.get(l.edge_id),
        })),
        full: route.traversals.map((l) => roads.get(l.edge_id).path).join(""),
      })),
    [roads, trace],
  );
  const byNode = useMemo(() => {
    const stations = {};
    for (const s of data.stations) (stations[s.node_id] ??= []).push(s);
    return stations;
  }, [data]);
  const dense = data.nodes.length > 24;
  const seen = new Map();
  return (
    <div className={dense ? "map-surface dense-map" : "map-surface"} ref={host}>
      <div
        className="map-drag"
        onPointerDown={(e) => {
          if (e.button !== 0) return;
          drag.current = { x: e.clientX, y: e.clientY };
          e.currentTarget.setPointerCapture(e.pointerId);
        }}
        onPointerMove={(e) => {
          if (!drag.current) return;
          // Move the existing layers during a drag. Reproject only on release.
          e.currentTarget.style.transform = `translate(${e.clientX - drag.current.x}px,${e.clientY - drag.current.y}px)`;
        }}
        onPointerUp={(e) => {
          if (!drag.current) return;
          setOffset([
            offset[0] + e.clientX - drag.current.x,
            offset[1] + e.clientY - drag.current.y,
          ]);
          e.currentTarget.style.transform = "";
          drag.current = null;
        }}
        onPointerCancel={(e) => {
          e.currentTarget.style.transform = "";
          drag.current = null;
        }}
      >
        <StaticRoads
          roads={roads}
          period={data.period}
          width={width}
          height={height}
          dense={dense}
        />
        <svg
          className="map-overlay"
          viewBox={`0 0 ${width} ${height}`}
          role="img"
          aria-label={`Fleet and station positions at ${number(minute)} minutes`}
        >
          {routePaths.map(({ tid, legs, full }) => {
            const color =
              COLORS[
                data.trucks.findIndex((t) => t.id === tid) % COLORS.length
              ];
            let traveled = "";
            for (const leg of legs) {
              if (minute <= leg.depart_minute) break;
              if (minute >= leg.arrive_minute) {
                traveled += leg.road.path;
                continue;
              }
              const f =
                (minute - leg.depart_minute) /
                (leg.arrive_minute - leg.depart_minute);
              const { a, b, mid } = leg.road;
              traveled += `M${a}${f > 0.5 ? "L" + mid : ""}L${roadPoint(a, b, f)}`;
              break;
            }
            return (
              <g key={tid} fill="none" stroke={color} strokeLinejoin="round">
                <path
                  d={full}
                  strokeDasharray="3 7"
                  strokeWidth="2.5"
                  opacity=".8"
                />
                <path d={traveled} strokeWidth={dense ? 2.6 : 4} />
              </g>
            );
          })}
          {[...frame.closed].map((id) => (
            <path
              key={id}
              d={roads.get(id).path}
              stroke="#ff8573"
              strokeWidth={dense ? 2.5 : 3.5}
              fill="none"
              strokeDasharray="7 5"
            />
          ))}
          {data.nodes.map((n) => {
            const [x, y] = nodes[n.id],
              stations = byNode[n.id] ?? [],
              stock = stations.map((s) => frame.stock[s.id] + "/" + s.target);
            const color = stations.some((s) => s.target !== frame.stock[s.id])
              ? "#f7b578"
              : "#b9d1c9";
            return (
              <g
                key={n.id}
                transform={`translate(${x} ${y})`}
                className="map-node"
              >
                <title>
                  {[
                    n.id,
                    ...stations.map(
                      (s, i) =>
                        s.id + " · current/target " + stock[i] + " scooters",
                    ),
                  ].join(" / ")}
                </title>
                {stations.length ? (
                  <>
                    <circle
                      r={dense ? 5 : 10}
                      fill="#203132"
                      stroke={color}
                      strokeWidth="2"
                    />
                    <circle r={dense ? 1.5 : 3.5} fill={color} />
                  </>
                ) : (
                  <rect
                    x="-3.6"
                    y="-3.6"
                    width="7.2"
                    height="7.2"
                    rx="1"
                    transform="rotate(45)"
                    fill="#b0c5ba"
                  />
                )}
                {!dense && (
                  <text
                    y={stations.length ? 27 : 19}
                    textAnchor="middle"
                    className="node-label"
                  >
                    {n.id}
                    {stock.length > 0 && (
                      <tspan className="stock-label" dx="6">
                        {stock.join(", ")}
                      </tspan>
                    )}
                  </text>
                )}
              </g>
            );
          })}
          {frame.vans.map((v, i) => {
            const road = roads.get(v.edge),
              [x, y] = v.node
                ? nodes[v.node]
                : roadPoint(road.a, road.b, v.progress);
            const key = x + "," + y,
              stack = seen.get(key) ?? 0;
            seen.set(key, stack + 1);
            const color = COLORS[i % COLORS.length],
              dx = x > width - 75 ? -48 : 10,
              dy = -31 - 21 * stack;
            return (
              <g key={v.id} transform={`translate(${x} ${y})`}>
                <title>
                  {v.id} · {v.node ?? v.edge} · {v.load}/{v.capacity}
                </title>
                <circle
                  r={dense ? 7 : 13}
                  fill="none"
                  stroke={color}
                  strokeWidth="2"
                  opacity=".9"
                />
                <path
                  d={`M0,-6 L${dx + 10},${dy + 11}`}
                  stroke={color}
                  fill="none"
                />
                <rect
                  x={dx}
                  y={dy}
                  width="39"
                  height="19"
                  rx="5"
                  fill={color}
                />
                <text
                  x={dx + 19}
                  y={dy + 13.5}
                  textAnchor="middle"
                  className="van-tag"
                >
                  {v.id}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
      <div
        className="map-hud"
        title={
          schematic
            ? "Benchmark coordinates are missing"
            : "Positions use benchmark coordinates in kilometres"
        }
      >
        <Layers size={13} />
        {schematic ? "Schematic layout" : "Benchmark coordinates · km"}
      </div>
      <div className="map-scale">
        {[
          [Plus, "Zoom in", () => setZoom((z) => Math.min(4, z * 1.25))],
          [Minus, "Zoom out", () => setZoom((z) => Math.max(0.5, z / 1.25))],
          [
            Focus,
            "Fit network",
            () => {
              setZoom(1);
              setOffset([0, 0]);
            },
          ],
        ].map(([Icon, name, act]) => (
          <button key={name} onClick={act} title={name} aria-label={name}>
            <Icon size={16} />
          </button>
        ))}
      </div>
      <div className="map-key">
        <span>
          <i className="key-route" />
          Traveled
        </span>
        <span>
          <i className="key-future" />
          Remaining
        </span>
        <span>
          <i className="key-closed" />
          Closed
        </span>
      </div>
    </div>
  );
}
