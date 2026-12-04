"""Ground a claimed contribution scope without inferring the contributor's identity."""

from dataclasses import dataclass
import re


_CLAIM = re.compile(
    r"I\s+(implemented|wrote|tested|maintained|designed|integrated|documented|deployed)\s+"
    r"(?:(?:the|a)\s+)?(?:(function|module|class|tests? for)\s+)?"
    r"(`[\w.$/-]{1,128}`|[\w.$/-]{1,128})"
    r"(?:\s+in\s+(`[\w.$/-]{1,180}`|[\w.$/-]{1,180}))?", re.I,
)
_KINDS = {
    "implemented": "implementation", "wrote": "implementation", "tested": "testing",
    "maintained": "maintenance", "designed": "design", "integrated": "integration",
    "documented": "documentation", "deployed": "deployment",
}
_DECLARATIONS = frozenset({
    "class", "constant", "entry-point declaration", "enum", "function", "interface",
    "record", "state field", "struct", "test",
})
_TYPED_DECLARATIONS = {
    "class": frozenset({"class"}),
    "function": frozenset({"entry-point declaration", "function", "test"}),
    "module": frozenset(),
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
    if len(quote) > 220 or not (claim := _CLAIM.fullmatch(quote.removesuffix("."))):
        return None
    verb, qualifier, entity, path = claim.groups()
    entity = entity.strip("`")
    path = path.strip("`") if path else None
    qualifier = qualifier.casefold() if qualifier else ""
    kind = "testing" if qualifier in {"test for", "tests for"} else _KINDS[verb.casefold()]
    declarations = _TYPED_DECLARATIONS.get(qualifier, _DECLARATIONS)
    matches = (
        symbol.evidence for symbol in project.intelligence.symbols
        if symbol.name == entity and symbol.kind in declarations
        and (path is None or symbol.source.path == path)
    )
    # Multiple declarations of one name are deliberately left unresolved.
    unique = tuple({(ref["path"], ref["start_line"], ref["end_line"]): ref
                    for ref in matches}.values())
    refs = unique if len(unique) == 1 else ()
    if not unique and path is None and qualifier in {"", "module"}:
        source = next((item for item in project.sources.sources if item.path == entity), None)
        if source:
            refs = (source.evidence(1),)
    return ContributionScope(project.name, kind, entity, quote, refs)
