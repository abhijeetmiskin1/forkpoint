"""Repeat the independently labeled Directive 06 semantic regression audit."""

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path
import statistics
import sys
from time import perf_counter_ns


def audit(engine):
    sys.path.insert(0, str(engine.resolve()))
    fixture = Path(__file__).resolve().parents[1] / "tests" / "test_semantics06.py"
    spec = importlib.util.spec_from_file_location("semantics06", fixture)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    cases = module.cases()
    counts = defaultdict(Counter)
    mismatches = []
    for family, parse, answer, expected in cases:
        actual = module.interpretations(parse(answer))
        counts[family]["total"] += 1
        counts[family]["correct"] += int(actual == expected)
        if actual != expected:
            mismatches.append([family, answer, list(expected), list(actual)])
    latencies = []
    for _ in range(200):
        started = perf_counter_ns()
        for _, parse, answer, _ in cases:
            parse(answer)
        latencies.append((perf_counter_ns() - started) / len(cases) / 1000)
    return {
        "families": counts,
        "mismatches": mismatches,
        "median_batch_us_per_case": statistics.median(latencies),
        "p95_batch_us_per_case": statistics.quantiles(latencies, n=20)[18],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    print(json.dumps(audit(parser.parse_args().engine), indent=2))
