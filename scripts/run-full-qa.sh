#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PY="${PYTHON:-/opt/homebrew/bin/python3.11}"
if [ ! -x "$PY" ]; then
  PY="$(command -v python3)"
fi

echo "==> 1. Bytecode compile check (forkpoint + tests)"
"$PY" -m compileall -q forkpoint tests

echo "==> 2. Stdlib-only zero-dependency AST verification"
"$PY" - << 'EOF'
import ast, sys
from pathlib import Path
stdlib = set(sys.stdlib_module_names)
bad = []
for py in sorted(Path("forkpoint").rglob("*.py")):
    tree = ast.parse(py.read_text(encoding="utf-8"), filename=str(py))
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                top = a.name.split(".")[0]
                if top not in stdlib and top != "forkpoint":
                    bad.append((str(py), top))
        elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
            top = n.module.split(".")[0]
            if top not in stdlib and top != "forkpoint":
                bad.append((str(py), top))
assert not bad, f"Non-stdlib imports detected: {bad}"
print("NON_STDLIB_IMPORTS: []")
EOF

echo "==> 3. Full unit, integration, security & JSC live-DOM test suite"
"$PY" -m unittest discover -s tests -q

echo "==> 4. Directive 06 semantic audit benchmark"
"$PY" -m benchmarks.directive06_semantic_audit --engine .

echo "==> 5. Live CLI end-to-end smoke (audit all formats + baseline diff + init-ci + demo)"
TMPDIR_QA="$(mktemp -d)"
trap 'rm -rf "$TMPDIR_QA"' EXIT
"$PY" -m forkpoint.audit . --authorized-root .. --format json --out "$TMPDIR_QA/audit.json"
"$PY" -m forkpoint.audit . --authorized-root .. --format html --out "$TMPDIR_QA/audit.html"
"$PY" -m forkpoint.audit . --authorized-root .. --format sarif --out "$TMPDIR_QA/audit.sarif"
"$PY" -m forkpoint.audit . --authorized-root .. --format intoto --out "$TMPDIR_QA/audit.intoto.json"
"$PY" -m forkpoint.audit . --authorized-root .. --format markdown --out "$TMPDIR_QA/audit.md"
"$PY" -m forkpoint.audit . --authorized-root .. --format mermaid --out "$TMPDIR_QA/audit.mmd"
"$PY" -m forkpoint.audit . --authorized-root .. --format badge --out "$TMPDIR_QA/badge.svg"
"$PY" -m forkpoint.audit . --authorized-root .. --format card --out "$TMPDIR_QA/card.svg"
"$PY" -m forkpoint.audit . --authorized-root .. --format csv --out "$TMPDIR_QA/audit.csv"
"$PY" -m forkpoint.baseline diff "$TMPDIR_QA/audit.json" "$TMPDIR_QA/audit.json" --fail-on-new >/dev/null
"$PY" -m forkpoint.baseline init-ci --repo-name forkpoint --out "$TMPDIR_QA/ci.yml"
"$PY" -m forkpoint.demo --out "$TMPDIR_QA/demo.html" --markdown "$TMPDIR_QA/demo.md" --card "$TMPDIR_QA/demo-card.svg"

echo "==> 6. Live MCP stdio protocol & notification compliance check"
"$PY" - << 'EOF'
import json, subprocess, sys
msgs = [
    json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}),
    json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
    json.dumps({"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 1}}),
    json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
    json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
]
p = subprocess.run([sys.executable, "-m", "forkpoint.mcp_server", "--authorized-root", ".."],
                   input="\n".join(msgs) + "\n", capture_output=True, text=True, check=True)
replies = [json.loads(l) for l in p.stdout.splitlines() if l.strip()]
assert len(replies) == 3, f"Expected 3 responses (notifications silent), got {len(replies)}: {replies}"
assert [r["id"] for r in replies] == [1, 2, 3]
assert len(replies[2]["result"]["tools"]) == 9
print("MCP_STDIO_OK: 3 responses, 2 notifications silent, 9 tools registered")
EOF

echo "==> FULL QA PASSED"
