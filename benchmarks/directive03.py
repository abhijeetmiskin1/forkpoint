"""Compare witness-selection policies against independent finite transition tables."""

import argparse
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from itertools import combinations, product
import json
from pathlib import Path
import platform
import resource
from statistics import median
import subprocess
import sys
from time import perf_counter

from .directive03_cases import DEVELOPMENT, GUARDS, REFERENCE, RESET, VALIDATION


POLICIES = ("B0", "B2", "B3", "B4", "B4-target", "P1", "P2", "P2-no-updates")
BUDGETS = (2, 4, 10)
DEPTH = 6
NO_VALUE = object()


def key(value):
    return type(value).__name__, value


@dataclass(frozen=True)
class Profile:
    name: str
    interpretation: str | None = None
    ambiguity: bool = False
    irrelevant: bool = False
    partial: bool = False
    partial_knowledge: bool = False
    hypothetical: bool = False


PROFILES = (
    Profile("knowledgeable"),
    Profile("specific reset misconception", RESET),
    Profile("specific initial-guard misconception", GUARDS),
    Profile("ambiguous", ambiguity=True),
    Profile("alternative implementation reasoning", RESET, hypothetical=True),
    Profile("irrelevant", irrelevant=True),
    Profile("partially knowledgeable", partial_knowledge=True),
    Profile("partial contribution", partial=True),
)


@dataclass(frozen=True)
class Probe:
    atom: object
    events: tuple
    finals: tuple
    witness: object
    kind: str

    @property
    def identity(self):
        return self.atom.function, tuple(key(event) for event in self.events)

    @property
    def pairs(self):
        return frozenset((self.atom.function, left[0], right[0])
                         for left, right in combinations(self.finals, 2)
                         if key(left[1]) != key(right[1]))

    @property
    def cost(self):
        return len(self.events), self.witness.search.evaluated_steps, self.identity


def exhaustive_minima(atom, depth):
    minima = {}
    missing = {name for name in atom.outcomes if name != REFERENCE}
    if not missing:
        return minima
    for length in range(1, depth + 1):
        for sequence in product(atom.alphabet, repeat=length):
            reference = key(atom.trace(REFERENCE, sequence)[-1])
            for name in tuple(sorted(missing)):
                if key(atom.trace(name, sequence)[-1]) != reference:
                    minima[name] = length
                    missing.remove(name)
            if not missing:
                return minima
    return minima


def build_bank(family, Source, stateful_witnesses):
    probes = {}
    audits = []
    for atom in family.atoms:
        revision = sha256(atom.source.encode()).hexdigest()
        found = stateful_witnesses(Source(family.name, atom.path, atom.source), revision)
        minima = exhaustive_minima(atom, DEPTH)
        for witness in found:
            model = witness.hypothesis.name
            expected = atom.trace(REFERENCE, witness.events) if REFERENCE in atom.outcomes else ()
            alternative = atom.trace(model, witness.events) if model in atom.outcomes else ()
            source = witness.evidence
            agrees = (
                witness.oracle.status == "validated" and model in minima
                and len(witness.events) == minima[model]
                and key(witness.initial) == key(atom.initial)
                and tuple(map(key, witness.reference_trace)) == tuple(map(key, expected))
                and tuple(map(key, witness.alternative_trace)) == tuple(map(key, alternative))
                and 1 <= source["start_line"] <= source["end_line"] <= len(atom.source.splitlines())
                and source["path"] == atom.path and source["repo"] == family.name
            )
            audits.append({"atom": atom.function, "rival": model, "events": witness.events,
                           "oracle_matches_shortest": agrees, "search_steps": witness.search.evaluated_steps,
                           "expected_trace": expected, "rival_trace": alternative})
            if not agrees:
                continue
            finals = tuple((name, atom.trace(name, witness.events)[-1])
                           for name in sorted(atom.outcomes))
            probe = Probe(atom, witness.events, finals, witness, "sequence")
            probes.setdefault((probe.identity, model), probe)
            singleton = witness.events[-1:]
            # The engine independently replays this exact input from the declared initial state.
            if (witness.isolated_oracle.status == "validated"
                    and key(witness.isolated_expected) == key(atom.trace(REFERENCE, singleton)[-1])):
                contrast = Probe(atom, singleton, tuple(
                    (name, atom.trace(name, singleton)[-1]) for name in sorted(atom.outcomes)),
                    witness, "contrast")
                probes.setdefault((contrast.identity, "contrast"), contrast)
        missing = set(minima) - {witness.hypothesis.name for witness in found}
        for rival in sorted(missing):
            audits.append({"atom": atom.function, "rival": rival, "events": None,
                           "oracle_matches_shortest": False, "reason": "missing supported witness"})
    return tuple(probes.values()), audits


