"""Evidence-based skill and ranking policy for the official report format."""

from dataclasses import dataclass
import re


@dataclass(frozen=True)
class SkillAssessment:
    level: int | None = None
    evidence: tuple[dict, ...] = ()

    def reply(self):
        return {"level": self.level, "evidence": list(self.evidence)}


_LANGUAGE = re.compile(r"(?<!\w)(c(?:\+\+|#)?|python|javascript|typescript|java|rust|golang|sql)(?!\w)",
                       re.I)


def _language_applies(requirement, language):
    explicit = {match.casefold() for match in _LANGUAGE.findall(requirement)}
    if re.search(r"\bGo\b", requirement):
        explicit.add("golang")
    return not explicit or explicit == {language.casefold()}


def trace_requirement(requirement, stateful, language="Python"):
    """A narrow, auditable link between an assessed witness and a job criterion."""
    text = requirement.casefold()
    # A single trace cannot establish implementation, rationale or adaptation skills.
    if re.search(r"\b(?:writ\w*|implement\w*|build\w*|design\w*|adapt\w*|develop\w*|"
                 r"architect\w*|debug\w*|test\w*|deploy\w*|optimi[sz]\w*|why|concurren\w+)\b", text):
        return False
    if not _language_applies(requirement, language):
        return False
    if not re.search(r"\b(?:trace|explain|read|predict|understand|reason)\w*\b", text):
        return False
    if stateful:
        return re.search(r"\bstate transitions?\b|\bstate machines?\b", text) is not None
    return re.search(r"\bcontrol flow\b|\bguards?\b|\bboundary conditions?\b", text) is not None


def adaptation_requirement(requirement):
    text = requirement.casefold()
    return (_language_applies(requirement, "Python")
            and re.search(r"\b(?:adapt|adjust|modify|change)\b", text) is not None
            and re.search(r"\b(?:threshold|boundary)\b", text) is not None
            and re.search(r"\b(?:design\w*|architect\w*|concurren\w*|distributed|"
                          r"deploy\w*|optimi[sz]\w*)\b", text) is None)


@dataclass(frozen=True)
class RankingDecision:
    levels: tuple[int | None, ...]
    ownership: str

    @property
    def score(self):
        return sum(level for level in self.levels if level is not None)

    @property
    def unknown(self):
        return self.levels.count(None)


def _paired(evidence, requirement=None):
    types = {item.get("type") for item in evidence}
    if "answer" not in types or not {"code", "commit"} & types:
        return False
    return requirement is None or any(
        item.get("type") == "job_description" and item.get("quote") == requirement
        for item in evidence
    )


def rank_reports(reports, job=()):
    definitions = dict(job)
    if not definitions:
        definitions = {fit["requirement"]: None for entry in reports
                       for fit in entry["report"]["job_fit"]}
    group = {}
    for entry in reports:
        report = entry["report"]
        known = {}
        for fit in report["job_fit"]:
            name, level = fit["requirement"], fit["level"]
            if (name in definitions and type(level) is int and 1 <= level <= 4
                    and _paired(fit["evidence"], definitions[name])):
                known.setdefault(name, set()).add(level)
        levels = tuple(next(iter(known[name])) if len(known.get(name, ())) == 1 else None
                       for name in sorted(definitions))
        verdict = report["verdict"] if _paired(report["evidence"]) else "Inconclusive"
        group.setdefault(entry["candidate"], set()).add(RankingDecision(levels, verdict))

    ownership_order = {"Author": 2, "Inconclusive": 1, "Not Author": 0}
    order = []
    for candidate, decisions in group.items():
        conflict = len(decisions) > 1
        decision = next(iter(decisions)) if not conflict else RankingDecision(
            (None,) * len(definitions), "Inconclusive"
        )
        known_count = len(definitions) - decision.unknown
        if conflict:
            reason = "Conflicting reports for this candidate leave fit and ownership unresolved."
        else:
            reason = (f"The reports establish {known_count} job-fit levels totaling {decision.score} "
                      f"with ownership {decision.ownership}.")
            if decision.unknown or decision.ownership == "Inconclusive":
                reason += " Unresolved evidence could change this placement."
        key = (-decision.score, -ownership_order[decision.ownership], candidate)
        order.append((key, {"candidate": candidate, "reason": reason}))
    return {"ranking": [entry for _, entry in sorted(order, key=lambda item: item[0])]}
