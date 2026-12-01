"""Official interface for repository-grounded interviews and evidence assessment."""

from dataclasses import dataclass, field, replace
import json
import os
from pathlib import Path
import re
import time

from .assessment import SkillAssessment, rank_reports, trace_requirement
from .claims import CandidateProposition, outcome, state_policy
from .evidence import EvidenceLedger
from .preparation import prepare, requirements
from .repository import read_text
from .stateful import INITIAL_STATE_GUARDS, StatefulWitness, stateful_witnesses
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
    witness: Witness | StatefulWitness | None = None
    stage: str = "discussion"
    group: str = ""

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


@dataclass
class InterviewState:
    mode: str
    turns: list[Turn] = field(default_factory=list)
    follow_up: Prompt | None = None
    compatible: dict[str, tuple[str, ...]] = field(default_factory=dict)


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


def _question_bank(projects, deadline):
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
        if project.sources.head:
            revision = project.sources.head["commit"]
            for source in sources:
                if time.monotonic() >= deadline:
                    break
                if len(stateful) < MAX_BEHAVIOR_PROMPTS:
                    stateful.extend(stateful_witnesses(source, revision))
                if len(boundaries) < MAX_BEHAVIOR_PROMPTS:
                    boundaries.extend(_boundary_prompt(project, witness) for witness in witnesses(source))
                if min(len(stateful), len(boundaries)) >= MAX_BEHAVIOR_PROMPTS:
                    break
        policies, experiments = _stateful_prompts(project, stateful[:MAX_BEHAVIOR_PROMPTS])
        initial = policies + boundaries[:MAX_BEHAVIOR_PROMPTS]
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
                "ownership", project.name, (project.sources.head,),
            ))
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


def _boundary_grade(prompt, answer):
    witness = prompt.witness
    if prompt.stage == "guard":
        checked = witness.check_guard(answer.strip())
        if checked is not None:
            proposition = CandidateProposition(prompt.group, "comparison", answer.strip(),
                                               (checked,), "The cited committed guard.")
            return proposition, _answer_status(proposition, True), "the committed comparison"
        return None, "unclear", "the committed comparison"
    proposition = outcome(answer, prompt.group, witness.expected, witness.alternative,
                          branch=witness.branch_only)
    return (proposition, _answer_status(proposition, witness.expected),
            "whether the branch runs" if witness.branch_only else "the return value")


def _sequence_grade(prompt, answer):
    witness = prompt.witness
    if prompt.stage == "policy":
        proposition = state_policy(answer, prompt.group, initial_guard=_initial_guard(witness))
        return proposition, _answer_status(proposition, "retain"), "the committed transition policy"
    expected = witness.isolated_expected if prompt.stage == "contrast" else witness.expected
    alternative = witness.expected if prompt.stage == "contrast" else witness.alternative
    proposition = outcome(answer, prompt.group, expected, alternative, sequence=True)
    return proposition, _answer_status(proposition, expected), "the returned state"


def _scored_skill(turns):
    scored_atoms = set()
    for group in dict.fromkeys(turn.prompt.group for turn in turns if turn.prompt and turn.prompt.group):
        matching = [turn for turn in turns if turn.prompt and turn.prompt.group == group]
        if any(turn.status == "contradicted" for turn in matching):
            continue
        verified = {turn.prompt.stage: turn for turn in matching if turn.status == "verified"}
        if {"boundary", "guard"} <= verified.keys():
            yield group, False, SkillAssessment(2, _distinct(
                (*verified["boundary"].evidence, *verified["guard"].evidence)
            ))
        elif "sequence" in verified and (explanation := verified.get("policy") or verified.get("contrast")):
            atom = verified["sequence"].prompt.witness.atom_id
            if atom in scored_atoms:
                continue
            scored_atoms.add(atom)
            yield group, True, SkillAssessment(2, _distinct(
                (*verified["sequence"].evidence, *explanation.evidence)
            ))


def _data_root(job_path):
    # Docker supplies a configured boundary. Native runs use the trusted harness data directory.
    configured = os.environ.get("FORKPOINT_DATA_ROOT")
    return Path(configured) if configured else Path(job_path).parent


