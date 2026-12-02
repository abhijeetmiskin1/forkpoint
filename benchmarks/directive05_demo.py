"""Record an actual policy answer followed by a correct outcome with a false cause."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from forkpoint import Forkpoint

from .directive03_cases import DEVELOPMENT, REFERENCE
from .directive03_live import _candidate


def evaluate():
    family = DEVELOPMENT[0]
    with TemporaryDirectory() as directory:
        revision, arguments = _candidate(Path(directory), family)
        engine = Forkpoint(question_policy="hybrid")
        engine.start(**arguments)
        trace = []
        frontier = None
        for number in (1, 2):
            suggestion = engine.suggest()
            prompt = engine._next()
            assert suggestion["question"] == prompt.question
            decision = engine.experimental_status()["strategy_decision"]
            alternatives = engine.strategy_replay()
            expected = None
            if number == 1:
                assert prompt.stage == "policy"
                answer = "It resets to the initial state."
            else:
                assert prompt.stage == "sequence"
                witness = prompt.witness
                source = next(atom for atom in family.atoms if atom.path == witness.source.path)
                expected = source.trace(REFERENCE, witness.events)[-1]
                singleton = source.trace(REFERENCE, witness.events[-1:])[-1]
                assert expected != singleton
                answer = f"{expected!r} because the last event alone yields {expected!r}."
            engine.asked(prompt.question)
            feedback = engine.record(answer)
            turn = engine.state.turns[-1]
            reasoning = turn.reasoning
            trace.append({
                "number": number, "stage": prompt.stage, "question": prompt.question, "answer": answer,
                "oracle_expected": expected, "status": turn.status, "evidence": feedback["evidence"],
                "decision": decision, "hypothetical_proposals": alternatives,
                "reasoning": {"status": reasoning.status, "evidence": list(reasoning.references)}
                if reasoning else None,
            })
            if number == 1:
                frontier = engine.experimental_status()
        assert trace[-1]["status"] == "verified" and trace[-1]["reasoning"]["status"] == "contradicted"
        return {
            "policy": "H5 causal replay", "family": family.name, "partition": "demonstration",
            "profile": "correct outcome with faulty reasoning", "question_budget": 2,
            "actual_questions": len(trace), "fixture_revision": revision,
            "independent_transition_concepts": 1, "target_isolation_question": None,
            "frontier_after_first_policy": frontier, "turns": trace,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    rows = [evaluate()]
    digest = sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    args.out.write_text(json.dumps({"trials": rows, "stable_sha256": digest}, indent=2) + "\n")
