import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity,
  Box,
  CircleCheck,
  CircleDashed,
  Construction,
  FlaskConical,
  GitBranch,
  MapPin,
  Network,
  Package,
  Pause,
  Play,
  Route,
  Settings2,
  SkipBack,
  SkipForward,
  Sun,
  Timer,
  Truck,
  X,
} from "lucide-react";
import "@fontsource-variable/dm-sans";
import CityMap from "./Map";
import { ClosureForm, defaults, RunSettings } from "./Controls";
import Details from "./Details";
import Guide from "./Guide";
import {
  COLORS,
  DETOUR,
  eventsFor,
  preparePlayback,
  number,
  timelineEnd,
} from "./playback";
import "./style.css";

async function api(url, body) {
  const res = await fetch(
    url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const payload = await res.json();
  if (!res.ok)
    throw Object.assign(
      new Error(payload.error ?? "Local server request failed."),
      { code: payload.code },
    );
  return payload;
}

function Brand() {
  return (
    <div className="brand">
      <svg viewBox="0 0 34 32" width="32" height="32" aria-hidden="true">
        <path d="M1 26 12 5h8L9 26zm14 0L26 5h7L22 26z" fill="currentColor" />
      </svg>
      <span>Relay</span>
    </div>
  );
}

const pages = [
  ["dashboard", "Dashboard"],
  ["guide", "Simulation guide"],
  ["methods", "Methods & metrics"],
];

function pageFromHash() {
  const requested = window.location.hash.slice(1);
  return pages.some(([id]) => id === requested) ? requested : "dashboard";
}

function Metrics({ data, run }) {
  const t = run?.trace;
  const items = t
    ? [
        [Route, "Total distance", number(t.distance_km), "km", "mint"],
        [Timer, "Makespan", number(t.makespan_minutes), "min", "blue"],
        [Box, "Unmet target", t.unmet_target, "scooters", "sand"],
        [GitBranch, "Reroutes", t.reroute_count, "", "lilac"],
        [
          t.complete ? CircleCheck : CircleDashed,
          "Result",
          t.complete ? "Complete" : "Incomplete",
          "",
          "mint",
        ],
      ]
    : [
        [Truck, "Fleet size", data.trucks.length, "vans", "mint"],
        [MapPin, "Stations", data.stations.length, "", "blue"],
        [
          Package,
          "Initial stock",
          data.stations.reduce((s, v) => s + v.available, 0),
          "scooters",
          "sand",
        ],
        [Construction, "Scheduled closures", data.events.length, "", "lilac"],
        [Timer, "Deadline", number(data.deadline_minutes), "min", "mint"],
      ];
  return (
    <section
      aria-label={t ? "Final run metrics" : "Case overview"}
      className="metrics"
    >
      {items.map(([Icon, label, value, unit, tone]) => (
        <div className="metric" key={label}>
          <div>
            <span className={"metric-icon " + tone}>
              <Icon size={16} />
            </span>
            <span>{label}</span>
          </div>
          <strong>{value}</strong>
          {unit && <small>{unit}</small>}
        </div>
      ))}
    </section>
  );
}

function Fleet({ frame }) {
  return (
    <section className="card fleet">
      <div className="panel-title">
        <span className="section-icon">
          <Truck />
        </span>
        <h2>Fleet status</h2>
        <span className="count">{frame.vans.length}</span>
      </div>
      {frame.vans.map((v, i) => (
        <div
          className="van-row"
          key={v.id}
          style={{ "--van": COLORS[i % COLORS.length] }}
        >
          <div className="van-heading">
            <span className="van-icon">
              <Truck size={18} />
            </span>
            <b>{v.id}</b>
            <span className="loc">
              {v.node
                ? "At " + v.node
                : v.edge + " · " + Math.round(v.progress * 100) + "%"}
            </span>
          </div>
          <div className="capacity">
            <div className="pips" aria-hidden="true">
              {Array.from({ length: v.capacity }, (_, i) => (
                <i key={i} className={i < v.load ? "filled" : ""} />
              ))}
            </div>
            <span aria-label={v.load + " of " + v.capacity + " scooters"}>
              {v.load}
              <i> / {v.capacity}</i>
            </span>
          </div>
        </div>
      ))}
    </section>
  );
}

function RoadEvents({ events, minute, onCloseRoad, disabled }) {
  const past = events.filter((e) => e.minute <= minute);
  const next = events.find((e) => e.minute > minute && e.type === "Closure");
  const visible = [...past.slice(-2), ...(next ? [next] : [])];
  return (
    <section className="card road-events">
      <div className="panel-title">
        <span className="section-icon">
          <Activity />
        </span>
        <h2>Road events</h2>
      </div>
      <div className="event-feed">
        {visible.map((e, i) => (
          <div
            className={
              "event-row " + (e.type === "Reroute" ? "reroute" : "closure")
            }
            key={i}
          >
            <i className="event-pin" />
            <div>
              <div className="event-heading">
                <strong>
                  {e.type === "Closure" ? "Road closure" : "Route changed"}
                </strong>
                <time>{number(e.minute)} min</time>
              </div>
              <p>{e.detail}</p>
              {e.context && <small>{e.context}</small>}
              {e.minute > minute && <small>Scheduled</small>}
            </div>
          </div>
        ))}
        {!visible.length && (
          <p className="muted">No road events at this minute.</p>
        )}
      </div>
      <button
        className="closure-button"
        disabled={disabled}
        onClick={onCloseRoad}
      >
        <Construction size={16} />
        Inject closure
      </button>
    </section>
  );
}

function Transport({
  minute,
  end,
  seek,
  playing,
  toggle,
  speed,
  setSpeed,
  disabled,
}) {
  return (
    <div className="transport">
      <div className="play-toolbar">
        <div className="play-controls">
          <button
            aria-label="Back one minute"
            disabled={disabled || minute <= 0}
            onClick={() => seek(Math.max(0, Math.floor(minute - 0.000001)))}
          >
            <SkipBack />
          </button>
          <button
            className="play"
            aria-label={playing ? "Pause playback" : "Play timeline"}
            disabled={disabled || end === 0}
            onClick={toggle}
          >
            {playing ? <Pause /> : <Play />}
          </button>
          <button
            aria-label="Forward one minute"
            disabled={disabled || minute >= end}
            onClick={() => seek(Math.min(end, Math.floor(minute) + 1))}
          >
            <SkipForward />
          </button>
        </div>
        <label htmlFor="playhead">Timeline</label>
        <span className="timecode">
          <b>{number(minute)}</b> / {number(end)} min
        </span>
        <button
          className="speed"
          disabled={disabled}
          onClick={() => setSpeed(speed === 4 ? 1 : speed * 2)}
          title="Playback speed"
        >
          {speed}×
        </button>
      </div>
      <input
        id="playhead"
        type="range"
        min="0"
        max={end || 0.01}
        step="any"
        disabled={disabled || end === 0}
        value={minute}
        aria-valuetext={number(minute) + " minutes"}
        style={{ "--progress": (end ? (minute / end) * 100 : 0) + "%" }}
        onChange={(e) => seek(Number(e.target.value))}
        onKeyDown={(e) => {
          if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
            e.preventDefault();
            seek(
              Math.max(
                0,
                Math.min(end, minute + (e.key === "ArrowRight" ? 1 : -1)),
              ),
            );
          }
        }}
      />
    </div>
  );
}

