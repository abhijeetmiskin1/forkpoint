"""Separate optional online candidate sourcing pipeline (IICPC +10 bonus track).

Design invariants (matching doc/Forkpoint.md Section 2 & 6.10):
1. Strictly separate from the offline `forkpoint` interview/verification core.
2. Concrete-requirement gate: rejects overly vague job descriptions.
3. Permitted public API only (GitHub REST API v3) when `--online` is explicitly passed;
   no scraping, no private data, no automated outreach.
4. Fairness by construction: strips identity, location, institution, email, bio, and
   follower counts before scoring; ranks strictly on verifiable public technical evidence.
5. Deterministic & permutation-invariant ranking with explicit uncertainty disclosures.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
import urllib.parse
import urllib.request


KNOWN_LANGUAGES = {
    "python": "Python",
    "rust": "Rust",
    "go": "Go",
    "golang": "Go",
    "typescript": "TypeScript",
    "javascript": "JavaScript",
    "java": "Java",
    "c++": "C++",
    "cpp": "C++",
    "c": "C",
    "sql": "SQL",
}

KNOWN_DOMAINS = (
    "static analysis",
    "compiler",
    "ast",
    "distributed systems",
    "consensus",
    "rate limiter",
    "caching",
    "database",
    "storage engine",
    "networking",
    "grpc",
    "http",
    "cryptography",
    "security",
    "formal verification",
    "model checking",
    "testing",
    "ci/cd",
    "docker",
    "kubernetes",
    "linux",
    "concurrency",
    "async",
    "api",
    "cli",
    "machine learning",
    "pytorch",
    "inference",
)

REDACTED_IDENTITY_FIELDS = (
    "name",
    "full_name",
    "email",
    "location",
    "company",
    "school",
    "university",
    "bio",
    "followers",
    "avatar_url",
    "twitter_username",
)


@dataclass(frozen=True)
class RequirementSpec:
    status: str
    languages: tuple[str, ...]
    domains: tuple[str, ...]
    rejection_reason: str | None = None

    def to_dict(self) -> dict:
        data = {
            "status": self.status,
            "languages": list(self.languages),
            "domains": list(self.domains),
            "total_concrete_signals": len(self.languages) + len(self.domains),
        }
        if self.rejection_reason:
            data["rejection_reason"] = self.rejection_reason
        return data


def extract_requirements(job_description: str) -> RequirementSpec:
    """Extract concrete technical requirements or reject overly vague descriptions."""
    text = (job_description or "").strip()
    if len(text) < 20:
        return RequirementSpec(
            status="rejected_vague",
            languages=(),
            domains=(),
            rejection_reason="Job description is too short to contain verifiable technical requirements.",
        )

    lowered = text.lower()
    found_langs: list[str] = []
    for token, canonical in sorted(KNOWN_LANGUAGES.items()):
        pattern = rf"(?<![a-z0-9_+#]){re.escape(token)}(?![a-z0-9_+#])"
        if re.search(pattern, lowered) and canonical not in found_langs:
            found_langs.append(canonical)

    found_domains: list[str] = []
    for domain in KNOWN_DOMAINS:
        pattern = rf"(?<![a-z0-9_]){re.escape(domain)}(?![a-z0-9_])"
        if re.search(pattern, lowered) and domain not in found_domains:
            found_domains.append(domain)

    found_langs.sort()
    found_domains.sort()

    if not found_langs or (len(found_langs) + len(found_domains)) < 2:
        return RequirementSpec(
            status="rejected_vague",
            languages=tuple(found_langs),
            domains=tuple(found_domains),
            rejection_reason=(
                "Job description is too vague: specify at least one target programming language "
                "and at least two concrete technical requirements (languages or systems domains)."
            ),
        )

    return RequirementSpec(
        status="accepted",
        languages=tuple(found_langs),
        domains=tuple(found_domains),
    )


def _strip_personal_fields(record: dict) -> tuple[dict, list[str]]:
    """Remove protected or irrelevant personal attributes before any scoring."""
    stripped: list[str] = []
    cleaned = {}
    for key, value in record.items():
        if key.lower() in REDACTED_IDENTITY_FIELDS:
            stripped.append(key)
        else:
            cleaned[key] = value
    if isinstance(cleaned.get("owner"), dict):
        owner_clean = {}
        for key, value in cleaned["owner"].items():
            if key.lower() in REDACTED_IDENTITY_FIELDS:
                stripped.append(f"owner.{key}")
            else:
                owner_clean[key] = value
        cleaned["owner"] = owner_clean
    return cleaned, sorted(set(stripped))


def fetch_github_public_candidates(
    spec: RequirementSpec,
    *,
    max_results: int = 10,
    timeout: float = 10.0,
) -> list[dict]:
    """Query the official public GitHub Search Repositories API (opt-in online only)."""
    if spec.status != "accepted":
        return []
    terms = [f"language:{spec.languages[0]}"]
    if spec.domains:
        terms.append(spec.domains[0])
    terms.append("archived:false")
    query = urllib.parse.urlencode({
        "q": " ".join(terms),
        "sort": "updated",
        "order": "desc",
        "per_page": str(max(1, min(max_results, 20))),
    })
    url = f"https://api.github.com/search/repositories?{query}"
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Forkpoint-Bonus-Sourcing/2.4",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, headers=headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        raise RuntimeError(f"GitHub public API request failed: {exc}") from exc

    records: list[dict] = []
    for item in payload.get("items", []):
        if not isinstance(item, dict) or item.get("private"):
            continue
        owner = item.get("owner") or {}
        records.append({
            "candidate_id": f"gh:{item.get('full_name', '')}",
            "repo_url": item.get("html_url", ""),
            "language": item.get("language") or "",
            "description": item.get("description") or "",
            "topics": item.get("topics") or [],
            "has_license": bool(item.get("license")),
            "has_tests_hint": any(
                t in {"testing", "ci", "verification", "benchmark"}
                for t in (item.get("topics") or [])
            ),
            "pushed_at": item.get("pushed_at") or "",
            "owner": {"type": owner.get("type", "")},
        })
    return records


def evaluate_candidates(spec: RequirementSpec, raw_candidates: list[dict]) -> dict:
    """Deterministically verify and rank candidates on technical evidence only."""
    if spec.status != "accepted":
        return {
            "status": "rejected_vague",
            "requirements": spec.to_dict(),
            "ranking": [],
            "fairness_audit": {
                "identity_fields_redacted": [],
                "outreach_performed": False,
                "private_data_accessed": False,
            },
        }

    all_redacted: set[str] = set()
    scored: list[dict] = []
    req_langs_lower = {lang.lower() for lang in spec.languages}

    for raw in raw_candidates:
        if not isinstance(raw, dict):
            continue
        rec, redacted = _strip_personal_fields(raw)
        all_redacted.update(redacted)

        cid = str(rec.get("candidate_id") or rec.get("repo_url") or "").strip()
        if not cid:
            continue

        repo_lang = str(rec.get("language") or "").strip()
        lang_match = repo_lang.lower() in req_langs_lower

        corpus = " ".join([
            str(rec.get("description") or ""),
            " ".join(str(t) for t in (rec.get("topics") or [])),
            str(rec.get("readme_excerpt") or ""),
        ]).lower()

        matched_domains = sorted(
            domain for domain in spec.domains
            if re.search(rf"(?<![a-z0-9_]){re.escape(domain)}(?![a-z0-9_])", corpus)
        )

        # Transparent, declared additive evidence score (0..100).
        lang_points = 40 if lang_match else 0
        domain_points = (
            round(40 * (len(matched_domains) / len(spec.domains)))
            if spec.domains else 40
        )
        hygiene_points = (10 if rec.get("has_license") else 0) + (10 if rec.get("has_tests_hint") else 0)
        total_score = lang_points + domain_points + hygiene_points

        evidence = []
        if lang_match:
            evidence.append(f"language:{repo_lang}")
        for domain in matched_domains:
            evidence.append(f"domain:{domain}")
        if rec.get("has_license"):
            evidence.append("hygiene:public_license")
        if rec.get("has_tests_hint"):
            evidence.append("hygiene:tests_or_ci_signal")

        uncertainty = ["public_metadata_only_source_not_yet_audited_by_forkpoint"]
        if not matched_domains and spec.domains:
            uncertainty.append("no_domain_keyword_evidence_in_public_metadata")
        if not lang_match:
            uncertainty.append("primary_repo_language_differs_from_target")

        scored.append({
            "candidate_id": cid,
            "repo_url": str(rec.get("repo_url") or ""),
            "evidence_score": total_score,
            "matched_language": repo_lang if lang_match else None,
            "matched_domains": matched_domains,
            "evidence": evidence,
            "uncertainty": uncertainty,
            "reason": (
                f"Matched {len(matched_domains)}/{len(spec.domains)} target domains"
                f"{' and primary language ' + repo_lang if lang_match else ' without primary language match'} "
                f"(score {total_score}/100; public metadata only, pending Forkpoint offline audit)."
            ),
        })

    # Strict deterministic, permutation-invariant ordering:
    # 1) higher evidence_score, 2) more matched_domains, 3) stable lexicographic candidate_id.
    scored.sort(key=lambda item: (-item["evidence_score"], -len(item["matched_domains"]), item["candidate_id"]))

    return {
        "status": "ok",
        "requirements": spec.to_dict(),
        "heuristics": {
            "language_match_weight": 40,
            "domain_coverage_weight": 40,
            "repo_hygiene_weight": 20,
            "tie_breaker": "lexicographic_candidate_id",
        },
        "fairness_audit": {
            "identity_fields_redacted": sorted(all_redacted),
            "outreach_performed": False,
            "private_data_accessed": False,
        },
        "ranking": scored,
    }


def run_sourcing_pipeline(
    job_description: str,
    *,
    online: bool = False,
    fixture_candidates: list[dict] | None = None,
    max_results: int = 10,
) -> dict:
    """Run the isolated bonus sourcing pipeline end-to-end."""
    spec = extract_requirements(job_description)
    if spec.status != "accepted":
        return evaluate_candidates(spec, [])

    if fixture_candidates is not None:
        candidates = fixture_candidates
        source_mode = "offline_fixture"
    elif online:
        candidates = fetch_github_public_candidates(spec, max_results=max_results)
        source_mode = "github_public_api"
    else:
        return {
            "status": "offline_mode_requires_fixture_or_online_flag",
            "requirements": spec.to_dict(),
            "ranking": [],
            "fairness_audit": {
                "identity_fields_redacted": [],
                "outreach_performed": False,
                "private_data_accessed": False,
            },
        }

    result = evaluate_candidates(spec, candidates)
    result["source_mode"] = source_mode
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bonus_sourcing.sourcing",
        description="Forkpoint optional +10 bonus public candidate sourcing pipeline (isolated from offline core).",
    )
    parser.add_argument("--jd", required=True, help="Path to job description text file (or inline text if --inline-jd).")
    parser.add_argument("--inline-jd", action="store_true", help="Treat --jd as raw job description text.")
    parser.add_argument("--fixture", help="Path to offline JSON list of public candidate records.")
    parser.add_argument("--online", action="store_true", help="Allow opt-in query to official public GitHub REST API.")
    parser.add_argument("--max-results", type=int, default=10, help="Maximum public records to fetch (1..20).")
    parser.add_argument("--out", help="Optional JSON output path.")
    args = parser.parse_args(argv)

    jd_text = args.jd if args.inline_jd else Path(args.jd).read_text(encoding="utf-8")
    fixture_data = None
    if args.fixture:
        fixture_data = json.loads(Path(args.fixture).read_text(encoding="utf-8"))

    result = run_sourcing_pipeline(
        jd_text,
        online=args.online,
        fixture_candidates=fixture_data,
        max_results=args.max_results,
    )
    encoded = json.dumps(result, indent=2, sort_keys=False)
    if args.out:
        Path(args.out).write_text(encoded + "\n", encoding="utf-8")
    else:
        print(encoded)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
