import React, { useEffect, useRef, useState } from "react";
import {
  X,
  Search,
  FlaskConical,
  Play,
  RotateCcw,
  Construction,
} from "lucide-react";
import { DETOUR, number } from "./playback";

export const defaults = {
  case_id: DETOUR,
  method: "greedy",
  fixture: false,
  seed: 42,
  iterations: 500,
  time_budget_s: 2,
};

export function Dialog({ title, onClose, children }) {
  const ref = useRef(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <div className="dialog-content">
        <header>
          <h2>{title}</h2>
          <button
            className="icon-btn"
            aria-label="Close dialog"
            onClick={onClose}
          >
            <X size={19} />
          </button>
        </header>
        {children}
      </div>
    </dialog>
  );
}

export function RunSettings({
  catalog,
  initial,
  busy,
  onClose,
  onPreview,
  onRun,
}) {
  const [values, set] = useState(initial),
    [group, setGroup] = useState("all"),
    [query, search] = useState("");
  const change = (key, val) => set((prev) => ({ ...prev, [key]: val }));
  const matches = catalog.cases.filter(
    (c) =>
      (!values.fixture || catalog.fixtures.includes(c.id)) &&
      (group === "all" || c.difficulty === group) &&
      c.id.toLowerCase().includes(query.toLowerCase()),
  );
  const selected = matches.some((c) => c.id === values.case_id)
    ? values.case_id
    : matches[0]?.id;
  function submit(e) {
    e.preventDefault();
    if (selected) onRun({ ...values, case_id: selected });
  }
  return (
    <Dialog title="Run settings" onClose={onClose}>
      <form onSubmit={submit}>
        <label className="toggle-row">
          <span>
            <FlaskConical size={17} /> Fixture mode
            <small>Fixed control plan and test simulator</small>
          </span>
          <input
            type="checkbox"
            checked={values.fixture}
            onChange={(e) => {
              set((prev) => ({ ...prev, fixture: e.target.checked,
                case_id: e.target.checked ? DETOUR : prev.case_id }));
              setGroup("all");
              search("");
            }}
          />
        </label>
        <div className="field">
          <label htmlFor="difficulty">Difficulty</label>
          <select
            id="difficulty"
            value={group}
            disabled={values.fixture}
            onChange={(e) => setGroup(e.target.value)}
          >
            {[
              ["all", "All cases"],
              ["edge", "Control"],
              ["easy", "Easy"],
              ["medium", "Medium"],
              ["hard", "Hard"],
            ].map(([v, n]) => (
              <option key={v} value={v}>
                {n}
              </option>
            ))}
          </select>
        </div>
        <label className="field">
          Find a case
          <div className="search-field">
            <Search size={16} />
            <input
              type="search"
              value={query}
              onChange={(e) => search(e.target.value)}
              placeholder="Search benchmark cases"
            />
          </div>
        </label>
        <label className="field">
          Benchmark case
          <select
            value={selected ?? ""}
            onChange={(e) => change("case_id", e.target.value)}
          >
            {!matches.length && <option value="">No matching cases</option>}
            {matches.map((c) => (
              <option key={c.id} value={c.id}>{c.id}</option>
            ))}
          </select>
          <small>{matches.length} matching cases. Preview without running the solver.</small>
        </label>
        {!values.fixture && (
          <label className="field">
            Method
            <select
              value={values.method}
              onChange={(e) => change("method", e.target.value)}
            >
              <option value="greedy">Greedy dispatch</option>
              <option value="optimized">Optimized dispatch</option>
            </select>
          </label>
        )}
        {!values.fixture && values.method === "optimized" && (
          <div className="form-grid">
            {[
              ["seed", "Seed", undefined, 1],
              ["iterations", "Iterations", 0, 1],
              ["time_budget_s", "Budget (s)", 0, "any"],
            ].map(([key, title, min, step]) => (
              <label className="field" key={key}>
                {title}
                <input
                  type="number"
                  required
                  min={min}
                  step={step}
                  value={values[key]}
                  onChange={(e) =>
                    change(
                      key,
                      e.target.value === "" ? "" : Number(e.target.value),
                    )
                  }
                />
              </label>
            ))}
          </div>
        )}
        <footer>
          <button
            type="button"
            className="button"
            disabled={!selected || busy}
            onClick={() => onPreview({ ...values, case_id: selected })}
          >
            Preview case
          </button>
          <button className="button primary" disabled={!selected || busy}>
            <Play size={15} />
            Run simulation
          </button>
        </footer>
      </form>
    </Dialog>
  );
}

export function ClosureForm({ data, minute, run, onClose, onReplay }) {
  const [chosen, setChosen] = useState([]),
    [when, setWhen] = useState(
      Math.min(data.deadline_minutes - 0.01, +(minute + 1).toFixed(2)),
    );
  const [query, search] = useState("");
  const roads = data.edges.filter((e) =>
    (e.id + " " + e.from + " " + e.to)
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  const valid =
    chosen.length > 0 && when > minute && when < data.deadline_minutes;
  return (
    <Dialog title="Inject road closure" onClose={onClose}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (valid)
            onReplay({ edge_ids: chosen, minute: when, after: minute });
        }}
      >
        <p className="dialog-note">
          <Construction size={19} />
          Rerun a copy of this case from minute 0 using{" "}
          {run.fixture
            ? "the fixed fixture plan"
            : "deterministic greedy dispatch"}
          .
        </p>
        <label className="field">
          Closure minute
          <input
            type="number"
            required
            step="any"
            value={when}
            onChange={(e) =>
              setWhen(e.target.value === "" ? "" : Number(e.target.value))
            }
          />
          <small>
            After {number(minute)} min and before the{" "}
            {number(data.deadline_minutes)} min deadline.
          </small>
        </label>
        <label className="field">
          Directed roads
          <div className="search-field">
            <Search size={16} />
            <input
              value={query}
              onChange={(e) => search(e.target.value)}
              placeholder="Filter by road or junction"
            />
          </div>
        </label>
        <div className="road-list">
          {roads.map((e) => (
            <label key={e.id}>
              <input
                type="checkbox"
                checked={chosen.includes(e.id)}
                onChange={(ev) =>
                  setChosen(
                    ev.target.checked
                      ? [...chosen, e.id]
                      : chosen.filter((id) => id !== e.id),
                  )
                }
              />
              <strong>{e.id}</strong>
              <span>
                {e.from} → {e.to}
              </span>
            </label>
          ))}
          {!roads.length && <p>No matching roads.</p>}
        </div>
        <small>Choose both directed edges to close both directions.</small>
        <footer>
          <button className="button" type="button" onClick={onClose}>
            Cancel
          </button>
          <button className="button primary" disabled={!valid}>
            <RotateCcw size={15} />
            Replay from start
          </button>
        </footer>
      </form>
    </Dialog>
  );
}
