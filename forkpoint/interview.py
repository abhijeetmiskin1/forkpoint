"""Official interface for repository-grounded interviews and evidence assessment."""

from dataclasses import asdict, dataclass, field, replace
import json
import os
from pathlib import Path
import re
import time

from .assessment import SkillAssessment, adaptation_requirement, rank_reports, trace_requirement
from .cache import cache_stats
from .claims import (AnswerParts, CandidateProposition, comparison_proposal, composition_reason, guard_reason,
                     outcome_with_reason, sequence_reason, state_policy)
from .contribution import ContributionScope, contribution_scope
from .counterfactual import AdaptationCheck, CounterfactualCase, counterfactual_scenarios, verify_threshold_proposal
from .evidence import EvidenceLedger, EvidenceRecord
from .frontier import REFERENCE, ExperimentMetadata, HypothesisFrontier, SelectionDecision, known_separations
from .invariants import transition_idempotence
from .language_semantics import language_witnesses
from .preparation import prepare, requirements
from .repository import read_text
from .semantics import stable_id
from .stateful import INITIAL_STATE_GUARDS, StatefulWitness, stateful_witnesses
from .strategy import EvidenceBudgetState, Policy, QuestionOption, Strategy, StrategyDecision, choose_strategy
from .witness import Witness, witnesses


QUESTION_LIMIT = 10
MAX_BEHAVIOR_PROMPTS = 24
PREPARATION_BUDGET_SECONDS = 285
RETURN_QUESTION = re.compile(r"What does `?([\w]+)\((-?\d{1,13})\)`? return\?", re.I)
STATE_QUESTION = re.compile(
    r"What state does `?([\w]+)`? return from (.+?) after (\[.+\])\?", re.I
)
PLAN = {
    "understanding": "Trace committed code and resolve credible alternative explanations.",
    "ownership": "Ask which change the candidate made and where that change appears in history.",
    "design_reasoning": "Discuss a trade-off under a changed requirement.",
    "job_fit": "Connect a relevant job requirement to a demonstrated behavior.",
}


@dataclass(frozen=True)
class Prompt:
    question: str
    reason: str
    area: str
    project: str
    evidence: tuple[dict, ...]
    witness: Witness | StatefulWitness | CounterfactualCase | None = None
    stage: str = "discussion"
    group: str = ""
    counterexample: AdaptationCheck | None = None

    def reply(self):
        return {"question": self.question, "reason": self.reason, "area": self.area,
                "project": self.project, "evidence": list(self.evidence)}


@dataclass
class Turn:
    question: str
    prompt: Prompt | None
    status: str = "unclear"
    assessment: str = ""
    evidence: tuple[dict, ...] = ()
    reasoning: EvidenceRecord | None = None
    primary_assessment: str = ""
    adaptation: AdaptationCheck | None = None
    strategy: Strategy | None = None


@dataclass
class InterviewState:
    mode: str
    turns: list[Turn] = field(default_factory=list)
    follow_up: Prompt | None = None
    compatible: dict[str, tuple[str, ...]] = field(default_factory=dict)
    selection: SelectionDecision | None = None
    contributions: list[ContributionScope] = field(default_factory=list)
    stop_reason: str | None = None
    session_id: str = ""
    strategy_decision: StrategyDecision | None = None


def _boundary_prompt(project, witness):
    group = f"{witness.source.repo}:{witness.source.path}:{witness.start}"
    return Prompt(witness.question(project.name),
                  "The boundary input separates strict and inclusive readings of the guard.",
                  "understanding", project.name, (witness.evidence,), witness, "boundary", group)


def _stateful_prompts(project, checks):
    opening = []
    experiments = []
    seen = set()
    for witness in checks:
        function = f"`{witness.function}` in `{witness.source.path}`"
        initial_guard = _initial_guard(witness)
        group = f"{witness.atom_id}:{_hypothesis_name(witness)}"
        if group in seen:
            continue
        seen.add(group)
        question = (f"In {project.name}, which state does {function} consult in a state-dependent guard "
                    "after earlier events change the state?" if initial_guard else
                    f"In {project.name}, when {function} follows a path that returns an existing state, "
                    "which state does it return?")
        opening.append(Prompt(
            question, "The answer can identify a specific transition policy to test.",
            "understanding", project.name, witness.evidence_refs, witness, "policy", group,
        ))
        experiments.append(Prompt(
            witness.question(project.name),
            "The ordered events distinguish two supported transition policies.",
            "understanding", project.name, witness.evidence_refs, witness, "sequence", group,
        ))
    return opening, experiments


def _hypothesis_name(witness):
    return witness.hypothesis.name


def _initial_guard(witness):
    return witness.hypothesis is INITIAL_STATE_GUARDS


