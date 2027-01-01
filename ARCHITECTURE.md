# Forkpoint Architecture

Forkpoint is an **offline, zero-execution behavioral verification engine** built purely on Python 3.11+ standard library modules and `git` plumbing (`dependencies = []`, `NON_STDLIB_IMPORTS: []`).

## High-Level Dataflow

```text
Committed Git Tree (main)
   │
   ▼  forkpoint/repository.py
   │  Isolated temp --git-dir view (GIT_CONFIG_NOSYSTEM=1, O_NOFOLLOW,
   │  MAX_BLOB=64 KiB, MAX_SOURCES=48, optional --diff-base ref filter)
   ▼
Immutable Source Snapshots
   ├──► forkpoint/witness.py             Python AST boundary & len() witnesses
   ├──► forkpoint/language_semantics.py  Go, Rust, TS, JS, Java, C boundary witnesses
   ├──► forkpoint/stateful.py            Finite-state transition witnesses
   ├──► forkpoint/invariants.py          Idempotence, commutativity & reachability proofs
   ├──► forkpoint/composition.py         Cross-function guard composition witnesses
   ├──► forkpoint/chronograph.py         First-parent Git commit behavioral regressions
   ├──► forkpoint/contracts.py           Declarative JSON behavioral contract checker
   ├──► forkpoint/unicode_audit.py       Trojan Source (CVE-2021-42574 / CVE-2021-42694)
   └──► forkpoint/redos_audit.py         Static ReDoS catastrophic backtracking scanner
   │
   ▼  forkpoint/audit.py + forkpoint/baseline.py
   │  Canonical ASCII JSON + SHA-256 seal (audit_sha256) + Health Score + Policy Gate
   ▼
Outputs & Integrations
   ├──► JSON / SARIF 2.1.0 / in-toto v1 + DSSE / SV-COMP 2.0 YAML
   ├──► Self-contained HTML Dashboard (strict CSP: default-src 'none')
   ├──► PR Markdown / Mermaid / CSV / SVG Badge & Share Card / Regression Tests (.py)
   ├──► forkpoint/attestation.py         SLSA 0/1/2 offline verifier (forkpoint-attest)
   └──► forkpoint/mcp_server.py          9-tool JSON-RPC 2.0 stdio MCP server
```

## Trust Boundaries & Invariants
1. **Zero Candidate Execution**: Candidate code is never imported, `eval`'d, `exec`'d, or executed. Every analyzer operates on bounded text or Python `ast` trees with graceful abstention on unsupported constructs or recursion bombs.
2. **Git Isolation**: `repository.py` opens only the object database (`GIT_OBJECT_DIRECTORY`) inside a fresh temporary `--git-dir`, ignoring candidate `.git/config`, hooks, remotes, filters, and working-tree files.
3. **Deterministic Sealing**: `audit_sha256` hashes canonical ASCII JSON (`sort_keys=True, separators=(",", ":"), allow_nan=False`), excluding non-deterministic `telemetry`.
4. **Offline Dashboard**: `render_audit_html()` embeds all JSON/SARIF/in-toto/Markdown/Mermaid/CSV payloads inline with mixed-case `</script` escaping and strict `default-src 'none'` CSP.
