"""Parse resume and job sections and attach committed source evidence."""

from dataclasses import dataclass, field
from collections import Counter
import re
from urllib.parse import urlsplit

from .repo_intelligence import REQUIREMENT_SIGNALS, RepositoryIntelligence, inspect_repository
from .repository import Snapshot, snapshot


BULLET = re.compile(r"^(?:[-*•]|\d+[.)])\s+(.+)$")
HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*$")
PROJECT_SECTION = re.compile(r"(?:(?:selected|personal|technical|academic|notable|software) )?projects", re.I)
OTHER_SECTION = re.compile(
    r"(?:EDUCATION|EXPERIENCE|WORK EXPERIENCE|SKILLS|TECHNICAL SKILLS|ACHIEVEMENTS|"
    r"ACTIVITIES|CERTIFICATIONS|AWARDS|INTERESTS|PUBLICATIONS|VOLUNTEERING|REFERENCES):?", re.I,
)
URL = re.compile(r"https?://[^\s)>\]]+")
TITLE_END = re.compile(r"\s+[-–—|]\s+|\s+\([^()]*\d{4}[^()]*\)\s*$")
REQUIREMENTS = re.compile(r"requirements|qualifications|what you bring|required skills|preferred skills", re.I)
CLAIM_START = re.compile(
    r"(?:built|implemented|designed|added|wrote|developed|maintained|found|fixed|"
    r"created|tested|deployed|uses?|runs?|supports?|provides?)\b", re.I,
)


@dataclass(frozen=True)
class ResumeClaim:
    wording: str
    quote: str


@dataclass
class _Listing:
    name: str
    title: str
    links: list[str] = field(default_factory=list)
    claims: list[ResumeClaim] = field(default_factory=list)
    bullet_indent: int | None = None


@dataclass(frozen=True)
class RequirementMatch:
    requirement: str
    quote: str
    signal: str
    evidence: dict


@dataclass(frozen=True)
class Project:
    name: str
    repo: str | None
    description: dict
    sources: Snapshot
    anchor: dict | None
    relevance: int
    intelligence: RepositoryIntelligence = field(default_factory=RepositoryIntelligence)
    requirement_matches: tuple[RequirementMatch, ...] = ()


def _heading(line):
    match = HEADING.fullmatch(line.strip())
    return (len(match[1]), match[2]) if match else None


def _project_name(line):
    title = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", line)
    title = URL.sub("", title).strip(" #:*|–—-()")
    return TITLE_END.split(title, maxsplit=1)[0].strip(" #:*|–—-()")


def _key(text):
    return "".join(character for character in text.casefold() if character.isalnum())


def _link(value):
    try:
        parsed = urlsplit(value)
        if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
            return ""
        path = parsed.path.rstrip("/").removesuffix(".git")
        return parsed.hostname.casefold() + path
    except ValueError:
        return ""


def _alias(repo):
    return _key(_link(repo["url"]).rpartition("/")[2]) if "/" in _link(repo["url"]) else ""


def _entries(text, repos):
    known_names = {_key(repo["name"]) for repo in repos} | {_alias(repo) for repo in repos}
    known_links = {_link(repo["url"]) for repo in repos if repo["url"]}
    listings = []
    active = None
    current = None
    last_claim = False
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            last_claim = False
            continue
        heading = _heading(line)
        bullet = BULLET.fullmatch(stripped)
        title = heading[1] if heading else bullet[1] if bullet else stripped
        if PROJECT_SECTION.fullmatch(title.strip("* ").rstrip(":")):
            active = heading[0] if heading else 0
            current = None
            last_claim = False
            continue
        if active is not None and (
                (heading and heading[0] <= active) or OTHER_SECTION.fullmatch(title.strip("* "))):
            active = current = None
            last_claim = False
            continue

        links = [_link(link) for link in URL.findall(title)]
        links = [link for link in links if link]
        name = _project_name(title)
        if active is not None and current and links and not name:
            current.links.extend(links)
            last_claim = False
            continue
        name_match = _key(name) in known_names
        url_match = bool(set(links) & known_links)
        indent = len(line) - len(line.lstrip())
        is_action = CLAIM_START.match(title.strip("* "))
        next_bullet = (bullet and current and current.bullet_indent is not None
                       and indent <= current.bullet_indent and not is_action and not title.endswith("."))
        explicit_title = bool(heading or name_match or url_match or next_bullet
                              or (not is_action and title.startswith(("**", "["))))
        if active is None and not url_match:
            continue
        if current and active is not None and not explicit_title:
            if bullet or is_action:
                current.claims.append(ResumeClaim(title, stripped))
                last_claim = True
                continue
            if last_claim and line[:1].isspace():
                prior = current.claims[-1]
                current.claims[-1] = ResumeClaim(f"{prior.wording} {stripped}", f"{prior.quote}\n{line}")
                continue
        if name and not name.isspace() and (not bullet or not current or explicit_title):
            current = _Listing(name, title, links, bullet_indent=indent if bullet else None)
            listings.append(current)
        last_claim = False
    return listings


