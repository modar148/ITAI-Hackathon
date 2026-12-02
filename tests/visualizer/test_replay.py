import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from core.io import write_json
from core.testing import detour_case, detour_plan, fake_path_for
from simulation.engine import simulate
from visualizer.replay import DATA_TAG, main, write_replay


def _embedded_json(file: Path) -> str:
    return file.read_text(encoding="utf-8").split(DATA_TAG, 1)[1].split("</script>", 1)[0]


class ReplayTests(TestCase):
    def test_demo_embeds_the_actual_simulation_trace(self):
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            output = Path(folder) / "demo.html"
            self.assertEqual(main(["--demo", "--output", str(output)]), 0)
            data = json.loads(_embedded_json(output))

        self.assertEqual(data["case"]["id"], "edge_closure_detour")
        self.assertIn("test pathfinder", data["label"])
        self.assertTrue(data["trace"]["complete"])
        self.assertAlmostEqual(data["trace"]["distance_km"], 4.9)
        self.assertEqual(data["trace"]["makespan_minutes"], 8)
        self.assertEqual(data["trace"]["routes"][0]["reroutes"][0]["at_minute"], 2)

    def test_build_replay_from_incomplete_trace(self):
        case = detour_case()
        case["deadline_minutes"] = 7
        result = simulate(case, detour_plan(), fake_path_for(case))
        self.assertIsNone(result.solution)
        with TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            case_file, trace_file, output = (Path(folder) / name for name in ("case.json", "trace.json", "run.html"))
            write_json(case_file, case)
            write_json(trace_file, result.metrics)
            self.assertEqual(main(["--case", str(case_file), "--trace", str(trace_file), "--output", str(output)]), 0)
            data = json.loads(_embedded_json(output))

        self.assertEqual(data["case"], case)
        self.assertEqual(data["trace"], result.metrics)

    def test_embedded_json_cannot_close_the_script_element(self):
        label = "replay </script>"
        with TemporaryDirectory() as folder:
            output = Path(folder) / "run.html"
            write_replay(detour_case(), {}, output, label=label)
            data = _embedded_json(output)

        self.assertNotIn("<", data)
        self.assertEqual(json.loads(data)["label"], label)
