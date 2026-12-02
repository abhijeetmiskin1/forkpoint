"""Export a verified benchmark recording for offline inspection."""

import argparse
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path

from .directive04_workbench import render
from .directive04_live import summary


def export(recording, destination):
    payload = json.loads(recording.read_text(encoding="utf-8"))
    stable = [{key: value for key, value in row.items() if key != "start_seconds"} for row in payload["trials"]]
    calculated = sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()
    if calculated != payload["stable_sha256"]:
        raise ValueError("The input recording failed its trial checksum")
    rows = sorted(payload["trials"], key=lambda row: (row["question_budget"], row["policy"]))
    policies = {
        f"{policy} · {budget} question cap": list(trials)
        for (budget, policy), trials in groupby(rows, key=lambda row: (row["question_budget"], row["policy"]))
    }
    if not policies:
        raise ValueError("The selected recording has no trials")
    render({"policies": policies, "summary": {name: summary(trials) for name, trials in policies.items()},
            "revision": payload["revision"]}, destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recording", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    export(args.recording, args.destination)
