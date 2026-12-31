# Forkpoint Runtime Baseline

- **Repository**: `/Users/abhijeetmiskin/AppData/IICPC`
- **Branch**: `main`
- **Verified Commit**: `b193c54` (hardening pass + QA runner)
- **Host OS**: macOS ARM64 (Apple Silicon)
- **Python Runtime**: `/opt/homebrew/bin/python3.11` (Python 3.11.18, stdlib-only)
- **External Runtime Dependencies**: `0` (`NON_STDLIB_IMPORTS: []` verified by AST scan)
- **Network Dependency During Analysis**: `0` (100% offline, zero-execution static analysis)
- **Git Dependency**: System `git` CLI (read-only history & diff inspection)
- **Browser Engine Verified**: Apple Safari (native macOS desktop browser) + macOS JavaScriptCore (`osascript -l JavaScript`)

## Entry Points Verified

| Entry Point | Transport / Mode | Status |
|---|---|---|
| `python3.11 -m forkpoint.audit` | CLI (9 formats: `json`, `html`, `sarif`, `intoto`, `markdown`, `mermaid`, `badge`, `card`, `csv` + `--fail-on`, `--out`, `--bundle-dir`) | PASS |
| `python3.11 -m forkpoint.baseline` | CLI (`diff --fail-on-new`, `init-ci`) | PASS |
| `python3.11 -m forkpoint.present` | CLI (5 formats: `markdown`, `mermaid`, `badge`, `card`, `csv`) | PASS |
| `python3.11 -m forkpoint.demo` | CLI (zero-config 6-artifact showcase bundle) | PASS |
| `python3.11 -m forkpoint.mcp_server` | JSON-RPC 2.0 over stdio (9 MCP tools) | PASS |
| `python3.11 -m forkpoint` | Asysment AI Interviewer stdio protocol | PASS |
| `scripts/run-full-qa.sh` | Master QA verification runner | PASS |