def requirements(text):
    lines = text.splitlines()
    found = []
    section = None
    structured = False
    for line in lines:
        heading = _heading(line)
        title = line.strip().rstrip(":")
        if not heading and REQUIREMENTS.fullmatch(title):
            heading = (0, title)
        elif not heading and title.casefold() in {"benefits", "about us", "about the role", "how to apply"}:
            heading = (0, title)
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


def _requirements_matches(intelligence, job):
    available = {**dict(intelligence.signals), **{symbol.name: symbol for symbol in intelligence.languages}}
    return tuple(
        RequirementMatch(wording, quote, label, available[label].evidence)
        for wording, quote in job for label, pattern in REQUIREMENT_SIGNALS.items()
        if label in available and re.search(pattern, wording, re.I)
    )


def _match_candidates(listing, repos, inventory):
    name = _key(listing.name)
    exact_url = [repo["name"] for repo in repos if _link(repo["url"]) in listing.links]
    if exact_url:
        return 3, exact_url
    # An explicit different link takes precedence over a coincidental repo name.
    if listing.links:
        return 0, []
    exact_name = [repo["name"] for repo in repos if name == _key(repo["name"])]
    if exact_name:
        return 2, exact_name
    aliases = [repo["name"] for repo in repos if name == _alias(repo)]
    if aliases:
        return 1, aliases

    # A source entity and a stated implementation language must both support a fallback.
    description = " ".join([listing.title, *(claim.wording for claim in listing.claims)])
    if len(name) < 5:
        return 0, []
    related = []
    for repo in repos:
        intelligence = inventory[repo["name"]][1]
        if (any(_key(symbol.name) == name and symbol.kind in {
                "class", "function", "entry-point declaration", "interface", "struct"
            } for symbol in intelligence.symbols) and any(
                symbol.name in REQUIREMENT_SIGNALS
                and re.search(REQUIREMENT_SIGNALS[symbol.name], description, re.I)
                for symbol in intelligence.languages
            )):
            related.append(repo["name"])
    return 0, related


def _associate(listings, repos, inventory):
    possibilities = [_match_candidates(listing, repos, inventory) for listing in listings]
    claims = {}
    for index, (priority, candidates) in enumerate(possibilities):
        if len(candidates) == 1:
            claims.setdefault(candidates[0], []).append((priority, index))
    owners = {}
    for repo, competing in claims.items():
        best = max(priority for priority, _ in competing)
        strongest = [index for priority, index in competing if priority == best]
        if len(strongest) == 1:
            owners[strongest[0]] = repo
    return [(listing, owners.get(index), "ambiguous" if candidates else "missing")
            for index, (listing, (_, candidates)) in enumerate(zip(listings, possibilities))]


def _verified_claim(claim, intelligence, build):
    """Only verify atomic assertions whose full wording matches a supported fact."""
    wording = claim.wording.rstrip(".")
    if re.fullmatch(r"(?:has|includes|contains) (?:automated |unit )?tests", wording, re.I):
        symbol = dict(intelligence.signals).get("automated tests")
        if symbol:
            return "verified", symbol.evidence
    declaration = re.fullmatch(r"(?:defines|declares|contains) (?:a |the )?(class|function) `?([\w$]+)`?", wording, re.I)
    if declaration:
        for symbol in intelligence.symbols:
            if (symbol.kind == declaration[1].lower() or
                    declaration[1].lower() == "function" and symbol.kind == "entry-point declaration"):
                if symbol.name == declaration[2]:
                    return "verified", symbol.evidence
    if build and re.fullmatch(r"(?:builds successfully|the build (?:passed|succeeded))", wording, re.I):
        status = "verified" if build["status"] == "success" else "contradicted"
        return status, {"type": "build", "repo": build["repo"]}
    if (build and build["status"] == "success" and type(build.get("run_exit_code")) is int
            and re.fullmatch(r"(?:runs successfully|the run (?:passed|succeeded))", wording, re.I)):
        status = "verified" if build["run_exit_code"] == 0 else "contradicted"
        return status, {"type": "build", "repo": build["repo"]}
    return "unverifiable", None


