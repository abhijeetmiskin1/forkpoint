"""Export a verified benchmark recording for offline inspection."""

import argparse
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from .directive04_workbench import render
from .directive04_live import summary


def read_recording(recording):
    payload = json.loads(recording.read_text(encoding="utf-8"))
    stable = [{key: value for key, value in row.items() if key != "start_seconds"} for row in payload["trials"]]
    calculated = sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()
    if calculated != payload["stable_sha256"]:
        raise ValueError("The input recording failed its trial checksum")
    return payload


def export(recording, destination, *, demonstration=None, comparisons=(), budgets=(), production=None):
    policies = {}
    revisions = {}
    metrics = {}
    sources = [recording, *comparisons]
    if demonstration:
        sources.append(demonstration)
    for source in sources:
        payload = read_recording(source)
        rows = sorted(payload["trials"], key=lambda row: (row["question_budget"], row["policy"]))
        for (budget, policy), trials in groupby(rows, key=lambda row: (row["question_budget"], row["policy"])):
            if budgets and source != demonstration and budget not in budgets:
                continue
            name = f"{policy} · {budget} question cap"
            if name in policies:
                raise ValueError(f"Multiple recordings contain {name}")
            policies[name] = list(trials)
            revisions[name] = payload.get("revision")
            metrics[name] = payload.get("summary", {}).get(f"{budget}:{policy}") or summary(policies[name])
    if not policies:
        raise ValueError("The selected recordings have no trials")
    render({"policies": policies, "summary": metrics, "revisions": revisions, "production": production}, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--demonstration", type=Path)
    parser.add_argument("--comparison", type=Path, action="append", default=[])
    parser.add_argument("--budget", type=int, action="append", default=[])
    parser.add_argument("--production", help="verified default policy name for this release")
    args = parser.parse_args()
    export(args.recording, args.destination, demonstration=args.demonstration, comparisons=args.comparison, budgets=args.budget,
           production=args.production)
