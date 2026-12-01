"""Deterministic first implementation of the official seven-method interface."""

from dataclasses import dataclass, field
import re

from .preparation import prepare, requirements
from .repository import read_text
from .witness import Witness, prediction, witnesses


QUESTION_LIMIT = 10
RETURN_QUESTION = re.compile(r"What does `?([\w]+)\((-?\d{1,13})\)`? return\?", re.I)
PLAN = {
    "understanding": "Trace a concrete behavior from the committed source.",
    "ownership": "Ask which change the candidate made and where that change appears in history.",
    "design_reasoning": "Discuss a trade-off under a changed requirement.",
    "job_fit": "Connect a relevant job requirement to a project implementation.",
}


@dataclass(frozen=True)
class Prompt:
    question: str
    reason: str
    area: str
    project: str
    evidence: tuple[dict, ...]
    witness: Witness | None = None
    check_guard: bool = False

    def reply(self):
        return {"question": self.question, "reason": self.reason, "area": self.area,
                "project": self.project, "evidence": list(self.evidence)}


@dataclass
class Turn:
    question: str
    prompt: Prompt | None
    status: str = "unclear"
    assessment: str = ""
    evidence: list[dict] = field(default_factory=list)


def _witness_prompt(project, witness):
    return Prompt(witness.question(project.name),
                  "The boundary input separates strict and inclusive readings of the guard.",
                  "understanding", project.name, (witness.evidence,), witness)


def _question_bank(projects, job):
    opening = []
    extra_witnesses = []
    areas = {area: [] for area in ("ownership", "design_reasoning", "job_fit")}
    for project in projects:
        if project.anchor is None:
            continue
        path = project.anchor["path"]
        line = project.anchor["start_line"]
        source = (project.anchor,)
        reference = f"`{path}` near line {line} in {project.name}"
        checks = [_witness_prompt(project, witness) for item in project.sources.sources
                  if not any(part.lower().startswith("test") for part in item.path.split("/"))
                  for witness in witnesses(item)]
        if checks:
            opening.append(checks[0])
            extra_witnesses.extend(checks[1:])
        else:
            opening.append(Prompt(
                f"What role does the code in {reference} play when the project runs?",
                "This identifies how a committed source file fits into the project.",
                "understanding", project.name, source,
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
            "design_reasoning", project.name, source,
        ))
        # Reuse the requirement with a source-backed match for this project.
        relevant = next((statement["evidence"] for statement in project.description["statements"]
                         if statement["evidence"][-1]["type"] == "job_description"), None)
        if relevant:
            requirement = next(text for text, quote in job if quote == relevant[-1]["quote"])
            areas["job_fit"].append(Prompt(
                f"How does {project.name} demonstrate this requirement: {requirement}",
                "The requirement has a corresponding source signal in the project.",
                "job_fit", project.name, tuple(relevant),
            ))
    prioritized = opening[:1]
    for prompts in areas.values():
        prioritized.extend(prompts[:1])
    return prioritized + opening[1:] + [prompt for prompts in areas.values()
                                        for prompt in prompts[1:]] + extra_witnesses


def _distinct(items):
    unique = []
    for item in items:
        if item not in unique:
            unique.append(item)
    return unique


