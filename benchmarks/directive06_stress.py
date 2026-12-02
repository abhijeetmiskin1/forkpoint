"""Measure a bounded synthetic workload using public interview operations."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from forkpoint import Forkpoint

from .directive03_cases import DEVELOPMENT
from .directive03_live import _candidate, _git


def evaluate():
    samples = {}
    counts = []

    def call(method, *args, **kwargs):
        started = perf_counter()
        result = method(*args, **kwargs)
        samples.setdefault(method.__name__, []).append(perf_counter() - started)
        return result

    with TemporaryDirectory(prefix="forkpoint-stress-") as temporary:
        root = Path(temporary)
        _, arguments = _candidate(root, DEVELOPMENT[0])
        repo = root / "repository"
        for index in range(180):
            (repo / f"utility_{index:03}.py").write_text(
                f"def eligible_{index}(score):\n    return score >= {index}\n"
            )
        _git(repo, "add", "--", ".")
        _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Add bounded workload")
        engine = Forkpoint()
        for _ in range(5):
            call(engine.start, **arguments)
            questions = 0
            for _ in range(10):
                question = call(engine.suggest)["question"]
                if not question:
                    break
                call(engine.asked, question)
                call(engine.record, "I cannot verify the requested behavior. " * 125)
                call(engine.notes)
                questions += 1
            counts.append(questions)
            call(engine.report)
    return {
        "sessions": len(counts),
        "additional_source_files": 180,
        "answer_characters": len("I cannot verify the requested behavior. " * 125),
        "questions_by_session": counts,
        "max_ms": {name: round(max(values) * 1000, 3) for name, values in samples.items()},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.write_text(json.dumps(evaluate(), indent=2) + "\n")
