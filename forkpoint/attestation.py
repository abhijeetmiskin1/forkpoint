"""in-toto Statement v1 behavioral attestations and tamper-evident integrity verification."""

import argparse
import hashlib
import json
from pathlib import Path
import sys

from . import __version__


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


def verify_payload_integrity(payload: dict) -> dict:
    """Auto-detect and verify either an audit report or a ClaimCertificate payload."""
    if "audit_sha256" in payload:
        return {"kind": "audit_report", **verify_audit_integrity(payload)}
    if "certificate_sha256" in payload:
        return {"kind": "claim_certificate", **verify_certificate_integrity(payload)}
    return {"kind": "unknown", "valid": False, "recorded_sha256": "", "expected_sha256": ""}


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
            "verifier": {"name": "Forkpoint", "version": __version__, "execution_mode": "zero_execution_static"},
            "integrity_verified": integrity["valid"],
            "languages": report.get("languages", []),
            "files_indexed": report.get("files_indexed", 0),
            "summary": report.get("summary", {}),
            "scorecard": report.get("scorecard", {}),
        },
    }


def main():
    parser = argparse.ArgumentParser(description="Verify SHA-256 integrity of a Forkpoint audit report or ClaimCertificate.")
    parser.add_argument("artifact", type=Path, help="Path to a Forkpoint JSON audit report or ClaimCertificate")
    args = parser.parse_args()
    payload = json.loads(args.artifact.read_text(encoding="utf-8"))
    result = verify_payload_integrity(payload)
    print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
    sys.exit(0 if result["valid"] else 2)


if __name__ == "__main__":
    main()
