# Security Policy

## Threat Model & Core Safeguards
Forkpoint is designed to audit untrusted Git repositories **offline** and with **zero execution** of candidate code:

- **Zero Candidate Execution**: Candidate source files are never imported, compiled into executable code, or invoked. All analysis operates on bounded ASTs and static pattern/state models.
- **Isolated Git Plumbing**: `forkpoint/repository.py` reads committed blobs via an isolated temporary `--git-dir` view with `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_ALLOW_PROTOCOL=""`, `GIT_NO_LAZY_FETCH=1`, `O_NOFOLLOW`, and explicit rejection of `objects/info/alternates` and symlinks.
- **Zero Runtime Dependencies**: `forkpoint/` uses Python 3.11+ standard library modules and `git` only (`dependencies = []`, enforced by AST checks in CI).
- **Strict Dashboard CSP**: Generated HTML dashboards enforce `default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'` with zero external network calls, CDNs, or telemetry.
- **Cryptographic Integrity**: Audit outputs are sealed with canonical ASCII SHA-256 digests (`audit_sha256`) and support `in-toto Statement v1` / `DSSE` HMAC-SHA256 verification via `forkpoint-attest` (SLSA `0/1/2` exit codes and explicit `UNVERIFIED_SIGNATURE` warnings).
- **Input & Resource Bounds**: Blobs are capped at `64 KiB` (`MAX_BLOB`), indexed files at `48` (`MAX_SOURCES`), Git ref inputs (`--diff-base`) reject leading `-`, `..`, whitespace, and non-ASCII, and deeply nested ASTs abstain cleanly.

## Known Security Limitations
- Forkpoint is a static verifier; it cannot detect runtime-only bugs, dynamic `eval`/`exec` payloads, or vulnerabilities outside its modeled language constructs, and abstains rather than guessing.
- Static ReDoS detection (`forkpoint/redos_audit.py`) uses structural heuristics and does not perform full NFA ambiguity analysis.
- Local HTML dashboards store reviewer triage notes in browser `localStorage` scoped to the audit SHA-256 prefix; do not store secrets in reviewer notes.

## Reporting a Vulnerability
Do **not** open a public GitHub issue for security vulnerabilities.

1. Use GitHub's **Private Vulnerability Reporting** (Security Advisories) on `https://github.com/abhijeetmiskin1/forkpoint` if enabled, or contact the repository maintainer directly.
2. Include a minimal reproduction (target command, input fixture, Python/OS version, and observed vs. expected behavior).
3. Maintainers aim to acknowledge reports within 7 days and coordinate a fix before public disclosure.