function App() {
  const [page, setPage] = useState(pageFromHash);
  const [catalog, setCatalog] = useState(null),
    [data, setData] = useState(null),
    [run, setRun] = useState(null);
  const [settings, setSettings] = useState(defaults),
    [modal, setModal] = useState(null),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(null);
  const [minute, setMinute] = useState(0),
    [playing, setPlaying] = useState(false),
    [speed, setSpeed] = useState(1);
  const position = useRef(0),
    inFlight = useRef(false);
  useEffect(() => {
    const updatePage = () => setPage(pageFromHash());
    window.addEventListener("hashchange", updatePage);
    return () => window.removeEventListener("hashchange", updatePage);
  }, []);
  function navigate(next) {
    window.location.hash = next;
    setPage(next);
    setPlaying(false);
    setModal(null);
  }
  useEffect(() => {
    let active = true;
    Promise.all([api("/api/catalog"), api("/api/cases/" + DETOUR)])
      .then(([c, d]) => {
        if (active) {
          setCatalog(c);
          setData(d);
        }
      })
      .catch((e) => {
        if (active) setError(e);
      });
    return () => {
      active = false;
    };
  }, []);
  const trace = run?.trace;
  const end = useMemo(
    () => (data ? timelineEnd(data, trace, run?.closures) : 0),
    [data, trace, run],
  );
  const stateAt = useMemo(
    () => (data ? preparePlayback(data, trace) : null),
    [data, trace],
  );
  const frame = useMemo(() => stateAt?.(minute), [stateAt, minute]);
  const events = useMemo(
    () => (data ? eventsFor(data, trace) : []),
    [data, trace],
  );
  function seek(t) {
    position.current = t;
    setMinute(t);
    setPlaying(false);
  }
  function open(name) {
    setPlaying(false);
    setModal(name);
  }
  useEffect(() => {
    if (!playing) return;
    const start = performance.now(),
      initial = position.current;
    let id,
      last = 0;
    function tick(now) {
      if (now - last >= 40) {
        const value = Math.min(end, initial + ((now - start) * speed) / 1000);
        position.current = value;
        setMinute(value);
        last = now;
        if (value >= end) {
          setPlaying(false);
          return;
        }
      }
      id = requestAnimationFrame(tick);
    }
    id = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(id);
  }, [playing, speed, end]);
  async function load(values, { preview = false, closures = [] } = {}) {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError(null);
    setModal(null);
    setPlaying(false);
    try {
      if (preview) {
        const next = await api(
          "/api/cases/" + encodeURIComponent(values.case_id),
        );
        setData(next);
        setRun(null);
        seek(0);
      } else {
        const res = await api("/api/run", { ...values, closures });
        setData(res.case);
        setRun(res);
        seek(closures.at(-1)?.minute ?? 0);
      }
      // Replays force greedy; restoring the baseline keeps the user's method.
      if (!closures.length) setSettings(values);
    } catch (e) {
      setError(e);
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }
  const fixture = () => load({ ...defaults, fixture: true });
  return (
    <>
      <header className="topbar">
        <div className="top-inner">
          <Brand />
          <i className="brand-divider" />
          <span className="workspace">Fleet operations</span>
          <nav className="primary-nav" aria-label="Main navigation">
            {pages.map(([id, label]) => (
              <button key={id} type="button" className={page === id ? "active" : ""}
                aria-current={page === id ? "page" : undefined}
                onClick={() => navigate(id)}>{label}</button>
            ))}
          </nav>
          <span className="connection">
            <i className={catalog ? "online" : ""} />
            {catalog ? "Local workspace" : "Connecting"}
          </span>
        </div>
      </header>
      <main>
        {page === "dashboard" ? <>
        <section className="heading">
          <div>
            <h1>Fleet replay</h1>
            <p>
              Scooter rebalancing <span>/</span>{" "}
              <b>{data?.id ?? "Loading benchmark"}</b>
            </p>
          </div>
          {data && (
            <div className="actions">
              <button
                className="button"
                disabled={busy}
                onClick={() => open("settings")}
              >
                <Settings2 size={16} />
                Run settings
              </button>
              <button
                className="button primary"
                disabled={busy}
                onClick={() => load(settings)}
              >
                <Play size={15} />
                {busy
                  ? "Running…"
                  : run?.closures.length
                    ? "Restore baseline"
                    : run
                      ? "Rerun simulation"
                      : "Run simulation"}
              </button>
            </div>
          )}
        </section>
        {error && (
          <div className="alert" role="alert">
            <div>
              <strong>{error.message}</strong>
              {error.code === "solver_unavailable" && (
                <p>Enable the fixture to explore a recorded control run.</p>
              )}
            </div>
            {error.code === "solver_unavailable" && (
              <button className="button" onClick={fixture}>
                Run detour fixture
              </button>
            )}
            <button
              className="dismiss"
              aria-label="Dismiss error"
              onClick={() => setError(null)}
            >
              <X size={17} />
            </button>
          </div>
        )}
        {data && (
          <>
            <div className="summary-title">
              <h2>{run ? "Final run metrics" : "Case overview"}</h2>
              <span className="mode">
                <i />
                {run
                  ? run.fixture
                    ? "Fixture · fixed plan"
                    : run.method + " dispatch"
                  : "Case preview"}
              </span>
              {run?.closures.length > 0 && (
                <span className="replay-label">Replayed from start</span>
              )}
              {!run && (
                <button className="demo-link" disabled={busy} onClick={fixture}>
                  <FlaskConical size={14} />
                  Run detour fixture
                </button>
              )}
            </div>
            <Metrics data={data} run={run} />
            {!run && <div className="workflow-hint">
              <div><strong>Ready to explore this case</strong><p>Preview the network, then run a dispatch to unlock timeline playback, route sheets, and closure replay.</p></div>
              <button className="button primary" type="button" disabled={busy} onClick={() => load(settings)}>
                <Play size={15} /> Run simulation
              </button>
            </div>}
            {trace?.failure_reason && (
              <p className="inline-warning" role="status">
                {trace.failure_reason}
              </p>
            )}
            <div className="dashboard-grid">
              <section className="card network">
                <header className="network-title">
                  <div>
                    <span className="section-icon">
                      <Network />
                    </span>
                    <h2>Road network</h2>
                  </div>
                  <span className="period">
                    <Sun size={15} />
                    {data.period}
                  </span>
                </header>
                <div className="map-meta">
                  <span>{data.nodes.length} nodes</span>
                  <i />
                  <span>{data.edges.length} directed roads</span>
                  <i />
                  <span>{number(data.deadline_minutes)} min deadline</span>
                </div>
                <CityMap
                  key={data.id}
                  data={data}
                  trace={trace}
                  frame={frame}
                  minute={minute}
                />
                <Transport
                  minute={minute}
                  end={end}
                  playing={playing}
                  speed={speed}
                  setSpeed={setSpeed}
                  seek={seek}
                  disabled={!run || busy}
                  toggle={() => {
                    if (minute >= end) {
                      position.current = 0;
                      setMinute(0);
                    }
                    setPlaying((v) => !v);
                  }}
                />
              </section>
              <aside>
                <Fleet frame={frame} />
                <RoadEvents
                  events={events}
                  minute={minute}
                  disabled={!run || busy || minute >= data.deadline_minutes}
                  onCloseRoad={() => open("closure")}
                />
              </aside>
            </div>
            <Details
              key={data.id}
              data={data}
              run={run}
              frame={frame}
              events={events}
              minute={minute}
            />
          </>
        )}
        </> : <Guide page={page} busy={busy} onTry={() => { navigate("dashboard"); load({ ...defaults }); }} />}
      </main>
      {modal === "settings" && (
        <RunSettings
          initial={settings}
          catalog={catalog}
          busy={busy}
          onClose={() => setModal(null)}
          onPreview={(v) => load(v, { preview: true })}
          onRun={(v) => load(v)}
        />
      )}
      {modal === "closure" && (
        <ClosureForm
          data={data}
          run={run}
          minute={minute}
          onClose={() => setModal(null)}
          onReplay={(change) =>
            load(
              { ...settings, method: "greedy" },
              { closures: [...run.closures, change] },
            )
          }
        />
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