def policy_openers(family, bank):
    """Create paired scenarios from source order before any response is generated."""
    openers = []
    for atom in family.atoms:
        rivals = {}
        for probe in bank:
            if probe.atom is atom and probe.kind == "sequence":
                rivals.setdefault(probe.witness.hypothesis.name, probe)
        openers.extend(rivals[name] for name in sorted(rivals))
    return openers


def opening_answer(profile, opening):
    if profile.irrelevant:
        return "I worked on the project website."
    if profile.hypothetical:
        return "It would reset to the initial state if we rewrote this rule."
    if profile.partial_knowledge:
        return "I am not sure."
    if profile.ambiguity:
        if opening.witness.hypothesis.name == GUARDS:
            return "Either the current state or the initial state."
        return "Either it keeps the current state or it resets to the initial state."
    if profile.interpretation == RESET:
        return "It resets to the initial state."
    if profile.interpretation == GUARDS:
        return "It uses the initial state in the checks."
    if opening.witness.hypothesis.name == GUARDS:
        return "It uses the current state in the checks."
    return "It keeps the current state."


def response(profile, opening, probe):
    truth = dict(probe.finals)
    expected = truth[REFERENCE]
    if profile.irrelevant or profile.partial and probe.atom is not opening.atom:
        return "That part was outside my contribution."
    if profile.partial_knowledge and probe.kind == "sequence" and probe.atom is opening.atom:
        return "I cannot follow how the earlier event affects the next call."
    if profile.ambiguity:
        differing = next((value for _, value in probe.finals if key(value) != key(expected)), NO_VALUE)
        return (f"Either {expected!r} or {differing!r}." if differing is not NO_VALUE
                else "I am not sure.")
    if profile.hypothetical and probe.atom is opening.atom:
        return f"It would be {truth.get(RESET, expected)!r} if we applied my proposed change."
    model = profile.interpretation if probe.atom is opening.atom else None
    return repr(truth.get(model, expected))


def _unique_bank(bank):
    unique = {}
    for probe in sorted(bank, key=lambda p: (p.cost, p.witness.hypothesis.name)):
        unique.setdefault(probe.identity, probe)
    return tuple(unique.values())


def optimize_static(bank, slots, opening, *, target_first=False):
    """Exact nonadaptive prefix optimization using common bank labels without seeing answers."""
    candidates = _unique_bank(bank)
    length = min(slots, len(candidates))
    if length == 0:
        return ()
    opening_pair = (opening.atom.function, *sorted((REFERENCE, opening.witness.hypothesis.name)))
    # At most four functions and two supported rivals per function in this benchmark.
    # Dynamic programming avoids factorial permutation enumeration.
    from functools import lru_cache

    @lru_cache(maxsize=None)
    def best(mask, left):
        if left == 0:
            return 0, (0, 0, 0), (), ()
        covered_pairs = frozenset(pair for index, probe in enumerate(candidates) if mask & (1 << index)
                                  for pair in probe.pairs)
        covered_atoms = {probe.atom.function for index, probe in enumerate(candidates) if mask & (1 << index)}
        rank = None
        for index, probe in enumerate(candidates):
            if mask & (1 << index):
                continue
            new_pairs = probe.pairs - covered_pairs
            novel = int(probe.atom.function not in covered_atoms)
            local = (-len(new_pairs), -novel, len(probe.events))
            _, aggregate, suffix, order = best(mask | (1 << index), left - 1)
            aggregate = tuple(a + b for a, b in zip(aggregate, local))
            prefix = (-int(opening_pair in new_pairs), *local, probe.cost)
            first = prefix[0] if target_first and mask == 0 else 0
            choice = (first, aggregate, (prefix,) + suffix, (index,) + order)
            if rank is None or choice < rank:
                rank = choice
        return rank

    return tuple(candidates[index] for index in best(0, length)[3])


