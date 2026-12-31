# Forkpoint API & Protocol Test Matrix

## 1. MCP Stdio Server (`forkpoint/mcp_server.py`) — JSON-RPC 2.0

| Method / Tool | Test Case | Expected Behavior | Observed Result | Status |
|---|---|---|---|---|
| `initialize` | Standard MCP handshake | Returns protocol version, serverInfo, `tools` capability | Valid JSON-RPC 2.0 response | PASS |
| `notifications/initialized` | Notification without `id` | Zero stdout response (strict JSON-RPC 2.0) | `None` (no output) | PASS |
| `notifications/cancelled` | Notification without `id` | Zero stdout response | `None` (no output) | PASS |
| Non-dict payload | Raw array/primitive JSON | Error `-32600 Invalid Request` | `-32600` returned | PASS |
| `tools/list` | Enumerate registered tools | Returns all 9 tools with JSON schemas | 9 tools returned | PASS |
| `forkpoint_audit_repo` | Audit 2-commit temp Git repo | Returns `status=audited`, SHA-256, health score | `status=audited` | PASS |
| `forkpoint_verify_claim` | Verify behavioral claim against repo | Returns `status=verified` / falsified witness | `status=verified` | PASS |
| `forkpoint_export_tests` | Export pytest regression suite | Returns `status=exported` + test source | `status=exported` | PASS |
| `forkpoint_diff_history` | Analyze Git commit history | Returns `status=analyzed` + regression delta | `status=analyzed` | PASS |
| `forkpoint_export_selfplay` | Export DPO/GRPO preference pairs | Returns `status=exported` | `status=exported` | PASS |
| `forkpoint_verify_patch` | Compare candidate patch behavior | Returns `status=divergent` on mutated patch | `status=divergent` | PASS |
| `forkpoint_check_contract` | Temporal contract verification | Returns contract check verdict (`abstained` when target schema unmatched) | `status=abstained` | PASS |
| `forkpoint_synthesize_repair` | CEGIS repair synthesis | Returns repair candidate or `abstained` when no violation | `status=abstained` | PASS |
| `forkpoint_verify_integrity` | Verify SHA-256 & in-toto attestation | Returns `valid: true` on unmodified bundle | `valid: True` | PASS |

## 2. CLI Surface (`audit`, `baseline`, `present`, `demo`)

| Command | Case | Exit Code | Status |
|---|---|---|---|
| `forkpoint.audit --format json/html/sarif/intoto/markdown/mermaid/badge/card/csv` | All 9 formats on `/Users/abhijeetmiskin/AppData/IICPC` | `0` | PASS |
| `forkpoint.baseline diff base.json head.json --fail-on-new` | Identical baseline vs head | `0` | PASS |
| `forkpoint.baseline diff base.json head.json --fail-on-new` | Malformed JSON input | `1` (clean error) | PASS |
| `forkpoint.baseline init-ci` | Generate GitHub Actions workflow YAML | `0` | PASS |
| `forkpoint.present` (all 5 formats) | Render from audit JSON | `0` | PASS |
| `forkpoint.demo --out <dir>` | Generate 6-artifact showcase bundle | `0` | PASS |
