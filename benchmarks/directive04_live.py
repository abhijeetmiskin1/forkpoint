"""Compare the live interview with a question-aware fixed validated witness order."""

import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import sys

from .directive03 import build_bank, optimize_static
from .directive03_cases import DEVELOPMENT, VALIDATION
from .directive03_live import PROFILES, _git, _replay


def fixed_engine(engine, family, budget, bank, *, target_first):
    def identity(witness):
        return getattr(witness, "function", None), getattr(getattr(witness, "hypothesis", None), "name", None)

    class Fixed(engine):
        def start(self, *args, **kwargs):
            brief = super().start(*args, **kwargs)
            self.fixed = []
            opener = super()._next()
            if opener is None:
                return brief
            self.fixed.append(opener)
            probes = [probe for probe in bank if opener.witness and
                      identity(probe.witness) == identity(opener.witness)]
            opening = next((probe for probe in probes if probe.kind == "sequence"), None)
            templates = {identity(prompt.witness): prompt for prompt in self.bank
                         if prompt.stage == "sequence"}
            if opening:
                for probe in optimize_static(bank, budget - 1, opening, target_first=target_first):
                    template = templates.get(identity(probe.witness))
                    if template is None:
                        continue
                    if probe.kind == "contrast":
                        value = probe.events[-1]
                        witness = template.witness
                        template = replace(
                            template, stage="contrast",
                            question=f"In {family.name}, starting from {witness.initial!r}, what state does "
                                     f"`{witness.function}` in `{witness.source.path}` return for just the "
                                     f"single event {value!r}?",
                            reason="The independently validated fixed order includes this control.",
                        )
                        self.bank.append(template)
                    self.fixed.append(template)
            return brief

        def _next(self):
            prompts = getattr(self, "fixed", ())
            index = len(self.state.turns)
            if index < len(prompts):
                return prompts[index]
            self.state.stop_reason = "The fixed validated bank is exhausted."
            return None

    return Fixed


def summary(trials):
    targets = [trial for trial in trials if "misconception" in trial["profile"]]
    return {
        "profiles": len(trials),
        "questions": sum(trial["actual_questions"] for trial in trials),
        "observations": sum(trial["independent_transition_concepts"] for trial in trials),
        "isolated": sum(trial["target_isolation_question"] is not None for trial in targets),
        "targets": len(targets),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--budget", type=int, choices=(2, 4, 10), default=4)
    parser.add_argument("--include-fixed", action="store_true")
    args = parser.parse_args()
    sys.path.insert(0, str(args.engine.resolve()))
    from forkpoint import Forkpoint
    from forkpoint.repository import Source
    from forkpoint.stateful import stateful_witnesses

    records = {"live": []}
    if args.include_fixed:
        records.update({"fixed-coverage": [], "fixed-opener": []})
    for family in DEVELOPMENT + VALIDATION:
        policies = {"live": Forkpoint}
        if args.include_fixed:
            bank, _ = build_bank(family, Source, stateful_witnesses)
            policies.update({
                "fixed-coverage": fixed_engine(Forkpoint, family, args.budget, bank, target_first=False),
                "fixed-opener": fixed_engine(Forkpoint, family, args.budget, bank, target_first=True),
            })
        for profile in PROFILES:
            if not profile.interpretation or any(profile.interpretation in atom.outcomes for atom in family.atoms):
                for name, engine in policies.items():
                    records[name].append(_replay(engine, family, profile, args.budget))
    assert all(row["actual_questions"] <= args.budget for group in records.values() for row in group)
    stable = {name: [{k: v for k, v in row.items() if k != "start_seconds"} for row in rows]
              for name, rows in records.items()}
    run = {
        "revision": _git(args.engine, "rev-parse", "HEAD"), "budget": args.budget,
        "stable_sha256": sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest(),
        "summary": {name: summary(rows) for name, rows in records.items()}, "policies": records,
        "scope": "Paired synthetic-source-table replay. Fixed controls know the shared opening and common validated bank before the first answer.",
    }
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(run, stream, indent=2)
        stream.write("\n")
    print(json.dumps(run["summary"]))


if __name__ == "__main__":
    main()
