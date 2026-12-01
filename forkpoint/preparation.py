"""Parse resume and job sections and attach committed source evidence."""

from dataclasses import dataclass
from pathlib import Path
import re

from .repository import LANGUAGES, Snapshot, snapshot


BULLET = re.compile(r"^(?:[-*•]|\d+[.)])\s+(.+)$")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
PROJECT_SECTION = re.compile(r"(?:selected |personal |technical )?projects", re.I)
URL = re.compile(r"https?://[^\s)>\]]+")
TITLE_END = re.compile(r"\s+[-–—|]\s+|\s+\([^()]*\d{4}[^()]*\)\s*$")
REQUIREMENTS = re.compile(
    r"requirements|qualifications|what you bring|required skills|preferred skills", re.I
)
SIGNALS = {
    "Python": (r"\bpython\b", r"\.py$"),
    "JavaScript": (r"\b(?:javascript|node(?:\.js)?)\b", r"\.(?:js|mjs)$"),
    "Java": (r"\bjava\b", r"\.java$"),
    "automated tests": (r"\btest(?:s|ed|ing)?\b", r"(?:^|/)(?:test[^/]*|__tests__)(?:/|$)"),
    "SQL": (r"\bsql(?:ite)?\b", r"\b(?:sqlite3|SELECT\s+.+\s+FROM|CREATE\s+TABLE)\b"),
    "HTTP APIs": (r"\b(?:https?|rest|apis?)\b", r"\b(?:http\.server|HttpServer|createServer)\b"),
    "storage": (r"\b(?:stor(?:age|ing|e)|database|persistence)\b",
                r"\b(?:sqlite3|fs\.writeFile|Files\.write|fwrite|json\.dump)\b"),
}


@dataclass(frozen=True)
class Project:
    name: str
    repo: str | None
    description: dict
    sources: Snapshot
    anchor: dict | None
    relevance: int


def _heading(line):
    match = HEADING.fullmatch(line.strip())
    return (len(match[1]), match[2]) if match else None


def _project_name(line):
    title = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
    title = URL.sub("", title).strip(" #:*|–—-()")
    return TITLE_END.split(title, maxsplit=1)[0].strip(" #:*|–—-()")


def _key(text):
    return re.sub(r"[^a-z0-9]", "", text.casefold())


def _entries(text, repos):
    lines = text.splitlines()
    names = {_key(repo["name"]): repo for repo in repos}
    links = {repo["url"].rstrip("/").removesuffix(".git"): repo
             for repo in repos if repo["url"]}
    projects = []
    used = set()
    active = None
    current = None
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        heading = _heading(line)
        title = heading[1] if heading else stripped
        if PROJECT_SECTION.fullmatch(title.rstrip(":")):
            active = heading[0] if heading else 0
            current = None
            continue
        if active is not None and (
            (heading and heading[0] <= active) or
            (active == 0 and re.fullmatch(
                r"(?:EDUCATION|EXPERIENCE|WORK EXPERIENCE|SKILLS|TECHNICAL SKILLS|"
                r"ACHIEVEMENTS|ACTIVITIES|CERTIFICATIONS|AWARDS|INTERESTS):?", title, re.I
            ))
        ):
            active = current = None
            continue
        link = URL.search(line)
        bullet = BULLET.match(stripped)
        if active is not None and bullet and current and not link:
            current["claims"].append((bullet[1], stripped))
            continue
        name = _project_name(title)
        repo = links.get(link[0].rstrip("/").removesuffix(".git")) if link else None
        if repo is None:
            repo = names.get(_key(name))
        if not name and link and current and not current["claims"]:
            if repo and current["repo"] is None and repo["name"] not in used:
                current["repo"] = repo
                used.add(repo["name"])
            continue
        if not name or (active is None and repo is None):
            continue
        if repo and repo["name"] in used:
            continue
        if active is not None and line[:1].isspace() and not heading and not link and not repo:
            continue
        current = {"name": name, "repo": repo, "claims": []}
        projects.append(current)
        if repo:
            used.add(repo["name"])
    projects.extend({"name": repo["name"], "repo": repo, "claims": []}
                    for repo in repos if repo["name"] not in used)
    return projects


