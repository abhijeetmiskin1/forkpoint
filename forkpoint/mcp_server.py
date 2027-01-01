"""Zero-dependency Model Context Protocol (MCP) JSON-RPC 2.0 server for AI coding agents."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from . import __version__
from .attestation import to_intoto_statement, verify_payload_integrity
from .audit import audit_repository
from .chronograph import analyze_history
from .contracts import check_repository_contract
from .export import export_regression_tests, verify_agent_claim
from .patch_gate import verify_patch
from .repair import synthesize_repository_repair
from .repository import snapshot
from .sarif import render_audit_sarif
from .selfplay import export_repo_selfplay_jsonl
from .witness_yaml import render_svcomp_witness_yaml


SERVER_INFO = {"name": "forkpoint-verifier", "version": __version__}
PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "forkpoint_audit_repo",
        "description": "Run a zero-execution behavioral audit on a committed Git repository (Python, JS, TS, Java, C, Go, Rust).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "format": {"type": "string", "enum": ["json", "sarif", "intoto", "witness-yaml"], "default": "json"},
                "diff_base": {"type": "string", "description": "Optional Git revision to scope audit to changed files"},
            },
            "required": ["repo_path"],
        },
    },
    {
        "name": "forkpoint_verify_claim",
        "description": "Deterministically verify or refute a behavioral claim about a committed function (Python, JS, TS, Java, C, Go, Rust) without executing code.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "source_path": {"type": "string"},
                "function": {"type": "string"},
                "claim_kind": {"type": "string", "enum": ["boundary_return", "state_trace", "idempotent", "commutative", "reachable"]},
                "argument": {},
                "initial": {},
                "events": {"type": "array"},
                "claimed_output": {},
            },
            "required": ["repo_path", "source_path", "function", "claim_kind"],
        },
    },
    {
        "name": "forkpoint_export_tests",
        "description": "Generate idiomatic regression test suites (Python, JS, TS, Java, C, Go, Rust) from validated committed witnesses.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "source_path": {"type": "string"},
            },
            "required": ["repo_path", "source_path"],
        },
    },
    {
        "name": "forkpoint_diff_history",
        "description": "Find the shortest behavioral regression sequence between committed main and its first parent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "source_path": {"type": "string"},
                "function": {"type": "string"},
            },
            "required": ["repo_path", "source_path"],
        },
    },
    {
        "name": "forkpoint_export_selfplay",
        "description": "Synthesize SHA-256-sealed SEQ/SINQ DPO/GRPO preference pairs from a committed Git repository.",
        "inputSchema": {
            "type": "object",
            "properties": {"repo_path": {"type": "string"}},
            "required": ["repo_path"],
        },
    },
    {
        "name": "forkpoint_verify_integrity",
        "description": "Cryptographically verify the canonical SHA-256 digest of an audit report, ClaimCertificate, PatchCertificate, ContractReport, RepairCertificate, or DSSE envelope.",
        "inputSchema": {
            "type": "object",
            "properties": {"payload": {"type": "object"}},
            "required": ["payload"],
        },
    },
    {
        "name": "forkpoint_verify_patch",
        "description": "Zero-execution pre-commit behavioral equivalence & regression firewall comparing a proposed candidate patch against committed Git HEAD across 7 languages.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "source_path": {"type": "string"},
                "candidate_text": {"type": "string"},
            },
            "required": ["repo_path", "source_path", "candidate_text"],
        },
    },
    {
        "name": "forkpoint_check_contract",
        "description": "Zero-execution temporal and behavioral contract model checker (safety, liveness, monotonicity, 7-language boundaries, algebraic invariants) against committed Git HEAD.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "contract": {"type": "object"},
            },
            "required": ["repo_path", "contract"],
        },
    },
    {
        "name": "forkpoint_synthesize_repair",
        "description": "Zero-execution deterministic CEGIS repair synthesizer that generates and formally verifies minimal unified-diff patches for violated behavioral contracts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "repo_path": {"type": "string"},
                "contract": {"type": "object"},
            },
            "required": ["repo_path", "contract"],
        },
    },
]


def _call_tool(name: str, arguments: dict, authorized_root: Path) -> dict:
    if name == "forkpoint_audit_repo":
        diff_base = arguments.get("diff_base")
        if diff_base is not None:
            ref_check = str(diff_base).strip()
            if not ref_check or ref_check.startswith("-") or ".." in ref_check or any(ch.isspace() for ch in ref_check):
                raise ValueError(f"Invalid diff_base revision: {diff_base!r}")
            diff_base = ref_check
        report = audit_repository(arguments["repo_path"], authorized_root=authorized_root, diff_base=diff_base)
        fmt = arguments.get("format", "json")
        if fmt == "sarif":
            return render_audit_sarif(report)
        if fmt == "intoto":
            return to_intoto_statement(report)
        if fmt == "witness-yaml":
            return {"format": "witness-yaml", "yaml": render_svcomp_witness_yaml(report)}
        return report
    if name == "forkpoint_export_selfplay":
        pairs = export_repo_selfplay_jsonl(arguments["repo_path"], authorized_root=authorized_root)
        return {"status": "exported", "count": len(pairs), "pairs": pairs}
    if name == "forkpoint_verify_integrity":
        return verify_payload_integrity(arguments["payload"])
    if name == "forkpoint_check_contract":
        return check_repository_contract(arguments["repo_path"], arguments["contract"], authorized_root=authorized_root)
    if name == "forkpoint_synthesize_repair":
        return synthesize_repository_repair(arguments["repo_path"], arguments["contract"], authorized_root=authorized_root)
    if name == "forkpoint_verify_patch":
        repo = Path(arguments["repo_path"]).absolute()
        committed = snapshot({"name": repo.name, "path": str(repo)}, authorized_root=authorized_root)
        baseline = next((s for s in committed.sources if s.path == arguments["source_path"]), None)
        if not committed.head or baseline is None:
            return {"status": "abstained", "reason": "Committed baseline source file not found within authorized root."}
        return verify_patch(baseline, arguments["candidate_text"], committed.head["commit"]).to_dict()
    if name == "forkpoint_verify_claim":
        repo = Path(arguments["repo_path"]).absolute()
        committed = snapshot({"name": repo.name, "path": str(repo)}, authorized_root=authorized_root)
        source = next((s for s in committed.sources if s.path == arguments["source_path"]), None)
        if not committed.head or source is None:
            return {"status": "abstained", "reason": "Committed source file not found within authorized root."}
        cert = verify_agent_claim(
            source, committed.head["commit"],
            function=arguments["function"],
            claim_kind=arguments["claim_kind"],
            argument=arguments.get("argument"),
            initial=arguments.get("initial"),
            events=tuple(arguments.get("events") or ()),
            claimed_output=arguments.get("claimed_output"),
        )
        return cert.to_dict()
    if name == "forkpoint_export_tests":
        repo = Path(arguments["repo_path"]).absolute()
        committed = snapshot({"name": repo.name, "path": str(repo)}, authorized_root=authorized_root)
        source = next((s for s in committed.sources if s.path == arguments["source_path"]), None)
        if not committed.head or source is None:
            return {"status": "unsupported", "code": ""}
        return {
            "status": "exported",
            "revision": committed.head["commit"],
            "code": export_regression_tests(source, committed.head["commit"]),
        }
    if name == "forkpoint_diff_history":
        repo = Path(arguments["repo_path"]).absolute()
        result = analyze_history(
            {"name": repo.name, "path": str(repo)}, arguments["source_path"],
            authorized_root=authorized_root, function=arguments.get("function"),
        )
        return asdict(result)
    raise ValueError(f"Unknown tool: {name}")


def handle_message(message: dict, authorized_root: Path) -> dict | None:
    """Process one MCP JSON-RPC 2.0 request and return a response dict (or None for notifications)."""
    if not isinstance(message, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    method = message.get("method")
    if "id" not in message or (isinstance(method, str) and method.startswith("notifications/")):
        return None
    req_id = message.get("id")
    params = message.get("params") or {}
    try:
        if method == "ping":
            result = {}
        elif method == "initialize":
            result = {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            }
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            payload = _call_tool(params["name"], params.get("arguments") or {}, authorized_root)
            result = {
                "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, allow_nan=False)}],
                "isError": False,
            }
        else:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}
        return {"jsonrpc": "2.0", "id": req_id, "result": result}
    except Exception as exc:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}


def build_client_config(authorized_root: Path) -> dict:
    """Generate a ready-to-paste MCP client configuration block for Claude Desktop, Cursor, or Windsurf."""
    project_root = Path(__file__).resolve().parent.parent
    return {
        "mcpServers": {
            "forkpoint": {
                "command": sys.executable,
                "args": ["-m", "forkpoint.mcp_server", "--authorized-root", str(authorized_root.absolute())],
                "env": {"PYTHONPATH": str(project_root)},
            }
        }
    }


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("--authorized-root", type=Path, required=True)
    parser.add_argument(
        "--print-config",
        action="store_true",
        help="Print ready-to-paste MCP client JSON config for Claude Desktop / Cursor / Windsurf and exit",
    )
    args = parser.parse_args()
    auth_root = args.authorized_root.absolute()
    if args.print_config:
        print(json.dumps(build_client_config(auth_root), indent=2, ensure_ascii=True))
        return
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
        else:
            reply = handle_message(message, auth_root)
        if reply is not None:
            print(json.dumps(reply, ensure_ascii=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
