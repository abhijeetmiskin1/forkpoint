"""in-toto Statement v1 behavioral attestations and tamper-evident integrity verification."""

import hashlib
import json


INTOTO_STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
FORKPOINT_PREDICATE_TYPE = "urn:forkpoint:attestation:behavioral-audit:v1"


def _canonical_sha256(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def verify_audit_integrity(report: dict) -> dict:
    """Recompute the canonical SHA-256 digest of an audit report to detect tampering."""
    recorded = report.get("audit_sha256", "")
    body = {k: v for k, v in report.items() if k not in {"audit_sha256", "telemetry"}}
    expected = _canonical_sha256(body)
    return {
        "valid": bool(recorded) and recorded == expected,
        "recorded_sha256": recorded,
        "expected_sha256": expected,
    }


def verify_certificate_integrity(cert: dict) -> dict:
    """Recompute the canonical SHA-256 digest of a ClaimCertificate dict."""
    recorded = cert.get("certificate_sha256", "")
    body = {k: v for k, v in cert.items() if k != "certificate_sha256"}
    expected = _canonical_sha256(body)
    return {
        "valid": bool(recorded) and recorded == expected,
        "recorded_sha256": recorded,
        "expected_sha256": expected,
    }


def to_intoto_statement(report: dict) -> dict:
    """Wrap a verified Forkpoint behavioral audit report in an in-toto Statement v1 envelope."""
    integrity = verify_audit_integrity(report)
    revision = str(report.get("revision", ""))
    digest = {"sha256": report.get("audit_sha256", integrity["expected_sha256"])}
    if len(revision) in {40, 64}:
        digest["gitCommit"] = revision
    return {
        "_type": INTOTO_STATEMENT_TYPE,
        "subject": [{
            "name": str(report.get("repo", "unknown")),
            "digest": digest,
        }],
        "predicateType": FORKPOINT_PREDICATE_TYPE,
        "predicate": {
            "verifier": {"name": "Forkpoint", "version": "2.3.0", "execution_mode": "zero_execution_static"},
            "integrity_verified": integrity["valid"],
            "languages": report.get("languages", []),
            "files_indexed": report.get("files_indexed", 0),
            "summary": report.get("summary", {}),
            "scorecard": report.get("scorecard", {}),
        },
    }