class Forkpoint:
    def start(self, resume, repos, job_description, build_results, mode):
        self.job = requirements(read_text(job_description["path"]))
        self.projects = prepare(read_text(resume["text_path"]), repos,
                                {build["repo"]: build for build in build_results}, self.job)
        self.turns = []
        self.bank = _question_bank(self.projects, self.job)
        self.witness_follow_up = None
        matched = sum(project.repo is not None for project in self.projects)
        return {
            "summary": (f"{len(self.projects)} projects are listed below. "
                        f"{matched} have supplied repository matches. Start with the source-backed plan."),
            "projects": [project.description for project in self.projects],
            "plan": [{"area": area, "focus": focus} for area, focus in PLAN.items()],
        }

    def _next(self):
        if len(self.turns) >= QUESTION_LIMIT:
            return None
        previous = {turn.question for turn in self.turns}
        if self.witness_follow_up and self.witness_follow_up.question not in previous:
            return self.witness_follow_up
        return next((prompt for prompt in self.bank if prompt.question not in previous), None)

    def suggest(self):
        prompt = self._next()
        if prompt:
            return prompt.reply()
        return {"question": None, "reason": ("The 10-question budget is exhausted."
                                            if len(self.turns) >= QUESTION_LIMIT else
                                            "The source-grounded questions are exhausted.")}

    def asked(self, question):
        if len(self.turns) >= QUESTION_LIMIT:
            raise ValueError("Question limit reached")
        if self.turns and not self.turns[-1].assessment:
            raise ValueError("Record the previous answer first")
        candidates = ([self.witness_follow_up] if self.witness_follow_up else []) + self.bank
        prompt = next((item for item in candidates if item.question == question), None)
        if prompt is None and (match := RETURN_QUESTION.fullmatch(question.strip())):
            matches = [item for item in self.bank if item.witness
                       and not item.witness.branch_only
                       and item.witness.function == match[1] and item.witness.argument == int(match[2])]
            if len(matches) == 1:
                prompt = matches[0]
        self.turns.append(Turn(question, prompt))
        self.witness_follow_up = None
        return {}

    def record(self, candidate_answer):
        if not self.turns or self.turns[-1].assessment:
            raise ValueError("No asked question is awaiting an answer")
        number = len(self.turns)
        turn = self.turns[-1]
        answer = candidate_answer.strip(" \t\r\n")
        quote = answer[:256].rstrip(" \t\r\n")
        prompt = turn.prompt
        witness = prompt.witness if prompt else None
        if quote.strip():
            turn.evidence.append({"type": "answer", "turn": number, "quote": quote})
        if not answer:
            turn.assessment = f"Turn {number} has no answer to assess."
        elif witness and prompt.check_guard and (observed := witness.check_guard(answer)) is not None:
            turn.evidence.insert(0, witness.evidence)
            turn.status = "verified" if observed else "contradicted"
            turn.assessment = (f"Turn {number} identifies the committed comparison." if observed else
                               f"Turn {number} gives a comparison that differs from the committed guard.")
        elif (witness and not prompt.check_guard
              and (observed := prediction(answer, witness.branch_only)) is not None):
            turn.evidence.insert(0, witness.evidence)
            expected = (type(witness.expected), witness.expected)
            alternative = (type(witness.alternative), witness.alternative)
            observation = "whether the branch runs" if witness.branch_only else "the return value"
            if observed == expected:
                turn.status = "verified"
                turn.assessment = f"Turn {number} correctly predicts {observation} at the boundary."
            else:
                turn.status = "contradicted"
                result = (f"the guard evaluates to {witness.expected!r}" if witness.branch_only else
                          f"the body returns {witness.expected!r}")
                turn.assessment = f"Turn {number} gives a different prediction from source, where {result}."
            if observed in (expected, alternative):
                self.witness_follow_up = Prompt(
                    f"In {prompt.project}, which comparison on line {witness.start} of "
                    f"`{witness.source.path}` determines {observation}?",
                    ("The previous prediction matched the alternative reading of the boundary."
                     if observed == alternative else
                     "The prediction matches the source; identify the comparison that produces it."),
                    "understanding", prompt.project, (witness.evidence, *turn.evidence[-1:]),
                    witness, check_guard=True,
                )
        elif prompt:
            turn.assessment = f"Turn {number} needs review against the referenced source."
            turn.evidence = [*prompt.evidence, *turn.evidence]
        else:
            turn.assessment = f"Turn {number} needs review for the question the interviewer asked."
        follow_up = self._next()
        return {"assessment": turn.assessment, "follow_up": follow_up.question if follow_up else None,
                "evidence": turn.evidence}

    def notes(self):
        result = {"verified": [], "contradicted": [], "unclear": []}
        for turn in self.turns:
            if turn.assessment:
                result[turn.status].append({"text": turn.assessment, "evidence": turn.evidence})
        return result

    def report(self):
        def unassessed():
            return {"level": None, "evidence": []}

        understanding = unassessed()
        for prediction_turn, guard_turn in zip(self.turns, self.turns[1:]):
            prompts = prediction_turn.prompt, guard_turn.prompt
            if (prediction_turn.status == guard_turn.status == "verified"
                    and all(prompts) and not prompts[0].check_guard and prompts[1].check_guard
                    and prompts[0].witness == prompts[1].witness):
                understanding = {"level": 2, "evidence": _distinct(
                    prediction_turn.evidence + guard_turn.evidence)}
                break
        project_verdicts = []
        for project in self.projects:
            evidence = _distinct([item for turn in self.turns
                                  if turn.status in {"verified", "contradicted"} and turn.prompt
                                  and turn.prompt.project == project.name for item in turn.evidence])
            project_verdicts.append({"name": project.name, "repo": project.repo,
                                     "verdict": "Inconclusive", "evidence": evidence})
        return {
            "verdict": "Inconclusive",
            "summary": ("The supported checks assess specific code behavior. "
                        "Ownership, trade-off reasoning and job-fit levels require further evidence."),
            "evidence": _distinct([item for project in project_verdicts for item in project["evidence"]]),
            "projects": project_verdicts,
            "skills": {"ownership": unassessed(), "understanding": understanding,
                       "design_reasoning": unassessed()},
            "job_fit": [{"requirement": text, "level": None,
                         "evidence": [{"type": "job_description", "quote": quote}]}
                        for text, quote in self.job],
            "heuristics": [{"name": f"Job relevance for {project.name}",
                            "raw_value": project.relevance, "threshold": "No numeric cutoff",
                            "verdict": "More matched source signals move this project earlier.",
                            "source": "Initial preparation policy using fixed source patterns."}
                           for project in self.projects],
        }

    def rank(self, job_description, reports):
        return rank_reports(reports)


def rank_reports(reports):
    ownership = {"Author": 2, "Inconclusive": 1, "Not Author": 0}
    order = []
    for entry in reports:
        report = entry["report"]
        levels = [fit["level"] for fit in report["job_fit"] if fit["evidence"]]
        known = [level for level in levels if level is not None]
        score = sum(known)
        verdict = report["verdict"]
        if verdict != "Inconclusive" and not report["evidence"]:
            verdict = "Inconclusive"
        uncertain = len(known) < len(report["job_fit"]) or verdict == "Inconclusive"
        reason = f"The report has {len(known)} evidenced job-fit levels totaling {score} and ownership {verdict}."
        if uncertain:
            reason += " Unresolved evidence could change this placement."
        order.append(((-score, -ownership[verdict], entry["candidate"]),
                      {"candidate": entry["candidate"], "reason": reason}))
    order.sort(key=lambda item: item[0])
    return {"ranking": [entry for _, entry in order]}