def pick(policy, remaining, opening, claim, bank, seen, observed_atoms, frontier, metadata, previous, static):
    available = [probe for probe in bank if probe.identity not in seen]
    if not available:
        return None, "common validated bank exhausted"
    if policy == "B0":
        candidates = sorted((probe for probe in available if probe.kind == "contrast"),
                            key=lambda probe: probe.identity)
        return ((candidates[0], "source-order singleton") if candidates
                else (None, "source-order boundary bank exhausted"))
    if policy == "B3":
        best = min(available, key=lambda probe: (probe.kind != "sequence", *probe.cost))
        return best, "shortest fixed witness order"
    if policy in {"B4", "B4-target"}:
        return next((probe for probe in static if probe.identity not in seen), None), "optimized static prefix"
    if policy == "B2":
        best = min(available, key=lambda probe: (probe.atom.function in observed_atoms, not probe.pairs,
                                                  probe.cost))
        return best, "adapt to concept coverage only"
    if policy == "P1":
        matching = [probe for probe in available if probe.witness.identifier == opening.witness.identifier]
        retain = claim is not None and claim.interpretations == ("retain",)
        alternate = claim is not None and bool(claim.interpretations) and not retain
        # This reproduces the D02 policy/sequence/singleton priority in this reduced question bank.
        desired = ("contrast" if not previous and retain or previous and previous.kind == "sequence"
                   else "sequence")
        targeted = next((probe for probe in matching if probe.kind == desired), None)
        if targeted and (retain or alternate or previous):
            return targeted, "Directive 02 scoped follow-up rule"
        best = min(available, key=lambda probe: (probe.kind != "sequence", probe.atom.function, probe.cost))
        return best, "Directive 02 stable bank fallback"
    by_id = {probe.witness.identifier: probe for probe in available if probe.kind == "sequence"}
    decision = frontier.choose(remaining=remaining, eligible_ids=by_id,
                               covered_concepts=observed_atoms, metadata=metadata)
    return by_id.get(decision.witness.identifier) if decision.witness else None, decision.reason


def run_trial(family, opening, profile, policy, budget, bank, Frontier, Metadata, extraction):
    if not bank:
        return {"family": family.name, "partition": family.partition, "profile": profile.name,
                "opener": None, "policy": policy, "budget": budget, "actual_questions": 0,
                "stopped": "no independently supported transition", "turns": [],
                "known_pairs_tested": 0, "independent_concepts": 0, "matching_concepts": 0,
                "meaningful_contradictions": 0, "incorrect_contradictions": 0,
                "unresolved_responses": 0, "target_isolation_question": None,
                "witness_lengths": [], "has_target_misconception": False}
    frontier = Frontier(probe.witness for probe in bank if probe.kind == "sequence")
    metadata = {probe.witness.identifier: Metadata(probe.atom.function)
                for probe in bank if probe.kind == "sequence"}
    opinion = opening_answer(profile, opening)
    claim = extraction.state_policy(opinion, opening.atom.function,
                                   initial_guard=opening.witness.hypothesis.name == GUARDS)
    if claim and policy == "P2":
        frontier.observe_policy(opening.witness, claim.interpretations, answer=opinion,
                                quote=claim.quote, turn=1)
    static = (optimize_static(bank, budget - 1, opening, target_first=policy == "B4-target")
              if policy in {"B4", "B4-target"} else ())
    observed_atoms = set()
    pairs = set()
    matching_concepts = set()
    first_detected = None
    true_contradictions = 0
    false_contradictions = 0
    unresolved = 0
    seen = set()
    turns = [{"kind": "shared_policy_opening", "fact": opening.witness.hypothesis.name,
              "atom": opening.atom.function, "answer": opinion,
              "interpretations": claim.interpretations if claim else ()}]
    previous = None
    state_after_opening = frontier.snapshot(remaining=budget - 1) if policy == "P2" else None
    reason = "actual-question budget exhausted"
    for turn in range(2, budget + 1):
        selected, why = pick(policy, budget - turn + 1, opening, claim, bank, seen,
                             observed_atoms, frontier, metadata, previous, static)
        if selected is None:
            reason = why
            break
        seen.add(selected.identity)
        previous = selected
        pairs.update(selected.pairs)
        answer = response(profile, opening, selected)
        facts = dict(selected.finals)
        expected = facts[REFERENCE]
        rival = facts[selected.witness.hypothesis.name]
        observed = extraction.outcome(answer, selected.atom.function, expected, rival, sequence=True)
        interpretations = observed.interpretations if observed else ()
        known_value = bool(observed and len(interpretations) == 1)
        verdict = ("matching" if known_value and key(interpretations[0]) == key(expected)
                   else "contradicted" if known_value else "unresolved")
        contested = (profile.interpretation and not profile.hypothetical
                     and selected.atom is opening.atom
                     and profile.interpretation in facts and key(facts[profile.interpretation]) != key(expected))
        if verdict == "matching":
            observed_atoms.add(selected.atom.function)
            matching_concepts.add(selected.atom.function)
        elif verdict == "contradicted":
            observed_atoms.add(selected.atom.function)
            if contested and key(interpretations[0]) == key(facts[profile.interpretation]):
                true_contradictions += 1
                if first_detected is None:
                    first_detected = turn
            else:
                false_contradictions += 1
        else:
            unresolved += 1
        if observed and policy == "P2" and selected.kind == "sequence":
            frontier.observe_outcome(selected.witness, interpretations, answer=answer,
                                     quote=observed.quote, turn=turn)
        turns.append({"kind": selected.kind, "atom": selected.atom.function, "events": selected.events,
                      "independent_predictions": facts, "answer": answer, "verdict": verdict,
                      "known_pairs": len(selected.pairs), "reason": why})
    return {"family": family.name, "partition": family.partition, "profile": profile.name,
            "opener": f"{opening.atom.function}:{opening.witness.hypothesis.name}",
            "policy": policy, "budget": budget, "actual_questions": len(turns), "stopped": reason,
            "turns": turns, "known_pairs_tested": len(pairs), "independent_concepts": len(observed_atoms),
            "matching_concepts": len(matching_concepts), "meaningful_contradictions": true_contradictions,
            "incorrect_contradictions": false_contradictions, "unresolved_responses": unresolved,
            "target_isolation_question": first_detected,
            "has_target_misconception": bool(profile.interpretation and not profile.hypothetical),
            "witness_lengths": [len(turn["events"]) for turn in turns[1:]],
            "frontier_after_opening": state_after_opening}


