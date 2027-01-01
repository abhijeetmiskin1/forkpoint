"""in-toto Statement v1 behavioral attestations, DSSE signing envelopes, and tamper-evident verification."""

import argparse
import base64
import hashlib
import hmac
import json
import os
from pathlib import Path
import sys

from . import __version__


INTOTO_STATEMENT_TYPE = "https://in-toto.io/Statement/v1"
INTOTO_DSSE_PAYLOAD_TYPE = "application/vnd.in-toto+json"
FORKPOINT_PREDICATE_TYPE = "urn:forkpoint:attestation:behavioral-audit:v1"


def _canonical_bytes(payload: dict) -> bytes:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return canonical.encode("ascii")


def _canonical_sha256(payload: dict) -> str:
    return hashlib.sha256(_canonical_bytes(payload)).hexdigest()


def _dsse_pae(payload_type: str, payload_bytes: bytes) -> bytes:
    """Compute DSSE Pre-Authentication Encoding (PAE)."""
    pt = payload_type.encode("ascii")
    return b"DSSEv1 " + str(len(pt)).encode("ascii") + b" " + pt + b" " + str(len(payload_bytes)).encode("ascii") + b" " + payload_bytes


def verify_audit_integrity(report: dict) -> dict:
    """Recompute the canonical SHA-256 digest of an audit report to detect tampering."""
    recorded = report.get("audit_sha256", "")
    body = {k: v for k, v in report.items() if k not in {"audit_sha256", "telemetry"}}
    expected = _canonical_sha256(body)
    return {
        "valid": bool(recorded) and hmac.compare_digest(str(recorded), expected),
        "recorded_sha256": recorded,
        "expected_sha256": expected,
    }


def verify_certificate_integrity(cert: dict) -> dict:
    """Recompute the canonical SHA-256 digest of a ClaimCertificate dict."""
    recorded = cert.get("certificate_sha256", "")
    body = {k: v for k, v in cert.items() if k != "certificate_sha256"}
    expected = _canonical_sha256(body)
    return {
        "valid": bool(recorded) and hmac.compare_digest(str(recorded), expected),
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
            "verifier": {"name": "Forkpoint", "version": __version__, "execution_mode": "zero_execution_static"},
            "integrity_verified": integrity["valid"],
            "languages": report.get("languages", []),
            "files_indexed": report.get("files_indexed", 0),
            "summary": report.get("summary", {}),
            "scorecard": report.get("scorecard", {}),
        },
    }


def sign_intoto_dsse(statement: dict, key: bytes, *, keyid: str = "forkpoint-hmac-sha256") -> dict:
    """Sign an in-toto Statement v1 in a standard DSSE envelope using HMAC-SHA256."""
    if not key:
        raise ValueError("Signing key must be non-empty.")
    payload_bytes = _canonical_bytes(statement)
    pae = _dsse_pae(INTOTO_DSSE_PAYLOAD_TYPE, payload_bytes)
    sig = base64.b64encode(hmac.new(key, pae, hashlib.sha256).digest()).decode("ascii")
    return {
        "payloadType": INTOTO_DSSE_PAYLOAD_TYPE,
        "payload": base64.b64encode(payload_bytes).decode("ascii"),
        "signatures": [{"keyid": keyid, "sig": sig}],
    }


def verify_intoto_dsse(envelope: dict, key: bytes) -> dict:
    """Verify a DSSE-signed in-toto Statement v1 envelope using constant-time HMAC-SHA256."""
    payload_type = envelope.get("payloadType", "")
    payload_b64 = envelope.get("payload", "")
    signatures = envelope.get("signatures")
    if (
        payload_type != INTOTO_DSSE_PAYLOAD_TYPE
        or not isinstance(payload_b64, str)
        or not payload_b64
        or not isinstance(signatures, list)
        or not signatures
        or not key
    ):
        return {"valid": False, "reason": "Malformed DSSE envelope or missing key."}
    try:
        payload_bytes = base64.b64decode(payload_b64.encode("ascii"), validate=True)
        statement = json.loads(payload_bytes.decode("utf-8"))
    except Exception:
        return {"valid": False, "reason": "Invalid base64 or JSON DSSE payload."}
    if not isinstance(statement, dict):
        return {"valid": False, "reason": "Invalid DSSE statement payload (expected object)."}
    pae = _dsse_pae(payload_type, payload_bytes)
    expected_sig = base64.b64encode(hmac.new(key, pae, hashlib.sha256).digest()).decode("ascii")
    matched_keyid = next(
        (
            entry.get("keyid", "")
            for entry in signatures
            if isinstance(entry, dict) and hmac.compare_digest(str(entry.get("sig", "")), expected_sig)
        ),
        None,
    )
    return {
        "valid": matched_keyid is not None and statement.get("_type") == INTOTO_STATEMENT_TYPE,
        "keyid": matched_keyid,
        "statement_type": statement.get("_type"),
        "subject": statement.get("subject", []),
    }


