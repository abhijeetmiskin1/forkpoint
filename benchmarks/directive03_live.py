"""Replay independently labeled candidates through the live Forkpoint interview interface."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from time import perf_counter

from .directive03 import Profile, key, opening_answer
from .directive03_cases import DEVELOPMENT, GUARDS, REFERENCE, RESET, VALIDATION


PROFILES = (
    Profile("knowledgeable"),
    Profile("specific reset misconception", RESET),
    Profile("specific initial-guard misconception", GUARDS),
    Profile("ambiguous", ambiguity=True),
    Profile("partial contribution", partial=True),
)


def _git(root, *args):
    env = {"PATH": os.environ.get("PATH", os.defpath), "LC_ALL": "C",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_AUTHOR_NAME": "Forkpoint Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
           "GIT_COMMITTER_NAME": "Forkpoint Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
           "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
    return subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-C", str(root), *args],
                          env=env, text=True, capture_output=True, check=True).stdout.strip()


def _candidate(root, family):
    repo = root / "repository"
    repo.mkdir()
    url = f"https://example.invalid/{family.name}"
    resume = root / "resume.txt"
    job = root / "job.md"
    resume.write_text(f"PROJECTS\n{family.name}\n{url}\n", encoding="utf-8")
    job.write_text("## Requirements\n- Trace Python state transitions.\n", encoding="utf-8")
    for atom in family.atoms:
        (repo / atom.path).write_text(atom.source, encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "--", ".")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "Add independent transition fixtures")
    return _git(repo, "rev-parse", "HEAD"), {
        "resume": {"text_path": str(resume)}, "job_description": {"path": str(job)},
        "repos": [{"name": family.name, "url": url, "path": str(repo)}], "build_results": [],
        "mode": "ai_only",
    }


def _answer(profile, prompt, atoms, target):
    witness = prompt.witness if prompt else None
    atom = atoms.get(witness.source.path) if witness else None
    stage = prompt.stage if prompt else "unbound"
    if not atom or not atom.outcomes:
        return "I do not have evidence for that question.", None, None
    if profile.partial and atom is not target:
        return "That module was outside my contribution.", None, None
    if stage == "policy":
        rival = witness.hypothesis.name
        active = profile if atom is target and (not profile.interpretation or rival == profile.interpretation) else Profile("knowledgeable")
        return opening_answer(active, prompt), active.interpretation, None
    if stage not in {"sequence", "contrast"}:
        return "I do not have evidence for that question.", None, None
    events = witness.events if stage == "sequence" else witness.events[-1:]
    if key(witness.initial) != key(atom.initial) or any(event not in atom.alphabet for event in events):
        raise ValueError("Live planner offered a transition outside the independently declared replay domain")
    facts = {name: atom.trace(name, events)[-1] for name in atom.outcomes}
    expected = facts[REFERENCE]
    if profile.ambiguity:
        alternates = [value for name, value in facts.items() if name != REFERENCE and key(value) != key(expected)]
        answer = f"Either {expected!r} or {alternates[0]!r}." if alternates else "I am not sure."
        return answer, None, expected
    chosen = profile.interpretation if atom is target else None
    return repr(facts.get(chosen, expected)), chosen if chosen in facts else None, expected


def _replay(system_type, family, profile, budget, *, diagnostics=False, answerer=_answer):
    with tempfile.TemporaryDirectory(prefix="forkpoint-live-benchmark-") as temporary:
        revision, arguments = _candidate(Path(temporary), family)
        system = system_type()
        started = perf_counter()
        system.start(**arguments)
        start_seconds = perf_counter() - started
        atoms = {atom.path: atom for atom in family.atoms}
        target = next((atom for atom in family.atoms if profile.interpretation in atom.outcomes),
                      family.atoms[0])
        touched = set()
        detected = None
        turns = []
        frontier = None
        for number in range(1, budget + 1):
            suggested = system.suggest()
            question = suggested["question"]
            if not question:
                break
            # Recover the live stage and selected input for an independent synthetic responder.
            # Candidate-facing questions and evidence are still obtained from the official methods.
            bound = system._next()
            if not bound or bound.question != question:
                raise AssertionError("Live suggestion does not match its actual bound prompt")
            decision = None
            if diagnostics:
                decision = system.experimental_status().get("strategy_decision")
                alternatives = system.strategy_replay() if hasattr(system, "strategy_replay") else None
            answer, rival, expected = answerer(profile, bound, atoms, target)
            system.asked(question)
            result = system.record(answer)
            status = system.state.turns[-1].status
            if bound.stage in {"sequence", "contrast"} and status in {"verified", "contradicted"}:
                touched.add(bound.witness.atom_id)
                atom = atoms[bound.witness.source.path]
                events = bound.witness.events if bound.stage == "sequence" else bound.witness.events[-1:]
                if rival and status == "contradicted" and key(atom.trace(rival, events)[-1]) != key(expected):
                    detected = detected or number
            if frontier is None and callable(getattr(system, "experimental_status", None)) and bound.stage == "policy":
                frontier = system.experimental_status()
            turns.append({"number": number, "stage": bound.stage, "question": question, "answer": answer,
                          "oracle_expected": expected, "status": status,
                          "evidence": [item for item in result["evidence"] if item["type"] != "job_description"]})
            if diagnostics:
                reasoning = system.state.turns[-1].reasoning
                turns[-1].update({"decision": decision, "hypothetical_proposals": alternatives,
                                  "reasoning": ({"status": reasoning.status,
                                                 "evidence": list(reasoning.references)}
                                                if reasoning else None)})
        report = system.report()
        return {"family": family.name, "partition": family.partition, "fixture_revision": revision,
                "profile": profile.name, "question_budget": budget, "actual_questions": len(turns),
                "turns": turns, "independent_transition_concepts": len(touched),
                "target_isolation_question": detected, "understanding": report["skills"]["understanding"]["level"],
                "ownership": report["verdict"], "frontier_after_first_policy": frontier,
                "start_seconds": start_seconds}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--budget", type=int, choices=(2, 4, 10), default=4)
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine.resolve()))
    from forkpoint import Forkpoint

    trials = [_replay(Forkpoint, family, profile, args.budget)
              for family in DEVELOPMENT + VALIDATION for profile in PROFILES
              if not profile.interpretation or any(profile.interpretation in atom.outcomes for atom in family.atoms)]
    stable = [{key: value for key, value in trial.items() if key != "start_seconds"} for trial in trials]
    payload = {"revision": _git(args.engine, "rev-parse", "HEAD"), "trials": trials,
               "stable_trial_sha256": sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest(),
               "limitation": "Direct API replay with a source-table synthetic respondent. The engine's private stage tags route the test respondent and do not supply its expected outcome."}
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