def summarize(results):
    aggregates = {}
    for budget in BUDGETS:
        for policy in POLICIES:
            rows = [row for row in results if row["budget"] == budget and row["policy"] == policy]
            targets = [row for row in rows if row["has_target_misconception"]]
            lengths = [length for row in rows for length in row["witness_lengths"]]
            turn_total = sum(row["actual_questions"] for row in rows)
            experiments = sum(len(row["witness_lengths"]) for row in rows)
            evidence_total = sum(row["independent_concepts"] for row in rows)
            aggregates[f"{budget}:{policy}"] = {
                "profiles": len(rows), "actual_questions": turn_total,
                "independent_concepts": evidence_total,
                "independent_concepts_per_question": evidence_total / turn_total if turn_total else None,
                "matching_concepts": sum(row["matching_concepts"] for row in rows),
                "unique_pair_probes": sum(row["known_pairs_tested"] for row in rows),
                "misconceptions_isolated": sum(row["target_isolation_question"] is not None for row in targets),
                "target_misconceptions": len(targets),
                "incorrect_contradictions": sum(row["incorrect_contradictions"] for row in rows),
                "meaningful_contradictions": sum(row["meaningful_contradictions"] for row in rows),
                "unresolved_responses": sum(row["unresolved_responses"] for row in rows),
                "experiment_responses": experiments,
                "median_scenario_length": median(lengths) if lengths else None,
            }
    return aggregates


def paired(results):
    pairs = {}
    for budget in BUDGETS:
        subset = {(row["family"], row["opener"], row["profile"], row["policy"]): row for row in results
                   if row["budget"] == budget and row["has_target_misconception"]}
        ids = sorted({(family, opener, profile) for family, opener, profile, _ in subset})
        for control in ("B2", "B3", "B4", "B4-target", "P1", "P2-no-updates"):
            count = Counter()
            cases = []
            for family, opener, profile in ids:
                a = subset[family, opener, profile, "P2"]["target_isolation_question"]
                b = subset[family, opener, profile, control]["target_isolation_question"]
                # A test that never exposes the misconception is worse than any exposure in budget.
                left, right = a or budget + 1, b or budget + 1
                comparison = "wins" if left < right else "losses" if left > right else "ties"
                count[comparison] += 1
                cases.append({"family": family, "opener": opener, "profile": profile, "P2": a, "control": b})
            pairs[f"{budget}:P2-vs-{control}"] = {
                "denominator": len(ids), "wins": count["wins"], "ties": count["ties"],
                "losses": count["losses"], "cases": cases,
            }
    return pairs


