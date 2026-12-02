import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from core.contracts import SimulationResult
from core.testing import detour_case, detour_plan, fake_path_for, fake_simulate
from visualizer.app import DashboardHandler, ThreadingHTTPServer
from visualizer.runs import DETOUR, catalog, lookup, simulate_request, with_closure


def test_browser_playback_contracts():
    suite = Path(__file__).with_name("playback.test.mjs")
    subprocess.run(["node", "--test", str(suite)], check=True,
                   env={**os.environ, "PYTHON": sys.executable})


def test_catalog_covers_benchmarks_and_validates_ids():
    assert len(catalog()) == 1000
    assert {row["difficulty"] for row in catalog().values()} == {"hard", "easy", "medium", "edge"}
    with pytest.raises(ValueError):
        lookup("../main.py")


def test_fixture_avoids_solver_import_and_reroutes_after_injection(monkeypatch):
    monkeypatch.setitem(sys.modules, "main", None)
    request = dict(case_id="edge_single_transfer", fixture=True)
    before = simulate_request(request)
    change = {"edge_ids": ["X_D", "D_X"], "minute": 1.5, "after": 0.5}
    after = simulate_request(dict(request, closures=[change]))
    assert before["case"]["events"] == lookup(request["case_id"])["events"] == []
    assert after["case"]["events"] == [{"at_minute": 1.5, "edge_ids": ["D_X", "X_D"]}]
    assert before["trace"]["makespan_minutes"] == 4 and after["trace"]["makespan_minutes"] == 8
    for previous, replay in zip(before["trace"]["routes"], after["trace"]["routes"]):
        for key, timestamp in [("traversals", "depart_minute"), ("visits", "at_minute")]:
            assert [v for v in previous[key] if v[timestamp] < 1.5] == [
                v for v in replay[key] if v[timestamp] < 1.5]
    assert after["trace"]["reroute_count"] == 1
    assert after["trace"]["routes"][1]["traversals"] == []


@pytest.mark.parametrize("ids,minute", [([], 2), (["typo"], 2), (["A_X"], 0), (["A_X"], 1),
                                       (["A_X"], 180), (["X_D"], 3), (["A_X"], float("nan"))])
def test_bad_closure_preserves_original(ids, minute):
    case = detour_case()
    with pytest.raises(ValueError):
        with_closure(case, ids, minute, after=1)
    assert case == detour_case()


def test_explicit_run_calls_solver_and_replay_forces_greedy(monkeypatch):
    calls = []

    def spy(case, **config):
        calls.append(config)
        return fake_simulate(case, detour_plan(), fake_path_for(case))

    monkeypatch.setattr("main.solve_case", spy)
    settings = dict(case_id=DETOUR, method="optimized", seed=9, iterations=10, time_budget_s=0)
    result = simulate_request(settings)
    assert not result["fixture"] and result["method"] == "optimized"
    assert calls == [dict(method="optimized", seed=9, iterations=10, time_budget_s=0)]
    result = simulate_request(dict(settings, closures=[{"edge_ids":["X_A"],"minute":4,"after":3}]))
    assert calls[-1]["method"] == result["method"] == "greedy"


@pytest.fixture
def api_server():
    with ThreadingHTTPServer(("127.0.0.1", 0), DashboardHandler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def test_http_api_real_error_is_explicit_and_partial_trace_has_no_solution(api_server, monkeypatch):
    def missing(case, **config):
        raise NotImplementedError("missing router")
    monkeypatch.setattr("main.solve_case", missing)
    request = Request(api_server+"/api/run", json.dumps({"case_id":DETOUR}).encode(),
                      {"Content-Type":"application/json"})
    with pytest.raises(HTTPError) as err:
        urlopen(request)
    assert err.value.code == 503
    assert json.load(err.value)["code"] == "solver_unavailable"
    monkeypatch.setattr("main.solve_case", lambda *a, **k: SimulationResult(None, {
        "complete": False, "failure_reason": "No path", "routes": []}))
    with urlopen(request) as response:
        result = json.load(response)
    assert result["trace"]["failure_reason"] == "No path" and result["solution"] is None
