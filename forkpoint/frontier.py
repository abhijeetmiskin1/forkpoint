"""Session-local candidate hypotheses and selection of independently validated probes."""

from collections import Counter
from dataclasses import dataclass
from itertools import combinations
import math
from typing import Iterable, Mapping

from .semantics import UNKNOWN, Hypothesis, Observation, Scalar, advance, key
from .stateful import StatefulWitness


REFERENCE = Hypothesis.RETAIN_STATE
POLICIES = {
    "retain": REFERENCE,
    "reset": Hypothesis.RESET_ON_FALLTHROUGH,
    "initial_guards": Hypothesis.INITIAL_STATE_GUARDS,
}


def _typed_values(values: Iterable[Scalar]) -> tuple[Scalar, ...]:
    by_key = {}
    for value in values:
        if type(value) not in (bool, int, str, type(None)):
            return ()
        by_key.setdefault(key(value), value)
    return tuple(by_key.values())


@dataclass(frozen=True)
class ExperimentMetadata:
    concept: str
    requirements: tuple[str, ...] = ()


@dataclass(frozen=True)
class Prediction:
    model: Hypothesis
    value: Observation

    def snapshot(self):
        if self.value is UNKNOWN:
            return {"model": self.model.name, "status": "unknown"}
        return {"model": self.model.name, "status": "known",
                "value": self.value, "value_type": type(self.value).__name__}


def known_separations(
    predictions: tuple[Prediction, ...], active: Iterable[Hypothesis],
) -> tuple[tuple[Hypothesis, Hypothesis], ...]:
    active = set(active)
    known = tuple(item for item in predictions if item.model in active and item.value is not UNKNOWN)
    return tuple((left.model, right.model) for left, right in combinations(known, 2)
                 if key(left.value) != key(right.value))


def expected_information_gain(
    predictions: tuple[Prediction, ...], active: Iterable[Hypothesis],
) -> float:
    """Exact Shannon entropy reduction (bits) over active hypotheses with known predictions."""
    active_set = set(active)
    buckets = Counter(
        key(item.value) for item in predictions
        if item.model in active_set and item.value is not UNKNOWN
    )
    total = sum(buckets.values())
    if total <= 1 or len(buckets) <= 1:
        return 0.0
    entropy = -sum((count / total) * math.log2(count / total) for count in buckets.values())
    return round(entropy, 6)


@dataclass(frozen=True)
class DiscriminationRow:
    witness: StatefulWitness
    predictions: tuple[Prediction, ...]

    @property
    def scenario_key(self):
        return (self.witness.atom_id, key(self.witness.initial),
                tuple(map(key, self.witness.events)))

    def snapshot(self, active):
        return {
            "witness_id": self.witness.identifier,
            "initial": self.witness.initial,
            "events": list(self.witness.events),
            "oracle_status": self.witness.oracle.status,
            "predictions": [item.snapshot() for item in self.predictions],
            "separated_active_pairs": [[left.name, right.name]
                                       for left, right in known_separations(self.predictions, active)],
            "information_gain_bits": expected_information_gain(self.predictions, active),
            "cost": {"events": len(self.witness.events),
                     "search_steps": self.witness.search.evaluated_steps,
                     "visited_pairs": self.witness.search.visited_pairs},
        }


@dataclass(frozen=True)
class FrontierObservation:
    turn: int
    exact_quote: str
    kind: str
    witness_id: str
    interpretations: tuple[Scalar, ...]
    supports: tuple[Hypothesis, ...]
    excludes: tuple[Hypothesis, ...]
    reference_status: str

    def snapshot(self):
        return {
            "turn": self.turn,
            "quote": self.exact_quote,
            "kind": self.kind,
            "witness_id": self.witness_id,
            "interpretations": list(self.interpretations),
            "candidate_model_support": [model.name for model in self.supports],
            "candidate_model_exclusion": [model.name for model in self.excludes],
            "reference_status": self.reference_status,
        }


@dataclass(frozen=True)
class AtomStatus:
    active: tuple[Hypothesis, ...]
    eliminated: tuple[Hypothesis, ...]
    ambiguous: tuple[Hypothesis, ...]
    candidate_supported: tuple[Hypothesis, ...]
    verified_sequences: int