def _question_bank(projects, deadline, *, enable_composition=False):
    opening = []
    extra = []
    areas = {area: [] for area in ("ownership", "design_reasoning", "job_fit")}
    for project in projects:
        if project.anchor is None:
            continue
        anchor = project.anchor
        path, line = anchor["path"], anchor["start_line"]
        reference = f"`{path}` near line {line} in {project.name}"
        sources = [source for source in project.sources.sources
                   if not any(part.lower().startswith("test") for part in source.path.split("/"))]
        boundaries = []
        stateful = []
        variants = []
        if project.sources.head:
            revision = project.sources.head["commit"]
            for source in sources:
                if time.monotonic() >= deadline:
                    break
                if len(stateful) < MAX_BEHAVIOR_PROMPTS:
                    stateful.extend(stateful_witnesses(source, revision))
                if len(boundaries) < MAX_BEHAVIOR_PROMPTS:
                    fragment = witnesses(source) if source.path.endswith(".py") else language_witnesses(source)
                    boundaries.extend(_boundary_prompt(project, witness) for witness in fragment)
                if len(variants) < 5 and source.path.endswith(".py") and "INITIAL_" in source.text:
                    variants.extend(counterfactual_scenarios(source, revision, max_cases=5 - len(variants)))
                if min(len(stateful), len(boundaries)) >= MAX_BEHAVIOR_PROMPTS:
                    break
        policies, experiments = _stateful_prompts(project, stateful[:MAX_BEHAVIOR_PROMPTS])
        composed = []
        if enable_composition and project.sources.head and time.monotonic() < deadline:
            from .composition import composition_witnesses

            for witness in composition_witnesses(tuple(sources), project.sources.head["commit"])[:8]:
                group = f"{witness.source.repo}:{witness.source.path}:{witness.start}:composition"
                composed.append(Prompt(
                    witness.question(project.name),
                    "The selected input separates two readings of the linked function behavior.",
                    "understanding", project.name, witness.evidence_refs, witness, "composition", group,
                ))
        initial = policies + composed + boundaries[:MAX_BEHAVIOR_PROMPTS]
        if initial:
            opening.append(initial[0])
            extra.extend(initial[1:] + experiments)
        else:
            opening.append(Prompt(
                f"What role does the code in {reference} play when the project runs?",
                "This identifies how a committed source file fits into the project.",
                "understanding", project.name, (anchor,),
            ))
        if project.sources.head:
            areas["ownership"].append(Prompt(
                f"Which of your changes to {project.name} can you point to in the Git history?",
                "A concrete change gives the interviewer a way to check the claimed contribution.",
                "ownership", project.name, (project.sources.head,), stage="contribution",
            ))
        if variants:
            extra_variants = [Prompt(
                item.question(project.name), "The changed scenario has an independently validated result.",
                "design_reasoning", project.name, item.evidence_refs, item, "counterfactual", item.identifier,
            ) for item in variants]
            areas["design_reasoning"].append(extra_variants[0])
            extra.extend(extra_variants[1:])
        else:
            areas["design_reasoning"].append(Prompt(
                f"How would you test a behavior around {reference} if an input doubled in size?",
                "A concrete behavior gives the interviewer a way to check the proposed adaptation.",
                "design_reasoning", project.name, (anchor,),
            ))
        if project.requirement_matches:
            match = project.requirement_matches[0]
            relevant = (match.evidence, {"type": "job_description", "quote": match.quote})
            areas["job_fit"].append(Prompt(
                f"How does {project.name} demonstrate this requirement: {match.requirement}",
                "The requirement has a corresponding source signal in the project.",
                "job_fit", project.name, relevant,
            ))
    prioritized = opening[:1]
    for prompts in areas.values():
        prioritized.extend(prompts[:1])
    return prioritized + opening[1:] + [prompt for prompts in areas.values()
                                        for prompt in prompts[1:]] + extra


def _distinct(items):
    unique = []
    for item in items:
        if item not in unique:
            unique.append(item)
    return tuple(unique)


def _same(left, right):
    return type(left) is type(right) and left == right


def _state_override(question, bank):
    if len(question) > 384 or not (match := STATE_QUESTION.fullmatch(question)):
        return None
    try:
        initial, events = json.loads(match[2]), json.loads(match[3])
    except (ValueError, RecursionError):
        return None
    matches = [prompt for prompt in bank if prompt.stage == "sequence"
               and prompt.witness.function == match[1] and _same(initial, prompt.witness.initial)
               and len(events) == len(prompt.witness.events)
               and all(_same(given, event) for given, event in zip(events, prompt.witness.events))]
    # Multiple hypotheses may produce the same experiment for one source atom.
    return matches[0] if len({prompt.witness.atom_id for prompt in matches}) == 1 else None


def _answer_status(proposition, expected):
    if proposition is None or len(proposition.interpretations) != 1:
        return "unclear"
    return "verified" if _same(proposition.interpretations[0], expected) else "contradicted"


def _reasoning_summary(record):
    matches = record.status == "verified"
    if record.proposition.kind == "intermediate_return":
        return ("The claimed helper return matches the validated trace." if matches else
                "The claimed helper return differs from the validated trace.")
    return ("The stated reasoning matches the validated behavior." if matches else
            "The stated reasoning differs from the validated behavior.")


def _grade(prompt, answer):
    witness = prompt.witness
    if prompt.stage == "guard":
        checked = witness.check_guard(answer.strip())
        proposition = None
        if checked is not None:
            proposition = CandidateProposition(prompt.group, "comparison", answer.strip(),
                                               (checked,), "The cited committed guard.")
        return AnswerParts(proposition), True, "the committed comparison"
    if prompt.stage == "policy":
        proposition = state_policy(answer, prompt.group, initial_guard=_initial_guard(witness))
        return AnswerParts(proposition), "retain", "the committed transition policy"
    expected, alternative = witness.expected, witness.alternative
    if prompt.stage == "contrast":
        expected, alternative = witness.isolated_expected, witness.expected
    elif prompt.stage == "counterexample":
        expected = prompt.counterexample.target.trace[-1]
        alternative = prompt.counterexample.proposal.trace[-1]
    if isinstance(witness, Witness):
        subject = "whether the branch runs" if witness.branch_only else "the return value"
    else:
        subject = "the returned state"
    return (outcome_with_reason(answer, prompt.group, expected, alternative,
                                branch=getattr(witness, "branch_only", False),
                                sequence=not isinstance(witness, Witness)),
            expected, subject)


