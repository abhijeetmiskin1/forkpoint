# Changelog

All notable changes to Forkpoint are documented in this file.

## [2.4.0-rc.1] — Release Candidate (2027-01-01)

### Added
- **Zero-Execution Trojan Source & Homoglyph Detector** (`forkpoint/unicode_audit.py`): Detects Bidi overrides/isolates (`CVE-2021-42574`), zero-width characters, and mixed-script homoglyph identifiers (`CVE-2021-42694`) with explicit `\uXXXX` escaping in JSON and HTML cards; adds `--fail-on trojan_source`.
- **SV-COMP 2.0 YAML Witness Exporter** (`forkpoint/witness_yaml.py`): Pure-stdlib `--format witness-yaml` output following `format_version: "2.0"` with deterministic UUIDs, `input_file_hashes`, and `waypoint` entries.
- **Static ReDoS Catastrophic Backtracking Detector** (`forkpoint/redos_audit.py`): Zero-execution Python AST and polyglot (`Go`, `Rust`, `JS`, `TS`) regex scanner for nested quantifiers, overlapping alternations, and adjacent wildcards; adds `--fail-on redos`.
- **Incremental `--diff-base <rev>` Audit Mode** (`forkpoint/repository.py`, `forkpoint/audit.py`): Scopes all audit passes to files changed between `<rev>` and `HEAD` using Git flag-injection-safe ref validation.
- **SLSA-Compliant Offline Attestation Verifier** (`forkpoint/attestation.py` & `forkpoint-attest` CLI): Enforces exit codes `0` (valid), `1` (tampered/wrong key), `2` (CLI/JSON error) and emits `UNVERIFIED_SIGNATURE` warnings on unsigned `in-toto` statements and keyless DSSE envelopes.
- **SA-Fuzzer Metamorphic & AST Bomb Tests** (`tests/test_qa_hardening.py`): Verifies witness invariance under semantic-preserving mutations and graceful abstention on 1,500-depth AST bombs (`168/168` tests passing).
- **Release & CI Infrastructure**: `SECURITY.md`, `INSTALLATION.md`, `CONTRIBUTING.md`, `RELEASE.md`, GitHub Issue/PR templates, and Python `3.11`–`3.13` CI matrix with zero-dependency AST gate.

### Changed
- Hardened `forkpoint.audit` CLI error handling for malformed `--contracts`, invalid `--fail-on`, invalid `--out`, and unset `--sign-key-env` (zero Python tracebacks).
- Added `forkpoint-attest` script entry point and Python 3.13 classifier to `pyproject.toml`.

### Verified Baseline Capabilities (Carried Forward)
- Zero runtime dependencies (`dependencies = []`, `NON_STDLIB_IMPORTS: []`), zero candidate execution, deterministic SHA-256 sealing.
- Polyglot boundary witnesses (Python, Go, Rust, TypeScript, JavaScript, Java, C), stateful FSM/CEGIS/Chronograph invariants, cross-function composition, and 9-tool MCP stdio server.
- Self-contained offline interactive HTML dashboard (`F1`–`F26`, SVG Health Gauge, Hotspot Matrix, What-If Simulator, CI Policy Gate Simulator, offline baseline diff, keyboard-first triage).