def verify_patch_certificate_integrity(cert: dict) -> dict:
    """Recompute the canonical SHA-256 digest of a PatchCertificate dict."""
    recorded = cert.get("patch_certificate_sha256", "")
    body = {k: v for k, v in cert.items() if k != "patch_certificate_sha256"}
    expected = _canonical_sha256(body)
    return {
        "valid": bool(recorded) and hmac.compare_digest(str(recorded), expected),
        "recorded_sha256": recorded,
        "expected_sha256": expected,
    }


def verify_contract_report_integrity(report: dict) -> dict:
    """Recompute the canonical SHA-256 digest of a ContractReport dict."""
    recorded = report.get("contract_report_sha256", "")
    body = {k: v for k, v in report.items() if k != "contract_report_sha256"}
    expected = _canonical_sha256(body)
    return {
        "valid": bool(recorded) and hmac.compare_digest(str(recorded), expected),
        "recorded_sha256": recorded,
        "expected_sha256": expected,
    }


def verify_repair_certificate_integrity(cert: dict) -> dict:
    """Recompute the canonical SHA-256 digest of a RepairCertificate dict."""
    recorded = cert.get("repair_certificate_sha256", "")
    body = {k: v for k, v in cert.items() if k != "repair_certificate_sha256"}
    expected = _canonical_sha256(body)
    return {
        "valid": bool(recorded) and hmac.compare_digest(str(recorded), expected),
        "recorded_sha256": recorded,
        "expected_sha256": expected,
    }


def verify_payload_integrity(payload: dict, *, signing_key: bytes | None = None) -> dict:
    """Auto-detect and verify an audit report, ClaimCertificate, PatchCertificate, ContractReport, RepairCertificate, in-toto Statement, or DSSE envelope."""
    if not isinstance(payload, dict):
        return {"kind": "unknown", "valid": False, "reason": "Top-level JSON value must be an object.", "warnings": []}
    if payload.get("payloadType") == INTOTO_DSSE_PAYLOAD_TYPE and "signatures" in payload:
        res = verify_intoto_dsse(payload, signing_key or b"")
        warnings = ["UNVERIFIED_SIGNATURE"] if not signing_key else []
        return {"kind": "intoto_dsse", **res, "warnings": warnings}
    if payload.get("_type") == INTOTO_STATEMENT_TYPE and "predicate" in payload:
        pred = payload.get("predicate") or {}
        verified = bool(pred.get("integrity_verified")) and bool(payload.get("subject"))
        return {
            "kind": "intoto_statement",
            "valid": verified,
            "statement_type": payload.get("_type"),
            "subject": payload.get("subject", []),
            "warnings": ["UNVERIFIED_SIGNATURE"],
        }
    if "audit_sha256" in payload:
        return {"kind": "audit_report", **verify_audit_integrity(payload), "warnings": []}
    if "certificate_sha256" in payload:
        return {"kind": "claim_certificate", **verify_certificate_integrity(payload), "warnings": []}
    if "patch_certificate_sha256" in payload:
        return {"kind": "patch_certificate", **verify_patch_certificate_integrity(payload), "warnings": []}
    if "contract_report_sha256" in payload:
        return {"kind": "contract_report", **verify_contract_report_integrity(payload), "warnings": []}
    if "repair_certificate_sha256" in payload:
        return {"kind": "repair_certificate", **verify_repair_certificate_integrity(payload), "warnings": []}
    return {"kind": "unknown", "valid": False, "recorded_sha256": "", "expected_sha256": "", "warnings": []}


def main():
    parser = argparse.ArgumentParser(
        description="Verify SHA-256 or DSSE HMAC-SHA256 integrity of a Forkpoint audit report, ClaimCertificate, or in-toto envelope."
    )
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("artifact", type=Path, help="Path to a Forkpoint JSON artifact")
    parser.add_argument("--key-env", help="Environment variable holding the DSSE HMAC signing key")
    args = parser.parse_args()
    try:
        payload = json.loads(args.artifact.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        parser.error(f"Invalid artifact file '{args.artifact}': {exc}")
    if not isinstance(payload, dict):
        parser.error(f"Invalid artifact file '{args.artifact}': top-level JSON value must be an object")
    key = os.environ.get(args.key_env, "").encode("utf-8") if args.key_env else None
    if args.key_env and not key:
        parser.error(f"Environment variable '{args.key_env}' for --key-env is unset or empty")
    result = verify_payload_integrity(payload, signing_key=key)
    print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
    # SLSA verifier exit code convention: 0 = valid, 1 = verification failed / tampered, 2 = CLI usage/input error
    sys.exit(0 if result["valid"] else 1)


if __name__ == "__main__":
    main()