def _grade_proposal(prompt, answer):
    case = prompt.witness
    change = case.threshold
    proposal = comparison_proposal(answer, change.variable)
    if not proposal or (proposal.comparison, proposal.boundary) == (change.new_operator, change.new_value):
        return None, None
    check = verify_threshold_proposal(case, proposal.comparison, proposal.boundary)
    interpretations = {"counterexample": (False,), "agrees_in_bounds": (True,)}
    proposition = CandidateProposition(prompt.group, "adaptation", proposal.quote,
                                       interpretations.get(check.status, ()),
                                       "The changed threshold over the stated finite event alphabet.")
    return proposition, check


def _scored_skill(turns):
    scored_atoms = set()
    for group in dict.fromkeys(turn.prompt.group for turn in turns if turn.prompt and turn.prompt.group):
        matching = [turn for turn in turns if turn.prompt and turn.prompt.group == group]
        if any(turn.status == "contradicted" or (turn.reasoning and turn.reasoning.status == "contradicted")
               for turn in matching):
            continue
        verified = {turn.prompt.stage: turn for turn in matching if turn.status == "verified"}
        if "boundary" in verified:
            boundary = verified["boundary"]
            language = getattr(boundary.prompt.witness, "language", "Python")
        if {"boundary", "guard"} <= verified.keys():
            yield group, False, language, SkillAssessment(2, _distinct(
                (*verified["boundary"].evidence, *verified["guard"].evidence)
            ))
        elif ("boundary" in verified and (reason := verified["boundary"].reasoning)
              and reason.status == "verified"):
            yield group, False, language, SkillAssessment(2, _distinct(
                (*verified["boundary"].evidence, *reason.references)
            ))
        elif "sequence" in verified and (explanation := verified.get("policy") or verified.get("contrast")):
            atom = verified["sequence"].prompt.witness.atom_id
            if atom in scored_atoms:
                continue
            scored_atoms.add(atom)
            yield group, True, "Python", SkillAssessment(2, _distinct(
                (*verified["sequence"].evidence, *explanation.evidence)
            ))
        elif ("sequence" in verified and (reason := verified["sequence"].reasoning)
              and reason.status == "verified"):
            atom = verified["sequence"].prompt.witness.atom_id
            if atom in scored_atoms:
                continue
            scored_atoms.add(atom)
            yield group, True, "Python", SkillAssessment(2, _distinct(
                (*verified["sequence"].evidence, *reason.references)
            ))


def _scored_adaptation(turns):
    for turn in turns:
        if not turn.adaptation or turn.status != "verified":
            continue
        prediction = next((other for other in turns if other.prompt
                           and other.prompt.group == turn.prompt.group and other.prompt.stage == "counterfactual"
                           and other.status == "verified"), None)
        if prediction:
            return SkillAssessment(4, _distinct((*prediction.evidence, *turn.evidence)))
    return SkillAssessment()


def _data_root(job_path):
    # Docker supplies a configured boundary. Native runs use the trusted harness data directory.
    configured = os.environ.get("FORKPOINT_DATA_ROOT")
    return Path(configured) if configured else Path(job_path).parent


