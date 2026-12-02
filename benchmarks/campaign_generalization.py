"""Paired, source-only evaluation of previously unseen application modules."""

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .directive03_live import _git


MODULES = {
    "Dispatch Control": {
        "service/admission.ts": """\
export function admissionStatus(queued: number): number {
    if (queued >= 8) {
        return 429;
    }
    return 202;
}
""",
        "service/retry.mjs": """\
export function allowsRetry(attempt) {
    if (attempt < 4) return true;
    return false;
}
""",
        "service/amount.ts": """\
export function validateAmount(entry: { cents: unknown }) {
    if (!Number.isSafeInteger(entry.cents) || entry.cents <= 0) {
        return 422;
    }
    return 200;
}
""",
        "service/bridge.ts": """\
export async function forward(queue: Queue, request: Request) {
    return queue.send(await request.json());
}
""",
    },
    "Archive Delivery": {
        "service/Throttle.java": """\
final class Throttle {
    static boolean canDispatch(int active) {
        if (active >= 12) return false;
        return true;
    }
}
""",
        "native/window.c": """\
int retry_window(int errors) {
    if (errors > 5) {
        return 0;
    }
    return 1;
}
""",
        "native/hash.c": """\
#include <stdint.h>
uint32_t archive_hash(uint32_t value) { return (value << 3) ^ value; }
""",
    },
}

# Manually inferred answers at the literal boundary, separately for the local
# branch question and the whole-function question. No production oracle is used.
LABELS = {
    "service/admission.ts": ("TypeScript", "admissionStatus", 8, True, 429),
    "service/amount.ts": ("TypeScript", "validateAmount", 0, True, 422),
    "service/retry.mjs": ("JavaScript", "allowsRetry", 4, False, False),
    "service/Throttle.java": ("Java", "canDispatch", 12, True, False),
    "native/window.c": ("C", "retry_window", 5, False, 1),
}
UNSUPPORTED = {"service/bridge.ts", "native/hash.c"}


def render_answer(value):
    return ("Yes" if value else "No") if type(value) is bool else str(value)


def evaluate(engine_type, extract, source_type):
    extraction = []
    interviews = []
    for project, modules in MODULES.items():
        for file, source in modules.items():
            for witness in extract(source_type(project, file, source)):
                label = LABELS.get(file)
                if not label:
                    extraction.append({"path": file, "verdict": "unsupported witness"})
                    continue
                language, function, argument, branch, returns = label
                expected = branch if witness.branch_only else returns
                correct = (witness.language == language
                           and (witness.function == function or witness.branch_only and witness.start == 2)
                           and witness.argument == argument and type(witness.expected) is type(expected)
                           and witness.expected == expected)
                extraction.append({"path": file, "kind": "branch" if witness.branch_only else "return",
                                   "expected": expected, "verdict": "verified" if correct else "incorrect"})
        with TemporaryDirectory(prefix="forkpoint-generalization-") as directory:
            root = Path(directory)
            repo = root / "repository"
            repo.mkdir()
            resume = root / "resume.txt"
            url = "https://example.invalid/application"
            resume.write_text(f"PROJECTS\n{project}\n{url}\n")
            job = root / "job.md"
            job.write_text("## Requirements\n- Explain retry limits and admission checks.\n")
            for file, source in modules.items():
                path = repo / file
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text(source)
            _git(repo, "init", "-q", "-b", "main")
            _git(repo, "add", ".")
            _git(repo, "commit", "-qm", "Implement application dispatch boundaries")
            (repo / "README.md").write_text(f"# {project}\nDispatch and resource boundaries.\n")
            _git(repo, "add", ".")
            _git(repo, "commit", "-qm", "Document application scope")
            engine = engine_type()
            engine.start({"text_path": str(resume)}, [{"name": project, "url": url, "path": str(repo)}],
                         {"path": str(job)}, [], "ai_only")
            turns = []
            for _ in range(10):
                question = engine.suggest()["question"]
                if not question:
                    break
                prompt = engine._next()
                witness = prompt.witness
                file = witness.source.path if witness else None
                label = LABELS.get(file)
                expected = None
                if (label and prompt.stage == "boundary" and getattr(witness, "language", None)
                        and witness.argument == label[2]):
                    expected = label[3] if witness.branch_only else label[4]
                answer = render_answer(expected) if expected is not None else "I do not have enough information."
                engine.asked(question)
                result = engine.record(answer)
                turns.append({"path": file, "question": question, "answer": answer, "expected": expected,
                              "status": engine.state.turns[-1].status, "evidence": result["evidence"]})
            interviews.append({"project": project, "source_revision": _git(repo, "rev-parse", "HEAD"),
                               "turns": turns})
    return {
        "extraction": extraction, "interviews": interviews, "unsupported_paths": sorted(UNSUPPORTED),
        "summary": {
            "extraction": dict(Counter(row["verdict"] for row in extraction)),
            "unsupported_abstentions": sum(not any(row["path"] == path for row in extraction)
                                           for path in UNSUPPORTED),
            "actual_questions": sum(len(interview["turns"]) for interview in interviews),
            "independent_verified_paths": sorted({row["path"] for interview in interviews
                                                  for row in interview["turns"]
                                                  if row["expected"] is not None and row["status"] == "verified"}),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine.resolve()))
    from forkpoint import Forkpoint
    from forkpoint.language_semantics import language_witnesses
    from forkpoint.repository import Source

    report = evaluate(Forkpoint, language_witnesses, Source)
    report["engine_revision"] = subprocess.check_output(
        ["git", "-C", args.engine, "rev-parse", "HEAD"], text=True).strip()
    with args.out.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
