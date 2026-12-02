"""Package a case and a simulator trace into the shared offline visualizer."""

import argparse
import json
from pathlib import Path

from core.contracts import Case
from core.io import load_case, load_json

TEMPLATE = Path(__file__).with_name("vizualizator.html")
DATA_TAG = '<script type="application/json" id="replay-data">'


def write_replay(case: Case, trace: dict, output: Path, *, label: str = "Simulation run") -> None:
    template = TEMPLATE.read_text(encoding="utf-8")
    data = json.dumps({"case": case, "trace": trace, "label": label}).replace("<", "\\u003c")
    if DATA_TAG not in template:
        raise ValueError("Replay template is missing its data tag")
    replay = template.replace(DATA_TAG, f"{DATA_TAG}{data}", 1)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(replay, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="Run the detour control with a test pathfinder")
    parser.add_argument("--case", type=Path, help="Benchmark case JSON")
    parser.add_argument("--trace", type=Path, help="trace.json produced by the simulator")
    parser.add_argument("--output", type=Path, default=Path("outputs/replay.html"))
    args = parser.parse_args(argv)
    if args.demo and (args.case or args.trace):
        parser.error("--demo takes no case or trace file")
    if not args.demo and (not args.case or not args.trace):
        parser.error("provide --demo or both --case and --trace")

    try:
        if args.demo:
            from core.testing import detour_case, detour_plan, fake_path_for
            from main import _verify
            from simulation.engine import simulate

            case = detour_case()
            result = simulate(case, detour_plan(), fake_path_for(case))
            if not _verify(case, result) or not result.metrics["complete"]:
                raise ValueError("Detour control did not complete successfully")
            trace = result.metrics
            label = "Detour control · test pathfinder"
        else:
            case, trace = load_case(args.case), load_json(args.trace)
            label = args.trace.name
        write_replay(case, trace, args.output, label=label)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")

    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
