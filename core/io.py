"""JSON I/O and an adapter to the unchanged official evaluator."""

import importlib.util
import json
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

from core.contracts import Case, Plan


def load_json(path: str | Path) -> dict:
    with Path(path).open(encoding="utf-8-sig") as stream:
        value = json.load(stream)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def load_case(path: str | Path) -> Case:
    case = load_json(path)
    _benchmark().validate_case(case)
    return case


def write_json(path: str | Path, value: Any) -> None:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


@lru_cache(maxsize=1)
def _benchmark() -> ModuleType:
    path = Path(__file__).resolve().parents[1] / "benchmarks_v2" / "benchmark.py"
    spec = importlib.util.spec_from_file_location("scooter_official_benchmark", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load official evaluator: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def evaluate_official(case: Case, solution: Plan) -> dict:
    """Replay a solution with the supplied, unmodified benchmark.py."""
    return _benchmark().evaluate(case, solution)
