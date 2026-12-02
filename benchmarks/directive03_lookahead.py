"""Compare one-step and two-step minimax selection on the opened witness bank."""

import argparse
from dataclasses import dataclass
import json
from pathlib import Path

from forkpoint.frontier import HypothesisFrontier
from forkpoint.repository import Source
from forkpoint.semantics import key, UNKNOWN
from forkpoint.stateful import stateful_witnesses

from .directive03 import build_bank
from .directive03_cases import DEVELOPMENT, VALIDATION


MAX_ROWS = 16


@dataclass
class Work:
    partitions: int = 0


def outcomes(row, models, work):
    work.partitions += 1
    known = {}
    unknown = set()
    for item in row.predictions:
        if item.model not in models:
            continue
        if item.value is UNKNOWN:
            unknown.add(item.model)
        else:
            known.setdefault(key(item.value), set()).add(item.model)
    return tuple(frozenset(group | unknown) for group in known.values()) or (models,)


def residual(rows, models, work):
    if len(models) <= 1 or not rows:
        return len(models)
    return min(max(map(len, outcomes(row, models, work))) for row in rows)


def plan(rows, models, work, *, depth):
    def metric(row):
        partitions = outcomes(row, models, work)
        if depth == 1:
            return max(map(len, partitions))
        remaining = tuple(other for other in rows if other.scenario_key != row.scenario_key)
        return max(residual(remaining, group, work) for group in partitions)

    ranked = [(metric(row), len(row.witness.events), row.witness.search.evaluated_steps,
               row.witness.identifier, row) for row in rows]
    return min(ranked, key=lambda item: item[:-1])[-1]


def evaluate():
    results = []
    for family in DEVELOPMENT + VALIDATION:
        probes, _ = build_bank(family, Source, stateful_witnesses)
        frontier = HypothesisFrontier(probe.witness for probe in probes if probe.kind == "sequence")
        for atom_id in sorted({row.witness.atom_id for row in frontier.matrix}):
            by_scenario = {
                row.scenario_key: row for row in frontier.matrix if row.witness.atom_id == atom_id
            }
            rows = tuple(by_scenario.values())[:MAX_ROWS]
            active = frozenset(frontier.status(atom_id).active)
            greedy_work, lookahead_work = Work(), Work()
            greedy = plan(rows, active, greedy_work, depth=1)
            two_step = plan(rows, active, lookahead_work, depth=2)
            def after_two(first):
                remaining = tuple(row for row in rows if row.scenario_key != first.scenario_key)
                audit = Work()
                return max(residual(remaining, group, audit) for group in outcomes(first, active, audit))
            results.append({
                "family": family.name,
                "atom": greedy.witness.function,
                "active_models": len(active),
                "eligible_scenarios": len(rows),
                "greedy_first": list(greedy.witness.events),
                "lookahead_first": list(two_step.witness.events),
                "greedy_two_step_worst_remaining": after_two(greedy),
                "lookahead_two_step_worst_remaining": after_two(two_step),
                "greedy_partition_evaluations": greedy_work.partitions,
                "lookahead_partition_evaluations": lookahead_work.partitions,
            })
    return {
        "scope": ("Exploratory, opened fixtures only. Both methods use the same independently "
                  "validated finite witness bank and hypothetical known outcomes."),
        "lookahead_improvements": sum(item["lookahead_two_step_worst_remaining"]
                                     < item["greedy_two_step_worst_remaining"] for item in results),
        "cases": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    arguments = parser.parse_args()
    result = evaluate()
    with arguments.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(arguments.out)
