"""Deterministic policy over evidence-gated interview questions."""

from dataclasses import dataclass
from typing import Literal


Policy = Literal["legacy", "hybrid", "coverage", "budget", "fixed"]
Strategy = Literal["structured_coverage", "adaptive_discrimination", "counterfactual_verification", "clarification"]
POLICY_VERSION = "selective-1"


@dataclass(frozen=True)
class QuestionOption:
    identifier: str
    strategy: Strategy
    concept: str
    new_concept: bool
    uncovered_area: bool
    grounded: bool
    known_pairs: int = 0
    targeted_pairs: int = 0
    events: int = 0
    work: int = 0
    order: int = 0
    verifiable: bool = False

    @property
    def rank(self):
        return (
            -int(self.targeted_pairs > 0),
            -int(self.new_concept and self.verifiable),
            -int(self.new_concept),
            -int(self.uncovered_area),
            -int(self.strategy == "counterfactual_verification"),
            -self.known_pairs,
            self.events,
            self.work,
            self.order,
            self.identifier,
        )


@dataclass(frozen=True)
class EvidenceBudgetState:
    actual_questions_asked: int
    remaining_questions: int
    unresolved_material_obligations: tuple[str, ...]
    eligible_validated_questions: tuple[str, ...]
    covered_concepts: tuple[str, ...]
    independent_evidence_groups: tuple[str, ...]
    recent_strategy_outcomes: tuple[tuple[Strategy, str], ...]
    consecutive_no_progress_turns: int
    unresolved_assumptions: tuple[str, ...]
    reserved_coverage_opportunities: tuple[str, ...]
    stopping_reason: str | None


@dataclass(frozen=True)
class StrategyDecision:
    session_id: str
    turn_number: int
    remaining_budget: int
    available_question_ids: tuple[str, ...]
    eligible_strategy_ids: tuple[Strategy, ...]
    unresolved_obligation_ids: tuple[str, ...]
    independent_evidence_groups: tuple[str, ...]
    estimated_coverage_gain: int
    known_pair_separations: int
    estimated_opportunity_cost: int
    selected_strategy: Strategy | None
    selected_question_id: str | None
    rejected_alternatives: tuple[tuple[str, str], ...]
    decision_reason: str
    policy_version: str = POLICY_VERSION
    evidence_budget: EvidenceBudgetState | None = None


def choose_strategy(options, *, policy, session, turn, budget, obligations, groups, reserve, stalled_concept=None):
    available = tuple(options)
    eligible = {}
    rejected = {}
    transition_available = any(
        option.grounded and option.new_concept and option.known_pairs
        and (budget > reserve or option.uncovered_area)
        for option in available
    )
    for option in available:
        if budget <= 0:
            reason = "actual-question budget exhausted"
        elif not option.grounded:
            reason = "required source or proof evidence is unavailable"
        elif budget <= reserve and not option.uncovered_area:
            reason = "remaining slots reserved for uncovered areas"
        elif (policy == "budget" and stalled_concept and transition_available
              and option.strategy == "counterfactual_verification"):
            reason = "validated transition takes priority after two counterfactual turns without new evidence"
        elif policy == "coverage" and option.strategy in {"adaptive_discrimination", "clarification"}:
            reason = "experimental follow-ups disabled by this policy"
        elif option.strategy == "adaptive_discrimination" and not option.known_pairs:
            reason = "no validated separation remains"
        elif (option.strategy == "adaptive_discrimination" and not option.new_concept
              and not option.targeted_pairs):
            reason = "repeats an evidence group without a candidate-supported disagreement"
        else:
            eligible[option.identifier] = option
            continue
        rejected[option.identifier] = reason

    if turn == 1:
        key = lambda value: (value.order, value.identifier)
    elif policy == "fixed":
        key = lambda value: (-int(value.known_pairs > 0), -int(value.new_concept),
                             -value.known_pairs, value.events, value.work, value.order,
                             value.identifier)
    elif policy == "coverage":
        key = lambda value: (-int(value.new_concept and value.verifiable),
                             -int(value.new_concept), -int(value.verifiable), -value.known_pairs,
                             -int(value.uncovered_area), value.events, value.work, value.order,
                             value.identifier)
    elif policy == "budget" and stalled_concept:
        key = lambda value: (-int(value.concept == stalled_concept and value.known_pairs > 0),
                             value.rank)
    else:
        key = lambda value: value.rank

    selected = min(eligible.values(), key=key, default=None)
    if selected:
        reason = ("A validated probe targets a candidate-supported disagreement."
                  if selected.targeted_pairs else {
                      "structured_coverage": "A source-grounded question broadens or corroborates coverage.",
                      "adaptive_discrimination": "A validated probe separates live interpretations on a new concept.",
                      "counterfactual_verification": "A bounded requirement change adds design evidence.",
                      "clarification": "The earlier answer left a material state interpretation ambiguous.",
                  }[selected.strategy])
        for identifier, option in eligible.items():
            if identifier != selected.identifier:
                rejected[identifier] = ("another question adds coverage without repeating this concept"
                                        if selected.new_concept and not option.new_concept
                                        else "lower bounded priority at the current interview state")
    else:
        reason = "No eligible question remains within the current evidence and question budget."

    broader = any(option.new_concept for option in eligible.values())
    return StrategyDecision(
        session, turn, budget, tuple(item.identifier for item in available),
        tuple(sorted({item.strategy for item in eligible.values()})),
        tuple(obligations), tuple(groups),
        int(selected.new_concept) if selected else 0,
        selected.known_pairs if selected else 0,
        int(broader and selected is not None and not selected.new_concept),
        selected.strategy if selected else None,
        selected.identifier if selected else None,
        tuple(sorted(rejected.items())), reason,
    )
