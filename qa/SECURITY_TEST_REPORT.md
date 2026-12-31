# Forkpoint Security & Privacy Test Report

- **Date:** 2026-12-31
- **Scope:** Zero-execution guarantee, path traversal (`--authorized-root`), HTML/SVG XSS & script-breakout resistance, CSP enforcement, JSON-RPC / stdin protocol hardening, dependency surface.

## Verified Security Controls
1. **Zero Third-Party Dependencies:** AST import audit across all files in `forkpoint/` confirms `NON_STDLIB_IMPORTS: []`. Zero npm/PyPI supply-chain exposure.
2. **Path Traversal Protection:** Live MCP call `forkpoint_audit_repo(repo_path="/etc")` against `--authorized-root ..` returned `status: "unsupported"` (`Authorized committed Git main branch is unavailable.`) without reading or leaking host files.
3. **Strict Content Security Policy:** Generated HTML dashboards enforce `default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'`. Zero outbound network calls.
4. **XSS & Script Breakout Hardening:** Fixed **BUG-001** (mixed-case `</ScRiPt>` in embedded text blocks) and **BUG-003** (single-quote JS breakout in `downloadBlob` `onclick` handlers). Verified `escHtml()` escapes `<`, `>`, `&`, `"` in `#diff-modal`.
5. **Input Hardening (`__main__.py` & `mcp_server.py`):** Rejects `NaN`/`Infinity` JSON constants, invalid parameter types, oversized `>16 MB` lines, and non-dict JSON-RPC payloads (`-32600`).

## Outstanding Risks / Limitations
- Inline `script-src 'unsafe-inline'` is required for single-file offline HTML portability; mitigated by strict escaping of all interpolated data and `default-src 'none'`.
- Docker production build (`Dockerfile`) was inspected statically (`USER 65534:65534`, pinned digest `python:3.11.18-slim-trixie`) but not built live because Docker daemon is outside the local sandbox.
