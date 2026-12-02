"""Ground a claimed contribution scope without inferring the contributor's identity."""

from dataclasses import dataclass
import re


_CLAIM = re.compile(
    r"I\s+(implemented|wrote|tested|maintained|designed|integrated|documented|deployed)\s+"
    r"(?:(?:the|a)\s+)?(?:(?:function|module|class|tests? for)\s+)?"
    r"`?([\w.$/-]{1,128})`?\.?", re.I,
)
_KINDS = {
    "implemented": "implementation", "wrote": "implementation", "tested": "testing",
    "maintained": "maintenance", "designed": "design", "integrated": "integration",
    "documented": "documentation", "deployed": "deployment",
}


@dataclass(frozen=True)
class ContributionScope:
    project: str
    kind: str
    entity: str
    quote: str
    code_refs: tuple[dict, ...]


def contribution_scope(project, answer):
    quote = answer.strip()
    if len(quote) > 220 or not (claim := _CLAIM.fullmatch(quote)):
        return None
    entity = claim[2].rstrip(".")
    kind = _KINDS[claim[1].lower()]
    if re.search(r"\btests? for\b", claim[0], re.I):
        kind = "testing"
    matches = tuple(symbol.evidence for symbol in project.intelligence.symbols if symbol.name == entity)
    # Multiple declarations of one name are deliberately left unresolved.
    unique = tuple({(ref["path"], ref["start_line"], ref["end_line"]): ref
                    for ref in matches}.values())
    refs = unique if len(unique) == 1 else ()
    if not unique:
        source = next((item for item in project.sources.sources if item.path == entity), None)
        if source:
            refs = (source.evidence(1),)
    return ContributionScope(project.name, kind, entity, quote, refs)
