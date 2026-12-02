import React from "react";
import { ArrowDownToLine, GitBranch, MapPin, Play, Route, Timer, Truck } from "lucide-react";

const steps = [
  ["Choose", "Choose a benchmark", "Preview a case to inspect its stations, directed roads, traffic period, deadline, and scheduled closures."],
  ["Run", "Run a dispatch", "Choose greedy or optimized dispatch. The planner selects station stops before the simulator processes road events."],
  ["Inspect", "Inspect the replay", "Move the timeline to see van positions, stock changes, closures, reroutes, and the actual roads driven."],
];

function Introduction({ onTry, busy }) {
  return (
    <>
      <section className="guide-hero">
        <span className="eyebrow">Simulation guide</span>
        <h1>From station targets to verified routes.</h1>
        <p>Relay turns a weighted, directed road graph into a fleet dispatch and a minute-by-minute execution trace. Use this guide to understand what the dashboard shows and how to run a scenario.</p>
        <button className="button primary" type="button" disabled={busy} onClick={onTry}><Play size={16} /> {busy ? "Running…" : "Run the real detour"}</button>
      </section>
      <div className="guide-steps">
        {steps.map(([label, title, copy]) => (
          <article className="guide-card" key={title}>
            <span className="step-label">{label}</span>
            <h2>{title}</h2>
            <p>{copy}</p>
          </article>
        ))}
      </div>
      <section className="guide-section">
        <div><span className="eyebrow">The control scenario</span><h2>Watch a road close at minute 1.</h2></div>
        <p>In <strong>edge_closure_detour</strong>, van v0 enters A_X at minute 0. X_D closes at minute 1, while the van is already moving. At X at minute 2 it takes X_C and C_D instead. The run finishes in 8 minutes after 4.9 km of total fleet travel.</p>
      </section>
      <section className="guide-section">
        <div><span className="eyebrow">Try an intervention</span><h2>Replay from the start.</h2></div>
        <p>Use <strong>Inject closure</strong> after a run, select directed edge IDs, and choose a future minute. Relay copies the case and reruns it with greedy dispatch. The new trace is a fresh simulation, not a live change to an already completed run.</p>
      </section>
    </>
  );
}

const methods = [
  [MapPin, "A* road routing", "Finds the fastest open path under the case’s fixed traffic period. Equal-time routes favor shorter distance. Closed roads are excluded when a new path is requested."],
  [Truck, "Greedy allocation", "Pairs surplus stations with deficits, assigns scooter quantities within van capacity, and builds an ordered stop plan without knowing future closures."],
  [GitBranch, "Simulated annealing", "Explores changes to station job assignments and visit order. It retains the best statically feasible candidate; dynamic closures can still change its outcome."],
  [Route, "Concurrent simulation", "Advances vans by event time, applies closures before new edge entries, and records actual traversals, visits, loads, and rerouting decisions."],
];

const metrics = [
  [Route, "Distance", "Total kilometers driven by all vans. Compare this only between complete, valid plans."],
  [Timer, "Makespan", "Elapsed minutes until the last van finishes; vans travel concurrently."],
  [MapPin, "Unmet target", "Scooters still needed to meet station targets at the end of the run."],
  [GitBranch, "Reroutes", "Path changes triggered by closed roads during execution."],
  [ArrowDownToLine, "Downloads", "trace.json contains the playback record. A solution.json is offered only when all planned stops were served."],
];

function Methods() {
  return (
    <>
      <section className="guide-hero compact">
        <span className="eyebrow">Methods &amp; metrics</span>
        <h1>Understand the result.</h1>
        <p>The four stages share one benchmark contract. Planning uses a static road snapshot; simulation applies timed events and records what actually happened.</p>
      </section>
      <section className="guide-section stacked">
        <div><span className="eyebrow">Pipeline</span><h2>How a run is produced</h2></div>
        <div className="guide-grid">
          {methods.map(([Icon, title, copy]) => <article className="guide-card" key={title}><Icon className="guide-icon" size={22} /><h3>{title}</h3><p>{copy}</p></article>)}
        </div>
      </section>
      <section className="guide-section stacked">
        <div><span className="eyebrow">Reading the dashboard</span><h2>What the numbers mean</h2></div>
        <div className="guide-grid">
          {metrics.map(([Icon, title, copy]) => <article className="guide-card" key={title}><Icon className="guide-icon" size={22} /><h3>{title}</h3><p>{copy}</p></article>)}
        </div>
      </section>
      <p className="guide-note">A successful explicit solution is replayed through the supplied official evaluator. Fixture mode uses a hand-written control plan and test doubles, and is labeled separately from real solver results.</p>
    </>
  );
}

export default function Guide({ page, onTry, busy }) {
  return <div className="guide-page">{page === "guide" ? <Introduction onTry={onTry} busy={busy} /> : <Methods />}</div>;
}