class Forkpoint:
    def __init__(self, *, question_policy: Policy = "legacy", question_limit: int | None = None,
                 enable_composition: bool = False):
        if question_policy not in {"legacy", "hybrid", "coverage", "budget", "fixed"}:
            raise ValueError("unsupported question policy")
        if question_limit is None:
            question_limit = QUESTION_LIMIT
        if type(question_limit) is not int or not 1 <= question_limit <= QUESTION_LIMIT:
            raise ValueError("Question limit must be an integer from 1 to 10")
        self.question_limit = question_limit
        self.question_policy = question_policy
        self.enable_composition = enable_composition
        self._clear_session()

    def _clear_session(self):
        self.job = []
        self.projects = []
        self.state = InterviewState("copilot")
        self.ledger = EvidenceLedger(())
        self.bank = []
        self.frontier = HypothesisFrontier()
        self._experiments = {}
        self._experiment_metadata = {}
        self._strategy_prompt = None

    def start(self, resume, repos, job_description, build_results, mode):
        self._clear_session()
        deadline = time.monotonic() + PREPARATION_BUDGET_SECONDS
        root = _data_root(job_description["path"])
        job = requirements(read_text(job_description["path"], authorized_root=root))
        projects = prepare(
            read_text(resume["text_path"], authorized_root=root), repos,
            {build["repo"]: build for build in build_results}, job,
            authorized_root=root, deadline=deadline,
        )
        bank = _question_bank(projects, deadline, enable_composition=self.enable_composition)
        ledger = EvidenceLedger(projects, job)
        self.job, self.projects = job, projects
        self.state = InterviewState(mode, session_id=stable_id(
            "interview", mode, job,
            [(project.repo, project.sources.head) for project in projects],
        ))
        self.ledger, self.bank = ledger, bank
        self._experiments = {prompt.witness.identifier: prompt for prompt in bank if prompt.stage == "sequence"}
        self.frontier = HypothesisFrontier(prompt.witness for prompt in self._experiments.values())
        trace_requirements = tuple(text for text, _ in job if trace_requirement(text, True))
        self._experiment_metadata = {
            identifier: ExperimentMetadata(prompt.witness.atom_id, trace_requirements)
            for identifier, prompt in self._experiments.items()
        }
        matched = sum(project.repo is not None for project in self.projects)
        return {
            "summary": (f"{len(self.projects)} projects are listed below. "
                        f"{matched} have supplied repository matches. Start with the source-backed plan."),
            "projects": [project.description for project in self.projects],
            "plan": [{"area": area, "focus": focus} for area, focus in PLAN.items()],
        }

    def _remaining(self):
        turns = self.state.turns
        previous = {turn.question for turn in turns}
        used_prompts = {turn.prompt.question for turn in turns if turn.prompt}
        asked = previous | used_prompts
        eligible = [prompt for prompt in self.bank if prompt.question not in asked]
        covered = {turn.prompt.area for turn in turns if turn.prompt}
        uncovered = {prompt.area for prompt in eligible} - covered
        return self.question_limit - len(turns), asked, eligible, uncovered

    def _selected_sequence(self, prompts, remaining, uncovered):
        if not prompts:
            return None
        covered_concepts = {
            turn.prompt.witness.atom_id for turn in self.state.turns
            if turn.status in {"verified", "contradicted"} and turn.prompt and turn.prompt.stage == "sequence"
        }
        scoped = list(_scored_skill(self.state.turns))
        covered_requirements = {
            text for text, _ in self.job
            if any(trace_requirement(text, stateful, language) for _, stateful, language, _ in scoped)
        }
        self.state.selection = decision = self.frontier.choose(
            remaining=remaining, reserve=len(uncovered),
            eligible_ids=(item.witness.identifier for item in prompts),
            covered_concepts=covered_concepts,
            covered_requirements=covered_requirements,
            metadata=self._experiment_metadata,
        )
        return self._experiments[decision.witness.identifier] if decision.witness else None

    def _sufficient(self, uncovered, remaining, eligible):
        if self.state.mode != "ai_only" or uncovered or not self.job:
            return False
        verified = {turn.prompt.project for turn in self.state.turns
                    if turn.prompt and turn.status == "verified" and turn.prompt.witness}
        if not all(project.name in verified for project in self.projects):
            return False
        for atom_id in {row.witness.atom_id for row in self.frontier.matrix}:
            atom = self.frontier.status(atom_id)
            if atom.ambiguous or ((set(atom.candidate_supported) & set(atom.active)) - {REFERENCE}):
                return False
        if not all(requirement["level"] is not None for requirement in self.report()["job_fit"]):
            return False
        identifiers = [item.witness.identifier for item in eligible if item.stage == "sequence"]
        return self.frontier.choose(remaining=remaining, eligible_ids=identifiers).witness is None

    def _coverage_sequence(self, eligible, remaining, uncovered, follow_up):
        """Prefer a live separation after a grounded stateful answer."""
        if not self.state.turns or remaining <= len(uncovered):
            return None
        last = self.state.turns[-1]
        if not last.prompt or last.status not in {"verified", "contradicted"}:
            return None
        if last.prompt.stage not in {"policy", "sequence", "contrast"}:
            return None
        if follow_up and (follow_up.stage not in {"contrast", "sequence"}
                          or (last.prompt.stage == "policy" and last.status == "contradicted")):
            return None
        # A singleton contrast can corroborate a resolved pair. An eligible frontier
        # row can instead resolve a still-active pair within the available budget.
        selected = self._selected_sequence([item for item in eligible if item.stage == "sequence"],
                                           remaining, uncovered)
        if selected is not None:
            return replace(selected, reason=self.state.selection.reason.capitalize() + ".")
        return None

    def _next(self):
        if self.question_policy == "legacy":
            return self._legacy_next()
        remaining, _, eligible, uncovered = self._remaining()
        proposals, prompts = self._strategy_plan(self.question_policy)
        self.state.strategy_decision = decision = proposals
        self.state.stop_reason = decision.decision_reason
        self._strategy_prompt = None
        if (self.question_policy in {"hybrid", "budget"} and remaining > 0
                and self._sufficient(uncovered, remaining, eligible)):
            stop = "The scoped criteria are evidenced and no validated separation remains."
            self.state.strategy_decision = replace(
                decision, selected_strategy=None, selected_question_id=None,
                estimated_coverage_gain=0, known_pair_separations=0,
                estimated_opportunity_cost=0, decision_reason=stop,
                evidence_budget=replace(decision.evidence_budget, stopping_reason=stop)
                if decision.evidence_budget else None,
            )
            self.state.stop_reason = stop
        elif decision.selected_question_id:
            self._strategy_prompt = prompts[decision.selected_question_id]
        return self._strategy_prompt

    @staticmethod
    def _concept(prompt):
        return getattr(prompt.witness, "atom_id", None) or prompt.group or f"{prompt.project}:{prompt.area}"

    def _clarification(self, asked):
        if not self.state.turns:
            return None
        turn = self.state.turns[-1]
        record = self.ledger.records.get(len(self.state.turns))
        if not (turn.prompt and turn.prompt.stage == "policy" and turn.status == "unclear"
                and record and record.proposition and len(record.proposition.interpretations) > 1):
            return None
        # Keep the original interpretation scope and verify the actual clarified question.
        if turn.question.startswith("To clarify your previous answer, "):
            return None
        question = "To clarify your previous answer, " + turn.prompt.question[0].lower() + turn.prompt.question[1:]
        if question not in asked:
            return replace(turn.prompt, question=question, evidence=record.references,
                           reason="Choose one of the stated interpretations for this condition.")
        return None

    def _option_grounded(self, prompt, validated):
        if not prompt.evidence or any(not self.ledger._resolves(ref) for ref in prompt.evidence):
            return False
        if isinstance(prompt.witness, StatefulWitness):
            if prompt.witness.identifier not in validated:
                return False
            if prompt.stage == "contrast":
                return (prompt.witness.isolated_oracle.status == "validated"
                        and len(prompt.witness.isolated_oracle.trace) == 1)
        if isinstance(prompt.witness, CounterfactualCase):
            case = prompt.witness
            if case.validation_status != "validated" or case.original_oracle.status != "validated":
                return False
            if prompt.stage == "counterexample":
                return bool(prompt.counterexample and prompt.counterexample.status == "counterexample"
                            and prompt.counterexample.target.status == "validated"
                            and prompt.counterexample.proposal.status == "validated")
        return True

    def _evidence_progress(self):
        groups, covered, assumptions, outcomes = set(), set(), set(), []
        for turn in self.state.turns:
            if not turn.prompt or not turn.assessment:
                continue
            concept = self._concept(turn.prompt)
            covered.add(concept)
            if turn.status in {"verified", "contradicted"}:
                group = (concept, turn.prompt.stage == "policy", isinstance(turn.prompt.witness, CounterfactualCase))
                outcome = "new_evidence" if group not in groups else "no_new_evidence"
                groups.add(group)
                assumptions.discard(concept)
            else:
                outcome = "unresolved"
                assumptions.add(concept)
            if turn.strategy:
                outcomes.append((turn.strategy, outcome))
        return groups, covered, assumptions, outcomes

    def _strategy_plan(self, policy, *, only=None):
        remaining, asked, eligible, uncovered = self._remaining()
        # A stated policy is information about an interpretation, not a replay of the code.
        # The fixed control counts actual topics asked and never chooses from the answer.
        groups = {self._concept(turn.prompt) for turn in self.state.turns
                  if turn.prompt and turn.prompt.stage != "policy"
                  and (policy in {"coverage", "fixed"} or turn.status in {"verified", "contradicted"})}
        follow_up = None if policy in {"coverage", "fixed"} else self.state.follow_up
        clarification = None if policy in {"coverage", "fixed"} else self._clarification(asked)
        prompts = list(eligible)
        if follow_up and follow_up.question not in asked:
            prompts.append(follow_up)
        if clarification:
            prompts.append(clarification)
        validated = {row.witness.identifier: row for row in self.frontier.matrix}
        ranked = {}
        if policy not in {"coverage", "fixed"}:
            selection = self.frontier.choose(
                remaining=remaining, eligible_ids=(p.witness.identifier for p in prompts if p.stage == "sequence"),
                covered_concepts=groups, metadata=self._experiment_metadata,
            )
            ranked = {entry.row.witness.identifier: entry for entry in selection.ranked}
        seen_questions = set()
        options, by_id = [], {}
        for index, prompt in enumerate(prompts):
            if prompt.question in seen_questions:
                continue
            seen_questions.add(prompt.question)
            concept = self._concept(prompt)
            value, pairs = None, 0
            if prompt.stage == "sequence":
                identifier = prompt.witness.identifier
                value = ranked.get(identifier)
                if value:
                    pairs = value.known_pairs
                elif policy in {"coverage", "fixed"} and identifier in validated:
                    predictions = validated[identifier].predictions
                    pairs = len(known_separations(predictions, (item.model for item in predictions)))
            strategy = "structured_coverage"
            if prompt is clarification:
                strategy = "clarification"
            elif isinstance(prompt.witness, CounterfactualCase):
                strategy = "counterfactual_verification"
            elif prompt.stage == "sequence" and policy not in {"coverage", "fixed"} and (value or concept in groups):
                strategy = "adaptive_discrimination"
            if only and strategy != only:
                continue
            identifier = stable_id("question", prompt.project, prompt.stage, prompt.question)
            by_id[identifier] = prompt
            options.append(QuestionOption(
                identifier, strategy, concept, concept not in groups, prompt.area in uncovered,
                self._option_grounded(prompt, validated),
                known_pairs=pairs,
                targeted_pairs=value.targeted_pairs if value and strategy == "adaptive_discrimination" else 0,
                events=len(prompt.witness.events) if prompt.stage == "sequence" else 0,
                work=prompt.witness.search.evaluated_steps if prompt.stage == "sequence" else 0,
                order=index,
                verifiable=prompt.stage in {"sequence", "contrast", "boundary", "guard", "composition",
                                            "counterfactual", "adaptation", "counterexample"},
            ))
        progress = self._evidence_progress() if policy == "budget" else None
        recent = progress[3] if progress else []
        stalled = 0
        for _, outcome in reversed(recent):
            if outcome == "new_evidence":
                break
            stalled += 1
        counterfactual_stalled = stalled >= 2 and all(
            strategy == "counterfactual_verification" for strategy, _ in recent[-2:]
        )
        decision = choose_strategy(
            options, policy=policy, session=self.state.session_id, turn=len(self.state.turns) + 1,
            budget=remaining, obligations=sorted(uncovered), groups=sorted(groups), reserve=len(uncovered), stalled_concept=self._concept(self.state.turns[-1].prompt)
            if counterfactual_stalled and self.state.turns[-1].strategy == "counterfactual_verification" else None,
        )
        if progress:
            independent, covered, assumptions, _ = progress
            rejected = dict(decision.rejected_alternatives)
            eligible_ids = tuple(
                option.identifier for option in options if option.grounded
                and rejected.get(option.identifier) in {
                    None, "lower bounded priority at the current interview state",
                    "another question adds coverage without repeating this concept",
                }
            )
            budget_state = EvidenceBudgetState(
                len(self.state.turns), remaining, tuple(sorted(uncovered)), eligible_ids,
                tuple(sorted(covered)), tuple(sorted({group[0] for group in independent})),
                tuple(recent), stalled, tuple(sorted(assumptions)), tuple(sorted(uncovered)),
                None if decision.selected_question_id else (
                    "question budget exhausted" if remaining <= 0 else "no eligible supported question"
                ),
            )
            decision = replace(decision, evidence_budget=budget_state, policy_version="evidence-budget-1")
        return decision, by_id

    def strategy_replay(self):
        """Inspect proposals from the current evidence without eliciting or grading responses."""
        result = {}
        views = (("coverage", "coverage", None), ("adaptive", "hybrid", "adaptive_discrimination"),
                 ("hybrid", "hybrid", None), ("counterfactual", "hybrid", "counterfactual_verification"))
        for name, policy, only in views:
            decision, prompts = self._strategy_plan(policy, only=only)
            chosen = prompts.get(decision.selected_question_id)
            result[name] = {"decision": asdict(decision), "question": chosen.question if chosen else None,
                            "outcome_status": "unmeasured hypothetical question"}
        return result

    def _legacy_next(self):
        remaining, asked, eligible, uncovered = self._remaining()
        self.state.stop_reason = None
        if remaining <= 0:
            self.state.stop_reason = "The 10-question budget is exhausted."
            return None
        if self._sufficient(uncovered, remaining, eligible):
            self.state.stop_reason = "The scoped job criteria are evidenced and no stated model needs clarification."
            return None
        follow_up = self.state.follow_up
        if coverage := self._coverage_sequence(eligible, remaining, uncovered, follow_up):
            return coverage
        if follow_up and follow_up.question not in asked and remaining > len(uncovered):
            return follow_up
        if not eligible:
            self.state.stop_reason = "The source-grounded questions are exhausted."
            return None
        if remaining <= len(uncovered):
            return next((prompt for prompt in eligible if prompt.area in uncovered), eligible[0])
        if eligible[0].stage == "sequence":
            selected = self._selected_sequence([item for item in eligible if item.stage == "sequence"],
                                               remaining, uncovered)
            if selected:
                return replace(selected, reason=self.state.selection.reason.capitalize() + ".")
            fallback = next((prompt for prompt in eligible if prompt.stage != "sequence"), None)
            if fallback is None:
                self.state.stop_reason = "No remaining validated experiment separates active interpretations."
            return fallback
        return eligible[0]

    def suggest(self):
        prompt = self._next()
        if prompt:
            return prompt.reply()
        return {"question": None, "reason": self.state.stop_reason}

    def asked(self, question):
        turns = self.state.turns
        if len(turns) >= self.question_limit:
            raise ValueError("Question limit reached")
        if turns and not turns[-1].assessment:
            raise ValueError("Record the previous answer first")
        follow_up = self.state.follow_up
        candidates = ([self._strategy_prompt] if self._strategy_prompt else []) + (
            [follow_up] if follow_up else []
        ) + self.bank
        prompt = next((item for item in candidates if item.question == question), None)
        if prompt is None and (match := RETURN_QUESTION.fullmatch(question.strip())):
            matches = [item for item in self.bank if item.stage == "boundary"
                       and isinstance(item.witness, Witness)
                       and not item.witness.branch_only
                       and item.witness.function == match[1] and item.witness.argument == int(match[2])]
            if len(matches) == 1:
                prompt = matches[0]
        if prompt is None:
            prompt = _state_override(question.strip(), self.bank)
        decision = self.state.strategy_decision
        strategy = decision.selected_strategy if (
            decision and decision.turn_number == len(turns) + 1
            and self._strategy_prompt is not None and prompt is self._strategy_prompt
        ) else None
        turns.append(Turn(question, prompt, strategy=strategy))
        self.state.follow_up = None
        self._strategy_prompt = None
        return {}

    def _sequence_follow_up(self, prompt, record, reason):
        item = next((item for item in self.bank
                     if item.group == prompt.group and item.stage == "sequence"), None)
        if item:
            return replace(item, reason=reason, evidence=record.references)
        return None

    def _separating_follow_up(self, prompt, record):
        remaining, _, eligible, uncovered = self._remaining()
        candidates = [item for item in eligible if item.stage == "sequence"
                      and item.witness.atom_id == prompt.witness.atom_id]
        choice = self._selected_sequence(candidates, remaining, uncovered)
        if choice is None:
            return None
        reason = ("The stated policy makes a different prediction on these events."
                  if record.status == "contradicted" else
                  "A concrete trace can resolve the ambiguous explanation.")
        return replace(choice, reason=reason,
                       evidence=_distinct((*choice.evidence, *record.references)))

    def _contrast_follow_up(self, prompt, record):
        witness = prompt.witness
        if _same(witness.isolated_expected, witness.expected):
            return None
        return replace(
            prompt, question=f"In {prompt.project}, starting from {witness.initial!r}, what state does "
                             f"`{witness.function}` in `{witness.source.path}` return for just the single "
                             f"event {witness.events[-1]!r}?",
            reason="Isolating the last event checks which effect depends on the earlier events.",
            evidence=record.references, stage="contrast",
        )

    def _adapt(self, prompt, record):
        witness = prompt.witness
        if record.status == "unclear" and prompt.stage == "policy" and record.proposition:
            self.state.compatible[prompt.group] = record.proposition.interpretations
            return self._separating_follow_up(prompt, record) if record.proposition.interpretations else None
        if record.status == "unclear":
            return None
        observed = record.proposition.interpretations[0]
        if prompt.stage == "boundary" and any(_same(observed, value)
                                              for value in (witness.expected, witness.alternative)):
            observation = "whether the branch runs" if witness.branch_only else "the return value"
            return replace(
                prompt, question=f"In {prompt.project}, which comparison on line {witness.start} of "
                                 f"`{witness.source.path}` determines {observation}?",
                reason=("The previous prediction matched the alternative reading of the boundary."
                        if record.status == "contradicted" else
                        "The prediction matches the source; identify the comparison that produces it."),
                evidence=record.references, stage="guard",
            )
        if prompt.stage == "policy":
            self.state.compatible[prompt.group] = (observed,)
            if record.status == "contradicted":
                return self._separating_follow_up(prompt, record)
            if record.status == "verified" and (contrast := self._contrast_follow_up(prompt, record)):
                return contrast
            return self._sequence_follow_up(prompt, record, "Use an ordered trace to check the stated transition policy.")
        if prompt.stage == "sequence":
            if _same(observed, witness.expected):
                self.state.compatible[prompt.group] = ("retain",)
            elif _same(observed, witness.alternative):
                self.state.compatible[prompt.group] = (
                    "initial_guards" if _initial_guard(witness) else "reset",
                )
            return self._contrast_follow_up(prompt, record)
        if prompt.stage == "contrast":
            return self._sequence_follow_up(prompt, record, "Now test the same event with prior state changes.")
        return None

    def _design_follow_up(self, prompt, record, turn):
        case = prompt.witness
        if prompt.stage == "counterfactual" and record.status == "verified" and case.threshold:
            comparison = case.threshold
            alphabet = ", ".join(repr(event) for event in case.atom.alphabet)
            return replace(
                prompt, reason="The changed result is established; check a different implementation.",
                question=f"In {prompt.project}, give a different integer comparison for "
                         f"`{comparison.variable}` on line {comparison.line} of `{case.source.path}` "
                         f"that preserves the changed behavior from state {case.atom.initial!r} "
                         f"for sequences up to {case.proposal_max_depth} events from `{alphabet}`.",
                evidence=record.references, stage="adaptation",
            )
        if prompt.stage == "adaptation" and turn.adaptation and turn.adaptation.status == "counterexample":
            scenario = turn.adaptation.scenario
            return replace(
                prompt, reason="A validated counterexample separates the proposal from the requirement.",
                question=f"In {prompt.project}, starting from {scenario.initial!r}, what state does "
                         f"the required comparison produce on events `{scenario.render_events}` in "
                         f"`{case.source.path}`?",
                evidence=record.references, stage="counterexample", counterexample=turn.adaptation,
            )
        return None

    def _observe_frontier(self, prompt, record, answer, number):
        proposition = record.proposition
        if prompt.stage in {"policy", "sequence"} and proposition:
            has_source = any(ref["type"] == "code" for ref in record.references)
            has_answer = any(ref["type"] == "answer" and ref["turn"] == number
                             and ref["quote"] == proposition.quote for ref in record.references)
            observe = (self.frontier.observe_policy if prompt.stage == "policy"
                       else self.frontier.observe_outcome)
            observe(prompt.witness, proposition.interpretations, answer=answer,
                    quote=proposition.quote, turn=number, scope_valid=has_source and has_answer)

    def experimental_status(self):
        """Expose the internal frontier and selection for engineering replays."""
        result = self.frontier.snapshot(remaining=self.question_limit - len(self.state.turns))
        result["stop_reason"] = self.state.stop_reason
        result["unresolved_requirements"] = [item["requirement"] for item in self.report()["job_fit"]
                                             if item["level"] is None]
        if self.state.strategy_decision:
            result["strategy_decision"] = asdict(self.state.strategy_decision)
        decision = self.state.selection
        if decision:
            result["selection"] = {
                "witness_id": decision.witness.identifier if decision.witness else None,
                "reason": decision.reason,
                "rejections": dict(decision.rejections),
            }
        result["contribution_scopes"] = [
            {"project": item.project, "kind": item.kind, "entity": item.entity,
             "quote": item.quote, "code_refs": list(item.code_refs), "attribution": "unresolved"}
            for item in self.state.contributions
        ]
        result["counterfactuals"] = [
            {"id": turn.prompt.witness.identifier, "family": turn.prompt.witness.family,
             "outcome": turn.status, "stage": turn.prompt.stage,
             "adaptation_status": turn.adaptation.status if turn.adaptation else None,
             "counterexample_events": list(turn.adaptation.scenario.events)
             if turn.adaptation and turn.adaptation.scenario else []}
            for turn in self.state.turns if turn.prompt and isinstance(turn.prompt.witness, CounterfactualCase)
        ]
        result["idempotence_findings"] = [
            asdict(finding)
            for project in self.projects if project.sources.head
            for source in project.sources.sources if source.path.endswith(".py")
            for finding in transition_idempotence(source, project.sources.head["commit"])
            if finding.status in {"counterexample", "observed_within_bounds"}
        ]
        result["analysis_cache"] = cache_stats()
        return result

    def record(self, candidate_answer):
        turns = self.state.turns
        if not turns or turns[-1].assessment:
            raise ValueError("No asked question is awaiting an answer")
        number, turn = len(turns), turns[-1]
        answer = candidate_answer.strip(" \t\r\n")
        self.ledger.capture(number, candidate_answer)
        prompt = turn.prompt
        proposition, status, subject = None, "unclear", ""
        refs = prompt.evidence if prompt else ()
        parts, scope = None, None
        if answer and prompt and prompt.witness:
            if prompt.stage == "adaptation":
                proposition, turn.adaptation = _grade_proposal(prompt, answer)
                status = _answer_status(proposition, True)
                subject = "the changed requirement over the stated event alphabet"
            else:
                parts, expected, subject = _grade(prompt, answer)
                proposition = parts.outcome
                status = _answer_status(proposition, expected)
        elif answer and prompt and prompt.stage == "contribution":
            project = next((item for item in self.projects if item.name == prompt.project), None)
            scope = contribution_scope(project, candidate_answer) if project is not None else None
            if scope:
                self.state.contributions.append(scope)
                proposition = CandidateProposition(
                    scope.entity, "contribution", scope.quote, (scope.kind,), "Candidate-reported scope."
                )
                refs = (*scope.code_refs, *refs)
        if proposition is None and answer and not (prompt and prompt.witness):
            quote = answer[:256].rstrip()
            if quote:
                proposition = CandidateProposition("unbound", "unassessed", quote, (), "")
        record = self.ledger.add(number, prompt.group if prompt else "", status, proposition, refs)
        turn.status, turn.evidence = record.status, record.references
        if turn.status == "verified":
            if prompt.stage == "boundary":
                turn.assessment = f"Turn {number} correctly predicts {subject} at the boundary."
            else:
                turn.assessment = f"Turn {number} gives an answer that matches {subject}."
        elif turn.status == "contradicted":
            turn.assessment = f"Turn {number} gives an answer that differs from {subject}."
        elif not answer:
            turn.assessment = f"Turn {number} has no answer to assess."
        elif scope:
            where = (" The named entity resolves to committed source." if scope.code_refs
                     else " The named entity still needs unique source evidence.")
            turn.assessment = f"Turn {number} records a claimed {scope.kind} contribution.{where}"
        elif proposition and proposition.kind != "unassessed":
            turn.assessment = f"Turn {number} leaves multiple or uncertain interpretations."
        elif prompt:
            turn.assessment = f"Turn {number} needs review against the referenced source."
        else:
            turn.assessment = f"Turn {number} needs review for the question the interviewer asked."
        turn.primary_assessment = turn.assessment
        if parts and parts.explanation:
            reason = None
            if prompt.stage == "boundary":
                reason = guard_reason(parts.explanation, prompt.group, prompt.witness)
            elif prompt.stage == "composition":
                reason = composition_reason(parts.explanation, prompt.group, prompt.witness)
            elif prompt.stage == "sequence" and isinstance(prompt.witness, StatefulWitness):
                reason = sequence_reason(parts.explanation, prompt.group, prompt.witness)
            if reason:
                turn.reasoning = self.ledger.resolve(
                    number, prompt.group, _answer_status(reason, True), reason, refs
                )
                qualifier = " " + _reasoning_summary(turn.reasoning)
            else:
                qualifier = " The explanation needs separate evidence."
            turn.assessment += qualifier
        if prompt and prompt.witness:
            if isinstance(prompt.witness, CounterfactualCase):
                self.state.follow_up = self._design_follow_up(prompt, record, turn)
            else:
                self._observe_frontier(prompt, record, candidate_answer, number)
                if not (turn.reasoning and turn.reasoning.status == turn.status == "verified"):
                    self.state.follow_up = self._adapt(prompt, record)
        follow_up = self._next()
        return {"assessment": turn.assessment, "follow_up": follow_up.question if follow_up else None,
                "evidence": list(_distinct((*turn.evidence, *(turn.reasoning.references if turn.reasoning else ()))))}

    def notes(self):
        result = {"verified": [], "contradicted": [], "unclear": []}
        for turn in self.state.turns:
            if turn.assessment:
                result[turn.status].append({"text": turn.primary_assessment, "evidence": list(turn.evidence)})
                if reason := turn.reasoning:
                    detail = _reasoning_summary(reason)
                    result[reason.status].append({"text": detail, "evidence": list(reason.references)})
        return result

    def report(self):
        turns = self.state.turns
        scored = list(_scored_skill(turns))
        if scored:
            max_level = max(assessment.level for _, _, _, assessment in scored if assessment.level is not None)
            understanding = SkillAssessment(max_level, _distinct(
                ref for _, _, _, assessment in scored for ref in assessment.evidence
            ))
        else:
            understanding = SkillAssessment()
        adaptation = _scored_adaptation(turns)
        ownership = SkillAssessment()
        resolved_scopes = [item for item in self.state.contributions if item.code_refs]
        if resolved_scopes:
            verified_projects = {
                turn.prompt.project for turn in turns
                if turn.status == "verified" and turn.prompt and turn.prompt.witness
            }
            corroborated = [item for item in resolved_scopes if item.project in verified_projects]
            if corroborated:
                scope_refs = [ref for item in corroborated for ref in item.code_refs]
                answer_refs = [
                    ref for turn in turns
                    if turn.prompt and turn.prompt.stage == "contribution"
                    and turn.prompt.project in verified_projects
                    for ref in turn.evidence
                ]
                behavior_refs = [
                    ref for turn in turns
                    if turn.status == "verified" and turn.prompt and turn.prompt.witness
                    and turn.prompt.project in {item.project for item in corroborated}
                    for ref in turn.evidence
                ]
                ownership = SkillAssessment(1, _distinct((*scope_refs, *answer_refs, *behavior_refs)))
        project_verdicts = []
        for project in self.projects:
            evidence = _distinct([item for turn in turns
                                  if turn.status in {"verified", "contradicted"} and turn.prompt
                                  and turn.prompt.project == project.name for item in turn.evidence])
            project_verdicts.append({"name": project.name, "repo": project.repo,
                                     "verdict": "Inconclusive", "evidence": list(evidence)})
        job_fit = []
        for text, quote in self.job:
            score = next((assessment for _, stateful, language, assessment in scored
                          if trace_requirement(text, stateful, language)), SkillAssessment())
            if adaptation.level and adaptation_requirement(text):
                score = adaptation
            job_fit.append({
                "requirement": text, "level": score.level,
                "evidence": [*score.evidence, {"type": "job_description", "quote": quote}],
            })
        return {
            "verdict": "Inconclusive",
            "summary": ("The supported checks assess specific code behavior and bounded adaptations. "
                        "Independent contribution attribution remains unresolved."),
            "evidence": list(_distinct(item for project in project_verdicts for item in project["evidence"])),
            "projects": project_verdicts,
            "skills": {"ownership": ownership.reply(), "understanding": understanding.reply(),
                       "design_reasoning": adaptation.reply()},
            "job_fit": job_fit,
            "heuristics": [{"name": f"Job relevance for {project.name}",
                            "raw_value": project.relevance, "threshold": "No numeric cutoff",
                            "verdict": "More matched source signals move this project earlier.",
                            "source": "Preparation policy uses committed source patterns."}
                           for project in self.projects],
        }

    def rank(self, job_description, reports):
        path = job_description["path"]
        return rank_reports(reports, requirements(read_text(path, authorized_root=_data_root(path))))