class Forkpoint:
    def __init__(self):
        self._clear_session()

    def _clear_session(self):
        self.job = []
        self.projects = []
        self.state = InterviewState("copilot")
        self.ledger = EvidenceLedger(())
        self.bank = []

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
        bank = _question_bank(projects, deadline)
        ledger = EvidenceLedger(projects, job)
        self.job, self.projects = job, projects
        self.state = InterviewState(mode)
        self.ledger, self.bank = ledger, bank
        matched = sum(project.repo is not None for project in self.projects)
        return {
            "summary": (f"{len(self.projects)} projects are listed below. "
                        f"{matched} have supplied repository matches. Start with the source-backed plan."),
            "projects": [project.description for project in self.projects],
            "plan": [{"area": area, "focus": focus} for area, focus in PLAN.items()],
        }

    def _next(self):
        turns = self.state.turns
        if len(turns) >= QUESTION_LIMIT:
            return None
        previous = {turn.question for turn in turns}
        used_prompts = {turn.prompt.question for turn in turns if turn.prompt}
        eligible = [prompt for prompt in self.bank if prompt.question not in previous | used_prompts]
        follow_up = self.state.follow_up
        covered = {turn.prompt.area for turn in turns if turn.prompt}
        uncovered = {prompt.area for prompt in eligible} - covered
        remaining = QUESTION_LIMIT - len(turns)
        if (follow_up and follow_up.question not in previous | used_prompts
                and remaining > len(uncovered)):
            return follow_up
        if not eligible:
            return None
        if remaining <= len(uncovered):
            return next((prompt for prompt in eligible if prompt.area in uncovered), eligible[0])
        # The bank reserves an early opening in each available area and retains stable project order.
        return eligible[0]

    def suggest(self):
        prompt = self._next()
        if prompt:
            return prompt.reply()
        return {"question": None, "reason": ("The 10-question budget is exhausted."
                                            if len(self.state.turns) >= QUESTION_LIMIT else
                                            "The source-grounded questions are exhausted.")}

    def asked(self, question):
        turns = self.state.turns
        if len(turns) >= QUESTION_LIMIT:
            raise ValueError("Question limit reached")
        if turns and not turns[-1].assessment:
            raise ValueError("Record the previous answer first")
        follow_up = self.state.follow_up
        candidates = ([follow_up] if follow_up else []) + self.bank
        prompt = next((item for item in candidates if item.question == question), None)
        if prompt is None and (match := RETURN_QUESTION.fullmatch(question.strip())):
            matches = [item for item in self.bank if isinstance(item.witness, Witness)
                       and not item.witness.branch_only
                       and item.witness.function == match[1] and item.witness.argument == int(match[2])]
            if len(matches) == 1:
                prompt = matches[0]
        if prompt is None:
            prompt = _state_override(question.strip(), self.bank)
        turns.append(Turn(question, prompt))
        self.state.follow_up = None
        return {}

    def _sequence_follow_up(self, prompt, record, reason):
        item = next((item for item in self.bank
                     if item.group == prompt.group and item.stage == "sequence"), None)
        if item:
            return replace(item, reason=reason, evidence=record.references)
        return None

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
            return self._sequence_follow_up(
                prompt, record, "A concrete trace can resolve the ambiguous explanation."
            )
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
            alternative = "initial_guards" if _initial_guard(witness) else "reset"
            self.state.compatible[prompt.group] = (observed,)
            if record.status == "verified" and (contrast := self._contrast_follow_up(prompt, record)):
                return contrast
            return self._sequence_follow_up(
                prompt, record, "The stated policy makes a different prediction on these events."
                if observed == alternative else "Use an ordered trace to check the stated transition policy.",
            )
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

    def record(self, candidate_answer):
        turns = self.state.turns
        if not turns or turns[-1].assessment:
            raise ValueError("No asked question is awaiting an answer")
        number, turn = len(turns), turns[-1]
        answer = candidate_answer.strip(" \t\r\n")
        self.ledger.capture(number, candidate_answer)
        prompt = turn.prompt
        proposition, status, subject = None, "unclear", ""
        if answer and prompt and prompt.witness:
            if isinstance(prompt.witness, Witness):
                proposition, status, subject = _boundary_grade(prompt, answer)
            else:
                proposition, status, subject = _sequence_grade(prompt, answer)
        if proposition is None and answer and not (prompt and prompt.witness):
            quote = answer[:256].rstrip()
            if quote:
                proposition = CandidateProposition("unbound", "unassessed", quote, (), "")
        refs = prompt.evidence if prompt else ()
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
        elif proposition and proposition.kind != "unassessed":
            turn.assessment = f"Turn {number} leaves multiple or uncertain interpretations."
        elif prompt:
            turn.assessment = f"Turn {number} needs review against the referenced source."
        else:
            turn.assessment = f"Turn {number} needs review for the question the interviewer asked."
        if prompt and prompt.witness:
            self.state.follow_up = self._adapt(prompt, record)
        follow_up = self._next()
        return {"assessment": turn.assessment, "follow_up": follow_up.question if follow_up else None,
                "evidence": list(turn.evidence)}

    def notes(self):
        result = {"verified": [], "contradicted": [], "unclear": []}
        for turn in self.state.turns:
            if turn.assessment:
                result[turn.status].append({"text": turn.assessment, "evidence": list(turn.evidence)})
        return result

    def report(self):
        turns = self.state.turns
        scored = list(_scored_skill(turns))
        understanding = scored[0][2] if scored else SkillAssessment()
        project_verdicts = []
        for project in self.projects:
            evidence = _distinct([item for turn in turns
                                  if turn.status in {"verified", "contradicted"} and turn.prompt
                                  and turn.prompt.project == project.name for item in turn.evidence])
            project_verdicts.append({"name": project.name, "repo": project.repo,
                                     "verdict": "Inconclusive", "evidence": list(evidence)})
        job_fit = []
        for text, quote in self.job:
            score = next((assessment for _, stateful, assessment in scored
                          if trace_requirement(text, stateful)), SkillAssessment())
            job_fit.append({
                "requirement": text, "level": score.level,
                "evidence": [*score.evidence, {"type": "job_description", "quote": quote}],
            })
        return {
            "verdict": "Inconclusive",
            "summary": ("The supported checks assess specific code behavior. "
                        "Ownership and trade-off reasoning require additional evidence."),
            "evidence": list(_distinct(item for project in project_verdicts for item in project["evidence"])),
            "projects": project_verdicts,
            "skills": {"ownership": SkillAssessment().reply(), "understanding": understanding.reply(),
                       "design_reasoning": SkillAssessment().reply()},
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