def requirements(text):
    lines = text.splitlines()
    found = []
    section = None
    structured = False
    for line in lines:
        heading = _heading(line)
        if heading:
            level, title = heading
            if section is not None and level <= section:
                section = None
            if REQUIREMENTS.search(title):
                structured = True
                section = level
        elif section is not None:
            found.append(line)
    selected = found if structured else lines
    entries = {}
    previous = None
    for line in selected:
        match = BULLET.fullmatch(line.strip())
        if match:
            previous = (match[1], line.strip())
            entries[previous[0]] = previous[1]
        elif previous and line[:1].isspace() and line.strip():
            wording, quote = previous
            entries.pop(wording)
            previous = (f"{wording} {line.strip()}", f"{quote} {line.strip()}")
            entries[previous[0]] = previous[1]
        else:
            previous = None
    return list(entries.items())


def _anchor(source):
    for line, content in enumerate(source.text.split("\n"), 1):
        if content.strip() and not content.lstrip().startswith(("#", "//", "/*", "*")):
            return source.evidence(line)
    return None


def _relevance(sources, job):
    found = {}
    for label, (job_pattern, code_pattern) in SIGNALS.items():
        requirement = next((quote for text, quote in job if re.search(job_pattern, text, re.I)), None)
        if requirement is None:
            continue
        for source in sources:
            if re.search(code_pattern, source.path, re.I):
                evidence = _anchor(source)
            elif label in {"SQL", "HTTP APIs", "storage"}:
                evidence = next(
                    (source.evidence(number) for number, line in enumerate(source.text.split("\n"), 1)
                     if not line.lstrip().startswith(("#", "//", "/*", "*")) and
                     re.search(code_pattern, line, re.I)), None
                )
            else:
                evidence = None
            if evidence:
                found[label] = (evidence, {"type": "job_description", "quote": requirement})
                break
    return found


def prepare(resume, repos, builds, job):
    projects = []
    used_names = set()
    for entry in _entries(resume, repos):
        name = entry["name"]
        repo = entry["repo"]
        repo_name = repo["name"] if repo else None
        if name in used_names:
            base = name
            number = 2
            while name in used_names:
                name = f"{base} ({number})"
                number += 1
        used_names.add(name)
        index = snapshot(repo) if repo else Snapshot()
        anchors = [evidence for source in index.sources if (evidence := _anchor(source))]
        code = [item for item in anchors if Path(item["path"]).suffix.lower() in LANGUAGES]
        anchor = next(iter(code or anchors), None)
        languages = sorted({LANGUAGES[Path(item["path"]).suffix.lower()] for item in code})
        build = builds.get(repo_name)
        relevance = _relevance(index.sources, job)
        statements = []
        if anchor:
            statements.append({
                "text": f"Committed source is available in {anchor['path']}.",
                "evidence": [anchor],
            })
        for label, evidence in relevance.items():
            statements.append({"text": f"Indexed source has a signal relevant to {label}.",
                               "evidence": list(evidence)})
        if build:
            statements.append({
                "text": f"The supplied build exited with status {build['build_exit_code']}.",
                "evidence": [{"type": "build", "repo": repo_name}],
            })
            if build["status"] == "success":
                statements.append({
                    "text": f"The supplied run exited with status {build['run_exit_code']}.",
                    "evidence": [{"type": "build", "repo": repo_name}],
                })
        overview = "No committed source was available for the initial review."
        if languages:
            overview = f"Indexed committed source in {', '.join(languages)}."
        description = {
            "name": name, "repo": repo_name, "overview": overview,
            "relevance": (f"Source signals for {', '.join(relevance)}." if relevance
                          else "The initial index found no supported match to a listed requirement."),
            "build_status": build["status"] if build else "unknown",
            "claims": [{"claim": claim, "status": "unverifiable",
                        "evidence": [{"type": "resume", "quote": quote}]}
                       for claim, quote in entry["claims"]],
            "statements": statements,
        }
        projects.append(Project(name, repo_name, description, index, anchor, len(relevance)))
    return sorted(projects, key=lambda project: (-project.relevance, project.name.casefold(), project.name))
