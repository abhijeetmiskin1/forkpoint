"""Run the unmodified official harness and summarize its saved outputs."""
import argparse
from collections import Counter, defaultdict
from datetime import UTC, datetime
import json
import math
import os
from pathlib import Path
import platform
import shlex
from statistics import median
import subprocess
import sys


def load(path):
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return None


def evidence_count(value):
    if isinstance(value, dict):
        own = int(value.get("type") in ("answer", "build", "code", "commit",
                                        "job_description", "resume"))
        return own + sum(evidence_count(child) for child in value.values())
    if isinstance(value, list):
        return sum(evidence_count(child) for child in value)
    return 0


def timings(values):
    ordered = sorted(values)
    if not ordered:
        return None
    return {
        "count": len(ordered), "p50": median(ordered),
        "p95": ordered[math.ceil(0.95 * len(ordered)) - 1], "max": ordered[-1],
    }


def run_harness(kit, output, environment, action, command, options):
    invocation = [sys.executable, "-m", "harness", action, *command, *options,
                  "--out", str(output)]
    log = output.with_suffix(".log")
    with log.open("w", encoding="utf-8") as stream:
        return subprocess.run(
            invocation, cwd=kit, env=environment, stdout=stream, stderr=subprocess.STDOUT,
            check=False,
        ).returncode


def inspect_run(path, exit_code):
    validation = load(path / "validation.json") or {}
    transcript = load(path / "transcript.json") or {}
    calls = transcript.get("calls", [])
    failures_by_kind = Counter(item["kind"] for item in validation.get("problems", []))
    return {
        "exit_code": exit_code,
        "valid": validation.get("valid", False),
        "problems": validation.get("problems", []),
        "problems_by_kind": dict(failures_by_kind),
        "warnings": validation.get("warnings", []),
        "failure": transcript.get("failure"),
        "questions": sum(call["method"] == "asked" for call in calls),
        "evidence_references_checked": sum(evidence_count(call.get("result")) for call in calls),
        "latency": load(path / "latency.json"),
        "method_seconds": {method: timings([call["seconds"] for call in calls
                                           if call["method"] == method])
                           for method in sorted({call["method"] for call in calls})},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, required=True, help="unmodified official starter kit")
    parser.add_argument("--out", type=Path, required=True, help="new directory for results")
    parser.add_argument("--docker-image", help="use a locally built Docker image")
    parser.add_argument("--gpus-all", action="store_true", help="pass GPUs to the Docker image")
    parser.add_argument("--script", type=Path, help="script to apply to each interview")
    args = parser.parse_args()
    if args.gpus_all and not args.docker_image:
        parser.error("--gpus-all requires --docker-image")
    kit = args.kit.resolve()
    candidates = sorted(kit.glob("candidates/*/candidate.json"))
    job = kit / "ranking" / "job_description.md"
    script = (args.script or kit / "examples" / "scripts" / "demo_script.json").resolve()
    if not (candidates and script.is_file() and job.is_file() and (kit / "harness").is_dir()):
        parser.error("expected starter-kit harness, candidate manifests, ranking job and script")
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False)

    environment = {key: item for key, item in os.environ.items() if not key.startswith("HARNESS_")}
    if args.docker_image:
        command = ["--docker-image", args.docker_image]
        if args.gpus_all:
            command += ["--gpus", "all"]
    else:
        environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
        command = ["--cmd", shlex.join([sys.executable, "-m", "forkpoint"])]

    results = []
    complete_copilot_runs = []
    call_times = defaultdict(list)
    for manifest in candidates:
        for mode in ("copilot", "ai_only"):
            run = output / f"{manifest.parent.name}-{mode}"
            options = ["--candidate", str(manifest.parent), "--job-description", str(job),
                       "--script", str(script), "--mode", mode]
            result = inspect_run(run, run_harness(kit, run, environment, "run", command, options))
            result.update({"candidate": manifest.parent.name, "mode": mode})
            results.append(result)
            transcript = load(run / "transcript.json") or {}
            for call in transcript.get("calls", []):
                call_times[call["method"]].append(call["seconds"])
            if result["valid"] and mode == "copilot":
                complete_copilot_runs.append(run)

    rank = {"valid": False, "permutation_equal": False, "runs": []}
    if len(complete_copilot_runs) == len(candidates):
        rankings = []
        for suffix, runs in (("forward", complete_copilot_runs),
                             ("reversed", complete_copilot_runs[::-1])):
            run = output / f"rank-{suffix}"
            options = ["--runs", *map(str, runs)]
            result = inspect_run(run, run_harness(kit, run, environment, "rank", command, options))
            rank["runs"].append(result)
            rankings.append(load(run / "ranking.json"))
        rank["valid"] = all(result["valid"] and result["exit_code"] == 0 for result in rank["runs"])
        expected = {load(manifest)["id"] for manifest in candidates}
        ranking_ids = [item["candidate"] for item in (rankings[0] or {}).get("ranking", [])]
        rank["candidate_ids_correct"] = len(ranking_ids) == len(expected) and set(ranking_ids) == expected
        rank["permutation_equal"] = rank["valid"] and rankings[0] == rankings[1]

    first_run = output / "repro"
    options = ["--candidate", str(candidates[0].parent), "--job-description", str(job),
               "--script", str(script), "--mode", "ai_only"]
    repro_exit = run_harness(kit, first_run, environment, "repro", command, options)
    repro = load(first_run / "repro.json") or {}
    summary = {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "host": platform.platform(),
        "python": platform.python_version(),
        "docker_image": args.docker_image,
        "gpu_flag": args.gpus_all,
        "candidates": len(candidates),
        "interviews": results,
        "method_seconds": {method: timings(values) for method, values in sorted(call_times.items())},
        "ranking": rank,
        "repro": {**repro, "exit_code": repro_exit},
    }
    (output / "matrix.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(output / "matrix.json")
    passed = all(result["valid"] and result["exit_code"] == 0 and not result["warnings"]
                 and result["questions"] <= 10 for result in results)
    rank_clean = all(not result["warnings"] for result in rank["runs"])
    return 0 if (passed and rank_clean and rank.get("candidate_ids_correct")
                 and rank["permutation_equal"] and repro_exit == 0 and repro.get("identical")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
