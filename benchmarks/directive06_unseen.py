"""Static assessment of two independently authored small application repositories."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

from .directive03_live import _git

REPOSITORIES = {
    "Queue Dispatch": {
        "README.md": "# Queue Dispatch\nLeases and acknowledges jobs. Storage is handled by the caller.\n",
        "queueing/lease.py": """\
INITIAL_STATE = "ready"
EVENTS = ("expire", "lease", "ack")

def lease_state(state, event):
    if state == "leased" and event == "ack":
        return "done"
    if state == "leased" and event == "expire":
        return "ready"
    if state == "ready" and event == "lease":
        return "leased"
    return state

def next_delivery(jobs, timestamp):
    ready = [job for job in jobs if job.available_at <= timestamp]
    return min(ready, key=lambda job: (job.priority, job.number), default=None)
""",
        "queueing/store.py": """\
def acknowledge(store, key, version):
    with store.transaction() as tx:
        job = tx.by_key(key)
        if job.version != version:
            return False
        tx.delete(key)
        return True
""",
        "tests/lease_examples.md": "Lease then acknowledge gives done. Expiry of a lease restores ready.\n",
    },
    "Receipt Gateway": {
        "README.md": "# Receipt Gateway\nValidates requests and deduplicates receipt payments.\n",
        "package.json": '{"name":"receipt-gateway","private":true,"scripts":{"test":"node test.mjs"}}\n',
        "src/gateway.ts": """\
export async function accept(request: Request, receipts: Map<string, string>) {
  const key = request.headers.get("Idempotency-Key");
  if (!key) return new Response("missing key", {status: 400});
  if (receipts.has(key)) return new Response(receipts.get(key), {status: 200});
  const entry = await request.json();
  if (!Number.isSafeInteger(entry.cents) || entry.cents <= 0) {
    return new Response("invalid amount", {status: 422});
  }
  receipts.set(key, String(entry.cents));
  return new Response(String(entry.cents), {status: 201});
}
""",
        "src/token.js": """\
export function token(headers) {
  return headers.authorization?.split(" ")[1] ?? null;
}
""",
        "compat/Amount.java": """\
final class Amount {
    static int total(int cents, int fee) { return Math.addExact(cents, fee); }
}
""",
        "compat/checksum.c": """\
#include <stdint.h>
uint32_t roll(uint32_t x, uint32_t y) { return (x << 5) ^ y; }
""",
    },
}

LEASE = {
    "ready": {"expire": "ready", "lease": "leased", "ack": "ready"},
    "leased": {"expire": "ready", "lease": "leased", "ack": "done"},
    "done": {"expire": "done", "lease": "done", "ack": "done"},
}


def evaluate(engine, root):
    repos = []
    revisions = {}
    for index, (name, files) in enumerate(REPOSITORIES.items()):
        repo = root / str(index)
        repo.mkdir()
        _git(repo, "init", "-q", "-b", "main")
        for file, source in files.items():
            path = repo / file
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(source)
        _git(repo, "add", ".")
        _git(repo, "commit", "-qm", "Implement request and delivery paths")
        (repo / "README.md").write_text(files["README.md"] + "\nCandidate fixture for static review.\n")
        _git(repo, "commit", "-qam", "Update project documentation")
        revisions[name] = _git(repo, "rev-parse", "HEAD")
        repos.append({"name": name, "url": f"https://example.invalid/{index}", "path": str(repo)})
    resume = root / "resume.txt"
    resume.write_text("PROJECTS\n" + "\n".join(f'{r["name"]}\n{r["url"]}' for r in repos))
    job = root / "job.md"
    job.write_text("## Requirements\n- Trace state transitions, retries, and idempotent requests.\n")
    started = perf_counter()
    brief = engine.start({"text_path": str(resume)}, repos, {"path": str(job)}, [], "ai_only")
    latency = perf_counter() - started
    rows = []
    for number in range(1, 11):
        suggestion = engine.suggest()
        question = suggestion["question"]
        if not question:
            break
        prompt = engine._next()
        witness = prompt.witness
        answer = "I cannot substantiate that from the behavior I worked on."
        independent = None
        if prompt.stage in {"sequence", "contrast"} and witness and witness.function == "lease_state":
            sequence = witness.events if prompt.stage == "sequence" else witness.events[-1:]
            independent = witness.initial
            for event in sequence:
                independent = LEASE[independent][event]
            answer = repr(independent)
        if prompt.stage == "counterfactual" and witness and witness.source.path == "queueing/lease.py":
            independent = witness.changed.initial
            for event in witness.changed.events:
                independent = LEASE[independent][event]
            answer = repr(independent)
        engine.asked(question)
        result = engine.record(answer)
        rows.append({"number": number, "stage": prompt.stage, "question": question, "answer": answer,
                     "independent_outcome": independent, "status": engine.state.turns[-1].status,
                     "references": result["evidence"]})
    return {"fixture_revisions": revisions, "preparation_seconds": latency, "brief": brief,
            "turns": rows, "report": engine.report(),
            "limits": ["Original small applications with two commits each. No candidate code executed.",
                       "Queue lease outcomes have an independent transition table.",
                       "Storage and gateway behavior need separate independent semantic verification.",
                       "No build records supplied. This does not assess failed-build handling."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine.resolve()))
    from forkpoint import Forkpoint

    with tempfile.TemporaryDirectory(prefix="forkpoint-unseen-") as temporary:
        report = evaluate(Forkpoint(), Path(temporary))
    report["engine_revision"] = subprocess.check_output(
        ["git", "-C", str(args.engine), "rev-parse", "HEAD"], text=True).strip()
    with args.out.open("x") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
