"""Export recorded experiment artifacts as a self-contained, offline workbench."""

import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import re


def export(candidate, baseline, destination):
    current = json.loads(candidate.read_text())
    old = json.loads(baseline.read_text())
    policies = {"Directive 04": current["policies"]["live"],
                "Directive 03": old["policies"]["live"],
                "Fixed coverage": current["policies"]["fixed-coverage"],
                "Fixed opener": current["policies"]["fixed-opener"]}
    payload = {
        "policies": policies,
        "summary": dict(zip(policies, [current["summary"]["live"], old["summary"]["live"],
                                      current["summary"]["fixed-coverage"], current["summary"]["fixed-opener"]])),
        "revision": current["revision"],
        "revisions": {"Directive 03": old["revision"]},
    }
    render(payload, destination)


def render(payload, destination):
    root = Path(__file__).resolve().parents[1] / "workbench"
    recording = json.dumps(payload, ensure_ascii=True, separators=(",", ":")).replace("<", r"\u003c")
    digest = sha256(recording.encode()).hexdigest()
    script = (root / "replay.js").read_text().replace("__REPLAY_DIGEST__", digest)
    values = {
        "STYLES": (root / "style.css").read_text(),
        "SCRIPT": script,
        "SCRIPT_HASH": "'sha256-" + b64encode(sha256(script.encode()).digest()).decode() + "'",
        "RECORDING": recording,
    }
    page = re.sub(r"__(STYLES|SCRIPT|SCRIPT_HASH|RECORDING)__",
                  lambda match: values[match[1]], (root / "index.html").read_text())
    destination.write_text(page, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("destination", type=Path)
    arguments = parser.parse_args()
    export(arguments.candidate, arguments.baseline, arguments.destination)