def evaluate(families, engine=None):
    if engine is not None:
        sys.path.insert(0, str(engine))
    from forkpoint import claims
    from forkpoint.frontier import ExperimentMetadata, HypothesisFrontier
    from forkpoint.repository import Source
    from forkpoint.stateful import stateful_witnesses

    results = []
    audits = []
    elapsed = {}
    for family in families:
        began = perf_counter()
        bank, family_audits = build_bank(family, Source, stateful_witnesses)
        elapsed[family.name] = perf_counter() - began
        audits.append({"family": family.name, "partition": family.partition,
                       "fixture_sha256": sha256("".join(atom.source for atom in family.atoms).encode()).hexdigest(),
                       "distinct_scenarios": len(_unique_bank(bank)), "witnesses": family_audits,
                       "unsupported_abstained": not bank if all(not atom.outcomes for atom in family.atoms) else None})
        for opening in policy_openers(family, bank) or (None,):
            profiles = (tuple(profile for profile in PROFILES if profile.interpretation is None
                              or profile.interpretation == opening.witness.hypothesis.name)
                        if opening else (Profile("unsupported"),))
            for budget, profile, policy in product(BUDGETS, profiles, POLICIES):
                started = perf_counter()
                result = run_trial(family, opening, profile, policy, budget, bank,
                                   HypothesisFrontier, ExperimentMetadata, claims)
                results.append({**result, "trial_milliseconds": (perf_counter() - started) * 1000})
    observed_witnesses = [witness for row in audits for witness in row["witnesses"] if witness["events"]]
    expected_witnesses = [witness for row in audits for witness in row["witnesses"]]
    stable_trials = [{key: item for key, item in row.items() if key != "trial_milliseconds"}
                     for row in results]
    stable_digest = sha256(json.dumps(stable_trials, sort_keys=True).encode()).hexdigest()
    return {"hardware": platform.platform(), "python": platform.python_version(), "question_budgets": BUDGETS,
            "audit": audits, "bank_setup_seconds": elapsed, "summary": summarize(results),
            "stable_trial_sha256": stable_digest,
            "per_partition": {partition: summarize([row for row in results if row["partition"] == partition])
                              for partition in sorted({family.partition for family in families})},
            "per_family": {family.name: summarize([row for row in results if row["family"] == family.name])
                           for family in families},
            "witness_precision": {"valid": sum(w["oracle_matches_shortest"] for w in observed_witnesses),
                                  "emitted": len(observed_witnesses)},
            "witness_coverage": {"valid": sum(w["oracle_matches_shortest"] for w in expected_witnesses),
                                 "independently_labeled_or_emitted_pairs": len(expected_witnesses)},
            "process_rss": {"value": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                            "unit": "bytes" if sys.platform == "darwin" else "KiB"},
            "paired_misconception_isolation": paired(results), "trials": results,
            "limitations": [
                "The shared first policy question is counted. Cases are stratified by each source-derived opener before any answer is generated, so this does not evaluate opening-question selection.",
                "B0 uses independently replayed source-order singleton probes. B3 fixes shortest available witnesses. B4 exactly optimizes static pair and concept coverage, prioritizing earlier opening-pair coverage among equally good static sets.",
                "B4-target makes first-question discrimination of the shared opener the primary objective. It never reads answers and protects against a weak fixed ordering.",
                "P1 replays the Directive 02 scoped follow-up rule in this reduced bank. This selector experiment is separate from live harness quality.",
                "P2 calls the real Frontier. P2-no-updates disables candidate observation updates but uses the same selector and budget.",
                "An isolated misconception means the exact response distinguishes the misconception from the reference. It does not show that the responder then corrected it.",
                "The tables describe synthetic response policies. No human assessment or ownership validity is measured.",
                "B1 requires a measured local model and is omitted. Counterfactual and live interview ablations are outside this reduced experiment.",
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--engine", type=Path, help="runtime source tree to evaluate")
    parser.add_argument("--sealed", action="store_true")
    args = parser.parse_args()
    if args.sealed:
        from .directive03_sealed_cases import SEALED
        families = SEALED
    else:
        families = DEVELOPMENT + VALIDATION
    engine = args.engine.resolve() if args.engine else Path(__file__).resolve().parents[1]
    result = evaluate(families, engine)
    revision = subprocess.run(["git", "-C", str(engine), "rev-parse", "HEAD"], capture_output=True, text=True)
    changed = subprocess.run(["git", "-C", str(engine), "status", "--porcelain", "--", "forkpoint"],
                             capture_output=True, text=True)
    result["engine_revision"] = revision.stdout.strip() if revision.returncode == 0 else None
    result["engine_source_dirty"] = bool(changed.stdout.strip()) if changed.returncode == 0 else None
    with args.out.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2, sort_keys=True)
        stream.write("\n")
    invalid = any(not witness["oracle_matches_shortest"] for row in result["audit"]
                  for witness in row["witnesses"])
    invalid |= any(row["unsupported_abstained"] is False for row in result["audit"])
    invalid |= any(row["incorrect_contradictions"] or row["actual_questions"] > row["budget"]
                   for row in result["trials"])
    print(args.out)
    return int(invalid)


if __name__ == "__main__":
    raise SystemExit(main())
