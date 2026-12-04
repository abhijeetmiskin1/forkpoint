"""Resolve assessment citations against interview-local committed snapshots and answers."""

from dataclasses import dataclass

from .claims import CandidateProposition


@dataclass(frozen=True)
class EvidenceRecord:
    group: str
    status: str
    proposition: CandidateProposition | None
    references: tuple[dict, ...]


class EvidenceLedger:
    def __init__(self, projects, job=()):
        self._lines = {
            (source.repo, source.path): len(source.text.removesuffix("\n").split("\n"))
            for project in projects for source in project.sources.sources
        }
        self._commits = {
            (head["repo"], head["commit"])
            for project in projects if (head := project.sources.head)
        }
        self._job_quotes = {quote for _, quote in job}
        self._answers = {}
        self.records = {}

    def capture(self, turn, answer):
        self._answers[turn] = answer

    def add(self, turn, group, status, proposition, refs):
        record = self.resolve(turn, group, status, proposition, refs)
        self.records[turn] = record
        return record

    def resolve(self, turn, group, status, proposition, refs):
        quote = proposition.quote if proposition else None
        if quote:
            refs = (*refs, {"type": "answer", "turn": turn, "quote": quote})
        valid = tuple(ref for ref in refs if self._resolves(ref))
        types = {ref["type"] for ref in valid}
        current_answer = any(ref["type"] == "answer" and ref["turn"] == turn for ref in valid)
        if status in {"verified", "contradicted"} and ("code" not in types or not current_answer):
            status = "unclear"
        return EvidenceRecord(group, status, proposition, valid)

    def _resolves(self, ref):
        kind = ref.get("type")
        if kind == "code":
            repo, path = ref.get("repo"), ref.get("path")
            start, end = ref.get("start_line"), ref.get("end_line")
            if not isinstance(repo, str) or not isinstance(path, str):
                return False
            return type(start) is type(end) is int and 1 <= start <= end <= self._lines.get((repo, path), 0)
        if kind == "commit":
            return (ref.get("repo"), ref.get("commit")) in self._commits
        if kind == "answer":
            quote = ref.get("quote")
            return isinstance(quote, str) and bool(quote.strip()) and quote in self._answers.get(ref.get("turn"), "")
        return kind == "job_description" and ref.get("quote") in self._job_quotes