@dataclass(frozen=True)
class RankedExperiment:
    row: DiscriminationRow
    known_pairs: int
    targeted_pairs: int
    independent_gain: bool
    new_concept: bool
    new_requirements: int

    @property
    def priority(self):
        witness = self.row.witness
        return (-self.targeted_pairs, -self.known_pairs, -self.new_requirements,
                -int(self.independent_gain), -int(self.new_concept),
                len(witness.events), witness.search.evaluated_steps, witness.identifier)


@dataclass(frozen=True)
class SelectionDecision:
    witness: StatefulWitness | None
    reason: str
    rejections: tuple[tuple[str, str], ...] = ()
    discrimination: DiscriminationRow | None = None
    ranked: tuple[RankedExperiment, ...] = ()


def _predict(witness: StatefulWitness, model: Hypothesis) -> Observation:
    result = witness.initial
    for event in witness.events:
        result = advance(witness.atom, result, event, model)
        if result is UNKNOWN:
            break
    return result


def _models(witness):
    return (REFERENCE, *sorted((model for model in witness.atom.hypotheses if model is not REFERENCE),
                               key=lambda model: model.name))


def _validated_row(witness: StatefulWitness) -> DiscriminationRow | None:
    if (witness.oracle.status != "validated" or witness.search.status != "found"
            or not witness.events or len(witness.reference_trace) != len(witness.events)
            or len(witness.alternative_trace) != len(witness.events)
            or witness.hypothesis is REFERENCE or witness.hypothesis not in witness.atom.hypotheses):
        return None
    predictions = tuple(Prediction(model, _predict(witness, model)) for model in _models(witness))
    by_model = {prediction.model: prediction.value for prediction in predictions}
    expected, alternative = by_model[REFERENCE], by_model[witness.hypothesis]
    if (expected is UNKNOWN or alternative is UNKNOWN or key(expected) == key(alternative)
            or key(expected) != key(witness.expected) or key(alternative) != key(witness.alternative)):
        return None
    return DiscriminationRow(witness, predictions)