def _brief_claims(claims, intelligence, build):
    for claim in claims:
        status, proof = _verified_claim(claim, intelligence, build)
        evidence = [{"type": "resume", "quote": claim.quote}]
        if proof:
            evidence.append(proof)
        yield {"claim": claim.wording, "status": status, "evidence": evidence}


def _statements(index, intelligence, matches, build):
    found = []
    if intelligence.languages:
        found.append({"text": "Indexed committed source in " + ", ".join(
            symbol.name for symbol in intelligence.languages) + ".",
            "evidence": [symbol.evidence for symbol in intelligence.languages]})
    preferred = {"entry-point declaration", "class", "function", "struct", "interface"}
    declarations = [symbol for symbol in intelligence.symbols if symbol.kind in preferred]
    for symbol in declarations[:3]:
        found.append({"text": f"Committed source declares {symbol.kind} `{symbol.name}` in `{symbol.source.path}`.",
                      "evidence": [symbol.evidence]})
    for symbol in intelligence.documentation:
        found.append({"text": f"`{symbol.source.path}` provides documentation; its claims require source or runtime evidence.",
                      "evidence": [symbol.evidence]})
    if index.head:
        found.append({"text": "The checked source is pinned to the cited main-branch revision.",
                      "evidence": [index.head]})
    for match in matches:
        found.append({"text": f"Indexed source has a signal relevant to {match.signal}.",
                      "evidence": [match.evidence, {"type": "job_description", "quote": match.quote}]})
    if build:
        evidence = [{"type": "build", "repo": build["repo"]}]
        found.append({"text": f"The supplied build exited with status {build['build_exit_code']}.",
                      "evidence": evidence})
        if build["status"] == "success" and build.get("run_exit_code") is not None:
            found.append({"text": f"The supplied run exited with status {build['run_exit_code']}.",
                          "evidence": evidence})
    return found


def prepare(resume, repos, builds, job, *, authorized_root=None, deadline=None):
    inventory = {}
    for repo in repos:
        index = snapshot(repo, authorized_root=authorized_root, deadline=deadline)
        inventory[repo["name"]] = index, inspect_repository(index)
    associations = _associate(_entries(resume, repos), repos, inventory)
    used = {repo for _, repo, _ in associations if repo is not None}
    associations.extend((_Listing(repo["name"], repo["name"]), repo["name"], "supplied")
                        for repo in repos if repo["name"] not in used)
    projects = []
    names = Counter()
    for listing, repo_name, association in associations:
        names[listing.name] += 1
        name = listing.name
        if names[name] > 1:
            name += f" ({names[name]})"
            while names[name]:
                name += " (project)"
            names[name] += 1
        index, intelligence = inventory.get(repo_name, (Snapshot(), RepositoryIntelligence()))
        build = builds.get(repo_name)
        matches = _requirements_matches(intelligence, job)
        signals = tuple(dict.fromkeys(match.signal for match in matches))
        anchor = next((symbol.evidence for symbol in intelligence.symbols
                       if symbol.kind == "entry-point declaration"), None)
        if anchor is None:
            anchor = next((symbol.evidence for symbol in intelligence.symbols
                           if symbol.kind in {"function", "class", "struct", "interface"}), None)
        if anchor is None:
            anchor = next((symbol.evidence for symbol in intelligence.languages or intelligence.symbols), None)
        if not repo_name:
            overview = ("Repository association is ambiguous among the supplied inputs."
                        if association == "ambiguous" else "No repository could be matched to this resume project.")
        else:
            overview = ("Committed source is available for review." if anchor
                        else "The bounded index could not establish a committed source reference.")
            if association == "supplied":
                overview = f"Supplied repository without a confirmed resume association. {overview}"
            if intelligence.languages:
                overview = f"{overview} Indexed languages: {', '.join(symbol.name for symbol in intelligence.languages)}."
        description = {
            "name": name, "repo": repo_name, "overview": overview,
            "relevance": (f"Source signals for {', '.join(signals)}." if signals
                          else "The initial index found no supported match to a listed requirement."),
            "build_status": build["status"] if build else "unknown",
            "claims": list(_brief_claims(listing.claims, intelligence, build)),
            "statements": _statements(index, intelligence, matches, build),
        }
        projects.append(Project(name, repo_name, description, index, anchor, len(signals), intelligence, matches))
    return sorted(projects, key=lambda project: (-project.relevance, project.name.casefold(), project.name))
