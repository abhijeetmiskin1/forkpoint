"""Run controlled stateful-answer comparisons through the official harness."""
import argparse
from itertools import chain
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

from .official_matrix import inspect_run, load, run_harness
from .stateful_cases import DEVELOPMENT, HOLDOUT
from .stateful_witness import fixed_bank


GIT = ["git", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
       "-c", "user.name=Forkpoint Fixture", "-c", "user.email=fixture@example.test"]


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def pdf_text(lines):
    """Create the fixed ASCII fixture resume without PDF or network dependencies."""
    escaped = [line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") for line in lines]
    drawing = ("BT /F1 10 Tf 50 740 Td 13 TL "
               + " T* ".join(f"({line}) Tj" for line in escaped) + " ET").encode("ascii")
    objects = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Count 1 /Kids [3 0 R] >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        f"<< /Length {len(drawing)} >>\nstream\n".encode("ascii") + drawing + b"\nendstream",
    )
    document = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(document))
        document += f"{i} 0 obj\n".encode("ascii") + obj + b"\nendobj\n"
    start = len(document)
    document += (f"xref\n0 {len(offsets) + 1}\n0000000000 65535 f \n"
                 + "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
                 + f"trailer\n<< /Size {len(offsets) + 1} /Root 1 0 R >>\n"
                   f"startxref\n{start}\n%%EOF\n").encode("ascii")
    return document


def synthetic_candidate(base, case):
    name = case.name.replace("_", "-")
    url = f"https://gitforge.example/forkpoint/{name}"
    candidate = base / f"{case.partition}-candidate"
    repository = base / f"{case.partition}-source"
    repository.mkdir()
    (candidate / "repos").mkdir(parents=True)
    (candidate / "build_results" / name).mkdir(parents=True)
    file = repository / f"{case.name}.py"
    file.write_text(case.source, encoding="utf-8")
    # Syntax compilation only. The transition source is never executed here.
    compile(case.source, file.name, "exec")
    git_env = dict(os.environ, GIT_AUTHOR_DATE="2000-01-01T00:00:00Z",
                   GIT_COMMITTER_DATE="2000-01-01T00:00:00Z")
    for args in (("init", "-q", "-b", "main", "--object-format=sha1"),
                 ("add", file.name), ("commit", "-qm", "Add independent synthetic source")):
        subprocess.run([*GIT, *args], cwd=repository, env=git_env, check=True)
    revision = subprocess.check_output([*GIT, "rev-parse", "HEAD"], cwd=repository, text=True).strip()
    bundle = f"repos/{name}.bundle"
    subprocess.run([*GIT, "bundle", "create", str(candidate / bundle), "HEAD", "main"],
                   cwd=repository, env=git_env, check=True)

    lines = ("Selected Projects", f"- [{name}]({url})", "  - Uses Python to model state transitions.")
    (candidate / "resume.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (candidate / "resume.pdf").write_bytes(pdf_text(lines))
    (candidate / "job_description.md").write_text(
        "## Requirements\n- Trace Python state transitions.\n", encoding="utf-8")
    build_log = f"build_results/{name}/build.log"
    run_output = f"build_results/{name}/run_output.txt"
    (candidate / build_log).write_text("Python syntax compilation succeeded.\n", encoding="utf-8")
    events, actual, alternative = fixed_bank(case)
    write_json(candidate / run_output, {"source": "Independent transition table",
                                        "events": events, "states": actual})
    write_json(candidate / "candidate.json", {
        "id": f"{case.partition}-fixture",
        "resume": {"pdf": "resume.pdf", "text": "resume.txt"},
        "job_description": "job_description.md",
        "repos": [{"name": name, "url": url, "bundle": bundle}],
        "build_results": [{
            "repo": name, "status": "success", "environment": "synthetic fixture",
            "build_command": "Python syntax compilation", "build_exit_code": 0,
            "build_log": build_log, "run_command": "Independent transition table replay",
            "run_exit_code": 0, "run_output": run_output,
        }],
    })
    return candidate, revision, events, actual, alternative


def use_case(kit, output, command, env, case):
    candidate, revision, events, actual, alternative = synthetic_candidate(output, case)
    if case.partition == "development":
        retain = "It keeps the current state"
        rival = "It returns the initial state"
    else:
        retain = "It uses the current state in the checks"
        rival = "It uses the initial state in the checks"

    # Answers come from authored transition tables, independently of the engine.
    reference_only_last = case.reference(case.initial, events[-1])
    variations = (
        ("reference", (retain, reference_only_last, actual[-1]), "verified", "single event"),
        ("alternative", (rival, alternative[-1], reference_only_last), "contradicted", "input sequence"),
    )
    cases = []
    for variant, answers, note_kind, expected_follow_up in variations:
        folder = output / f"{case.partition}-{variant}"
        script = output / f"{case.partition}-{variant}-script.json"
        write_json(script, {
            "notes_after_each_turn": True,
            "turns": [{"question": None, "answer": answer} for answer in answers],
        })
        code = run_harness(kit, folder, env, "run", command,
                           ["--candidate", str(candidate), "--mode", "ai_only", "--script", str(script)])
        status = inspect_run(folder, code)
        transcript = load(folder / "transcript.json") or {}
        notes = load(folder / "notes.json") or {}
        report = load(folder / "report.json") or {}
        records = [
            {"method": call["method"], "params": call["params"], "result": call["result"]}
            for call in transcript.get("calls", [])
            if call["method"] in {"suggest", "asked", "record"}
        ]
        suggestions = [item["result"] for item in records if item["method"] == "suggest" and item["result"]]
        follow_up = suggestions[1]["question"] if len(suggestions) > 1 else ""
        verified = len(notes.get(note_kind, [])) >= 2
        expected_level = 2 if variant == "reference" else None
        skill_ok = report.get("skills", {}).get("understanding", {}).get("level") == expected_level
        verdict_ok = report.get("verdict") == "Inconclusive"
        cases.append({
            "candidate_family": case.name, "partition": case.partition, "variant": variant,
            "source_revision": revision, "initial_state": case.initial, "events": events,
            "reference_observations": actual, "alternative_observations": alternative,
            "oracle": "independently authored transition table compared to live source replay",
            "official_harness": status, "interview_trace": records, "notes": notes,
            "report": report,
            "adaptive_follow_up_verified": expected_follow_up in (follow_up or ""),
            "assessment_verified": verified and skill_ok and verdict_ok,
        })
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--docker-image")
    args = parser.parse_args()
    kit = args.kit.resolve()
    if not (kit / "harness").is_dir():
        parser.error("expected an extracted official starter kit")
    output = args.out.resolve()
    output.mkdir(parents=True, exist_ok=False)
    env = {key: item for key, item in os.environ.items() if not key.startswith("HARNESS_")}
    if args.docker_image:
        command = ["--docker-image", args.docker_image]
    else:
        env["PYTHONPATH"] = str(Path(__file__).resolve().parents[1])
        command = ["--cmd", shlex.join([sys.executable, "-m", "forkpoint"])]

    cases = list(chain.from_iterable(use_case(kit, output, command, env, case)
                                     for case in (DEVELOPMENT, HOLDOUT)))
    result = output / "stateful_harness.json"
    write_json(result, cases)
    print(result)
    return 0 if all(
        run["official_harness"]["valid"] and run["official_harness"]["exit_code"] == 0
        and not run["official_harness"]["warnings"] and run["official_harness"]["questions"] == 3
        and run["adaptive_follow_up_verified"] and run["assessment_verified"]
        for run in cases
    ) else 1


if __name__ == "__main__":
    raise SystemExit(main())
