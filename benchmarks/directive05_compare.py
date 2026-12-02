"""Run the budget frontier against independent synthetic behavior tables."""

import argparse
import ast
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
from statistics import median
import sys
from time import perf_counter

from .directive03 import build_bank, key
from .directive03_cases import DEVELOPMENT, VALIDATION
from .directive03_live import PROFILES, _answer, _replay
from .directive04_live import fixed_engine, summary


BUDGETS = (2, 4, 6, 8, 10)


def diagnostics(row):
    erroneous = 0
    abstentions = 0
    for turn in row["turns"]:
        if turn["stage"] not in {"sequence", "contrast"} and not (
            turn["stage"] == "counterfactual" and turn["oracle_expected"] is not None
        ):
            continue
        if turn["status"] == "unclear":
            abstentions += 1
        if turn["status"] == "contradicted":
            try:
                observed = ast.literal_eval(turn["answer"])
            except (ValueError, SyntaxError):
                erroneous += 1
            else:
                erroneous += key(observed) == key(turn["oracle_expected"])
    return erroneous, abstentions


def evaluate(Forkpoint, families, make_bank, configurations, budgets, *, trace_decisions=False, answerer=_answer, native_limit=False):
    results = []
    audited = {}
    bank_costs = {}
    for family in families:
        started = perf_counter()
        bank, checks = make_bank(family)
        bank_costs[family.name] = perf_counter() - started
        audited[family.name] = checks
        if any(not check["oracle_matches_shortest"] for check in checks):
            raise ValueError(f"Independent witness audit failed for {family.name}")
        for budget in budgets:
            runnable = {}
            for name in configurations:
                if name in {"F0", "F1"}:
                    runnable[name] = fixed_engine(Forkpoint, family, budget, bank, target_first=name == "F0")
                elif name in {"B6", "F6"}:
                    policy = "budget" if name == "B6" else "fixed"
                    runnable[name] = lambda policy=policy: Forkpoint(question_policy=policy, question_limit=budget if native_limit else 10)
                elif name == "H5":
                    runnable[name] = lambda: Forkpoint(question_policy="hybrid")
                elif name in {"C5", "H5-C"}:
                    runnable[name] = lambda: Forkpoint(question_policy="coverage")
                else:
                    runnable[name] = Forkpoint
            for profile in PROFILES:
                if profile.interpretation and not any(profile.interpretation in atom.outcomes for atom in family.atoms):
                    continue
                for name, engine in runnable.items():
                    created = []

                    def capture():
                        system = engine()
                        created.append(system)
                        return system

                    row = _replay(capture, family, profile, budget,
                                  diagnostics=trace_decisions and name in {"H5", "C5", "H5-C", "B6", "F6"},
                                  answerer=answerer)
                    bad, abstentions = diagnostics(row)
                    row.update(policy=name, false_transition_contradictions=bad,
                               unresolved_transition_answers=abstentions)
                    if name in {"H5", "C5", "H5-C", "B6", "F6"}:
                        row["strategy_records"] = created[0].strategy_replay()
                    results.append(row)
    return results, audited, bank_costs


def aggregate(rows):
    totals = summary(rows)
    totals["false_transition_contradictions"] = sum(row["false_transition_contradictions"] for row in rows)
    totals["unresolved_transition_answers"] = sum(row["unresolved_transition_answers"] for row in rows)
    totals["stages"] = dict(Counter(turn["stage"] for row in rows for turn in row["turns"]))
    totals["observations_per_question"] = (totals["observations"] / totals["questions"]
                                           if totals["questions"] else None)
    totals["median_preparation_seconds"] = median(row["start_seconds"] for row in rows) if rows else None
    return totals


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--policies", nargs="+", choices=("A4", "F0", "F1", "H5", "C5", "H5-C", "B6", "F6"), required=True)
    parser.add_argument("--budgets", nargs="+", type=int, choices=BUDGETS, default=BUDGETS)
    partitions = parser.add_mutually_exclusive_group()
    partitions.add_argument("--sealed", action="store_true")
    partitions.add_argument("--directive06-holdout", action="store_true")
    parser.add_argument("--trace-decisions", action="store_true", help="record per-turn engineering decisions")
    parser.add_argument("--native-limit", action="store_true", help="also enforce the assessment cap in B6 and F6")
    args = parser.parse_args()
    families = DEVELOPMENT + VALIDATION
    if args.sealed:
        from .directive05_sealed_cases import SEALED
        families = SEALED
    answerer = _answer
    if args.directive06_holdout:
        from .directive06_holdout import SEALED, answerer
        families = SEALED
    engine = args.engine.resolve()
    sys.path.insert(0, str(engine))
    from forkpoint import Forkpoint
    from forkpoint.repository import Source
    from forkpoint.stateful import stateful_witnesses

    rows, audit, bank_costs = evaluate(
        Forkpoint, families, lambda family: build_bank(family, Source, stateful_witnesses),
        args.policies, args.budgets, trace_decisions=args.trace_decisions, answerer=answerer,
        native_limit=args.native_limit,
    )
    revision = subprocess.check_output(["git", "-C", engine, "rev-parse", "HEAD"], text=True).strip()
    stable = [{key: value for key, value in row.items() if key != "start_seconds"} for row in rows]
    report = {
        "revision": revision,
        "source_clean": not subprocess.check_output(["git", "-C", engine, "status", "--porcelain", "--", "forkpoint"]),
        "partition": "directive06-held-out" if args.directive06_holdout else "sealed" if args.sealed else "opened",
        "native_limit": args.native_limit,
        "audit": audit,
        "shared_bank_setup_seconds": bank_costs,
        "summary": {f"{budget}:{policy}": aggregate([row for row in rows if row["policy"] == policy
                                                    and row["question_budget"] == budget])
                    for budget in args.budgets for policy in args.policies},
        "stable_sha256": hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest(),
        "trials": rows,
        "limits": ["Synthetic transitions only. Outside-scope questions count against the cap.",
                   "F0 and F1 know the common validated witness bank and opening before responses.",
                   "C5 and H5-C name the same production-compatible coverage controller.",
                   "Shared bank setup is timed separately, before candidate preparation.",
                   "Technique comparisons do not establish human interview quality or attribution."],
    }
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(json.dumps(report["summary"]))


if __name__ == "__main__":
    main()