class HypothesisFrontier:
    """Track technical interpretations. The implementation reference stays pinned."""

    def __init__(self, witnesses: Iterable[StatefulWitness] = ()):
        self._rows: dict[str, DiscriminationRow] = {}
        self._rows_by_atom: dict[str, list[DiscriminationRow]] = {}
        self._rejected: dict[str, str] = {}
        self._observations: dict[str, list[FrontierObservation]] = {}
        self._answered: set[tuple] = set()
        for witness in witnesses:
            if witness.identifier in self._rows or witness.identifier in self._rejected:
                continue
            row = _validated_row(witness)
            if row is None:
                self._rejected[witness.identifier] = "independent validation gate failed"
                continue
            self._rows[witness.identifier] = row
            self._rows_by_atom.setdefault(witness.atom_id, []).append(row)

    @property
    def matrix(self) -> tuple[DiscriminationRow, ...]:
        return tuple(self._rows[identifier] for identifier in sorted(self._rows))

    def _scope(self, witness, answer, quote, turn, scope_valid):
        if (not scope_valid or type(turn) is not int or turn < 1 or not isinstance(answer, str)
                or not isinstance(quote, str) or not quote.strip() or quote not in answer):
            return None
        row = self._rows.get(witness.identifier)
        if row and row.witness == witness:
            return row
        return None

    def _add(self, row, observation):
        history = self._observations.setdefault(row.witness.atom_id, [])
        fingerprint = observation.turn, observation.kind, row.scenario_key
        for previous in history:
            previous_row = self._rows[previous.witness_id]
            if (previous.turn, previous.kind, previous_row.scenario_key) == fingerprint:
                return None
        history.append(observation)
        return observation

    def observe_policy(
        self, witness: StatefulWitness, interpretations: Iterable[Scalar], *,
        answer: str, quote: str, turn: int, scope_valid: bool = True,
    ) -> FrontierObservation | None:
        """Apply only the rival tested by this exact policy question."""
        row = self._scope(witness, answer, quote, turn, scope_valid)
        if row is None:
            return None
        values = _typed_values(interpretations)
        models = tuple(POLICIES.get(value) for value in values)
        if not models or any(model not in (REFERENCE, witness.hypothesis) for model in models):
            status = "unsupported"
            support = excluded = ()
        elif len(models) > 1:
            status, support, excluded = "ambiguous", models, ()
        elif models[0] is REFERENCE:
            status, support, excluded = "verified", models, (witness.hypothesis,)
        else:
            status, support, excluded = "contradicted", models, ()
        return self._add(row, FrontierObservation(
            turn, quote, "policy", witness.identifier, values, support, excluded, status,
        ))

    def observe_outcome(
        self, witness: StatefulWitness, interpretations: Iterable[Scalar], *,
        answer: str, quote: str, turn: int, scope_valid: bool = True,
    ) -> FrontierObservation | None:
        """Use the full ordered sequence, not a singleton or different initial state."""
        row = self._scope(witness, answer, quote, turn, scope_valid)
        if row is None:
            return None
        self._answered.add(row.scenario_key)
        values = _typed_values(interpretations)
        known = tuple(item for item in row.predictions if item.value is not UNKNOWN)
        given = {key(value) for value in values}
        matching = tuple(item.model for item in known if key(item.value) in given)
        if not values:
            status, support, excluded = "unsupported", (), ()
        elif len(values) > 1:
            status, support, excluded = "ambiguous", matching, ()
        else:
            status = "verified" if REFERENCE in matching else "contradicted"
            support = matching
            excluded = tuple(item.model for item in known if matching and item.model is not REFERENCE
                             and item.model not in matching)
        return self._add(row, FrontierObservation(
            turn, quote, "sequence", witness.identifier, values, support, excluded, status,
        ))

    def status(self, atom_id: str) -> AtomStatus:
        rows = self._rows_by_atom[atom_id]
        models = _models(rows[0].witness)
        affirmed = set()
        rejected = set()
        unclear = set()
        verified_sequences = set()
        for observation in self._observations.get(atom_id, ()):
            if observation.reference_status == "ambiguous":
                unclear.update(observation.supports)
                continue
            affirmed.update(observation.supports)
            rejected.update(observation.excludes)
            if observation.kind == "sequence" and observation.reference_status == "verified":
                verified_sequences.add(self._rows[observation.witness_id].scenario_key)
        # A conflicting or ambiguous answer cannot remove a technical interpretation.
        eliminated = rejected - affirmed - unclear
        ambiguous = unclear | (affirmed & rejected)
        return AtomStatus(
            tuple(model for model in models if model not in eliminated),
            tuple(model for model in models if model in eliminated),
            tuple(model for model in models if model in ambiguous),
            tuple(model for model in models if model in affirmed | unclear),
            len(verified_sequences),
        )

    def _representatives(self, atom_id, active, targeted):
        """Compress equal, completely known prediction vectors for ranking only."""
        rows = self._rows_by_atom[atom_id]
        by_signature = {}
        distinct = []
        ordered = sorted(active, key=lambda model: (model is not REFERENCE,
                                                    model not in targeted, model.name))
        for model in ordered:
            vector = tuple(next(item.value for item in row.predictions if item.model is model) for row in rows)
            if any(value is UNKNOWN for value in vector):
                distinct.append(model)
            else:
                by_signature.setdefault(tuple(map(key, vector)), model)
        return (*distinct, *by_signature.values())

    def choose(
        self, *, remaining: int, reserve: int = 0, eligible_ids: Iterable[str] | None = None,
        covered_concepts: Iterable[str] = (), covered_requirements: Iterable[str] = (),
        metadata: Mapping[str, ExperimentMetadata] | None = None,
    ) -> SelectionDecision:
        """Rank validated rows by targeted pairs, independent coverage, and bounded cost."""
        if remaining <= 0:
            return SelectionDecision(None, "actual-question budget exhausted")
        if remaining <= max(reserve, 0):
            return SelectionDecision(None, "remaining questions reserved for uncovered requirements")

        eligible = set(eligible_ids) if eligible_ids is not None else None
        concepts, requirements = set(covered_concepts), set(covered_requirements)
        metadata = metadata or {}
        statuses: dict[str, AtomStatus] = {}
        representatives: dict[str, tuple[Hypothesis, ...]] = {}
        options = []
        rejections = [(identifier, reason) for identifier, reason in self._rejected.items()
                      if eligible is None or identifier in eligible]
        for row in self.matrix:
            witness = row.witness
            if eligible is not None and witness.identifier not in eligible:
                continue
            if row.scenario_key in self._answered:
                rejections.append((witness.identifier, "full scenario already observed"))
                continue
            if witness.atom_id not in statuses:
                statuses[witness.atom_id] = self.status(witness.atom_id)
            current = statuses[witness.atom_id]
            targeted = set(current.candidate_supported) - {REFERENCE}
            if witness.atom_id not in representatives:
                representatives[witness.atom_id] = self._representatives(witness.atom_id, current.active, targeted)
            pairs = known_separations(row.predictions, representatives[witness.atom_id])
            if not pairs:
                rejections.append((witness.identifier, "no known separation among active interpretations"))
                continue
            target_count = sum(REFERENCE in pair and bool(targeted.intersection(pair)) for pair in pairs)
            relevance = metadata.get(witness.identifier, ExperimentMetadata(witness.atom_id))
            options.append(RankedExperiment(row, len(pairs), target_count,
                                            current.verified_sequences == 0,
                                            relevance.concept not in concepts,
                                            len(set(relevance.requirements) - requirements)))

        ranked = []
        seen_scenarios = set()
        for option in sorted(options, key=lambda item: item.priority):
            scenario = option.row.scenario_key
            if scenario not in seen_scenarios:
                seen_scenarios.add(scenario)
                ranked.append(option)
            else:
                rejections.append((option.row.witness.identifier, "same validated scenario already ranked"))

        if not ranked:
            return SelectionDecision(None, "no eligible experiment separates active interpretations",
                                     tuple(sorted(rejections)))
        best = ranked[0]
        reason = ("validated sequence targets a candidate-supported alternative" if best.targeted_pairs else
                  "validated sequence separates active interpretations within the question budget")
        return SelectionDecision(best.row.witness, reason, tuple(sorted(rejections)), best.row, tuple(ranked))

    def snapshot(self, *, remaining: int = 10) -> dict:
        """Engineering-only view of bounded hypotheses, observations, and predictions."""
        atoms = []
        for atom_id, unsorted_rows in sorted(self._rows_by_atom.items()):
            rows = sorted(unsorted_rows, key=lambda item: item.witness.identifier)
            witness = rows[0].witness
            status = self.status(atom_id)
            history = self._observations.get(atom_id, ())
            signatures = {}
            for model in _models(witness):
                signature = tuple(key(next(item.value for item in row.predictions if item.model is model))
                                  for row in rows)
                if all(item != key(UNKNOWN) for item in signature):
                    signatures.setdefault(signature, []).append(model.name)
            atoms.append({
                "behavior_atom_id": atom_id,
                "reference_model_id": REFERENCE.name,
                "source_revision": witness.atom.revision,
                "source": witness.evidence,
                "active_hypotheses": [model.name for model in status.active],
                "eliminated_hypotheses": [model.name for model in status.eliminated],
                "ambiguous_hypotheses": [model.name for model in status.ambiguous],
                "candidate_supported_hypotheses": [model.name for model in status.candidate_supported],
                "model_provenance": [{
                    "model": model.name,
                    "origin": "committed source" if model is REFERENCE else "code-derived alternative",
                    "candidate_turns": sorted({item.turn for item in history if model in item.supports}),
                } for model in _models(witness)],
                "verified_sequence_count": status.verified_sequences,
                "observations": [entry.snapshot() for entry in history],
                "unresolved_assumptions": list(witness.assumptions),
                "evidence_groups": [atom_id],
                "equivalent_on_known_bank_rows": [group for group in signatures.values() if len(group) > 1],
                "matrix": [row.snapshot(status.active) for row in rows],
            })
        return {
            "remaining_question_budget": max(0, remaining),
            "atoms": atoms,
            "rejected_witnesses": dict(sorted(self._rejected.items())),
        }
