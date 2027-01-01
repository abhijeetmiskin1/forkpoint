<p align="center">
  <img src="doc/assets/forkpoint-hero.svg" alt="Forkpoint Zero-Execution Behavioral Verification Platform" width="100%" />
</p>

<p align="center">
  <strong>Zero-Execution Behavioral Verification · Temporal Contract Model Checking · Deterministic CEGIS Repair · AI-Agent Firewall</strong>
</p>

<p align="center">
  <code>CI: GitHub Actions Behavioral Gate</code> ·
  <code>Runtime: Python 3.11–3.13 Stdlib + Git (Zero Deps)</code> ·
  <code>Tests: 172 / 172 PASS</code> ·
  <code>QA Score: 95 / 100</code> ·
  <code>Standards: SARIF 2.1.0 | SV-COMP 2.0 YAML | DSSE in-toto v1 | MCP</code>
</p>

---

**Forkpoint** is an offline, zero-execution behavioral verification engine and AI-interviewer platform built exclusively on the **Python 3.11 standard library and Git** — zero third-party packages, zero network calls, and zero candidate code execution.

It preserves full `A4` legacy compatibility with the **Asysment AI Interviewer** harness while extending into a complete **detect-to-fix static verification suite**: 7-language boundary witnesses, unbounded fixed-point temporal contract checking, deterministic CEGIS repair synthesis, pre-commit patch equivalence gating, DSSE-signed in-toto v1 attestations, SARIF 2.1.0 code scanning, an interactive offline HTML audit dashboard, and a 9-tool MCP server for AI coding agents.

## Architecture Overview

<p align="center">
  <img src="doc/assets/forkpoint-architecture.svg" alt="Forkpoint Detect-to-Fix Architecture" width="100%" />
</p>

## Key Highlights & Verified Benchmarks

| Capability | Module(s) | Measured Result / Guarantee |
| :--- | :--- | :--- |
| **Asysment AI Interviewer (`A4`)** | `forkpoint/interview.py`, `frontier.py` | 29/29 Directive 06 semantic audit (5.62 µs/case); Shannon EIG adaptive questioning |
| **7-Language Static Boundaries** | `forkpoint/witness.py`, `language_semantics.py` | Python, JS, TS, Java, C, token-lexed Go & Rust; strict abstention on `unsafe`/macros |
| **Unbounded Temporal Contracts** | `forkpoint/contracts.py` | Proves safety, liveness & monotonicity via inductive fixed-point closure (`FP008`) |
| **Deterministic CEGIS Repair** | `forkpoint/repair.py` | Synthesizes & proves minimal 1-line unified-diff fixes without running candidate code |
| **Pre-Commit Patch Firewall** | `forkpoint/patch_gate.py` | Detects boundary shifts, stateful divergences, invariant deltas & `verification_evasion` |
| **Batched Git I/O & Diff Scoping** | `forkpoint/repository.py`, `cache.py` | **6.45x faster** cold repo audit (847 ms); **176.3x** warm cache; `--diff-base <rev>` incremental PR scoping |
| **Trojan Source & ReDoS Guards** | `forkpoint/unicode_audit.py`, `redos_audit.py` | Zero-execution `CVE-2021-42574`/`42694` bidi/confusable & nested-quantifier ReDoS detection (`--fail-on trojan_source,redos`) |
| **Supply-Chain & Witness Export** | `forkpoint/sarif.py`, `witness_yaml.py`, `attestation.py` | SARIF 2.1.0, SV-COMP 2.0 YAML (`--format witness-yaml`), in-toto v1, DSSE HMAC-SHA256 (`forkpoint-attest` SLSA `0/1/2` exits) |
| **9-Tool Stdio MCP Server** | `forkpoint/mcp_server.py` | Strict JSON-RPC 2.0 stdio server (`--print-config`) for Claude Desktop, Cursor & Windsurf |
| **Baseline Diff & Health Score** | `forkpoint/baseline.py` | Deterministic `0–100` (`A`–`F`) Health Score, `diff --fail-on-new` CI gate & `init-ci` workflow generator |
| **Offline HTML Showcase** | `forkpoint/audit.py`, `demo.py` | Self-contained Dark/Light dashboard, `⌘K` Command Palette, Evidence Inspector & offline Baseline Diff modal |

---

## 7-Language Verification Matrix

| Language | Static Parser | Boundary Guards | Regression Test Export | Strict Safety Abstention |
| :--- | :--- | :--- | :--- | :--- |
| **Python** (`.py`) | Stdlib `ast` + restricted oracle | Comparisons, ternary `IfExp`, FSMs, cross-file composition | `unittest` | Dynamic `eval`/`exec`, unmodeled calls |
| **Go** (`.go`) | Comment-aware token lexer | Multi-param & grouped `int`/`int32`/`int64`/`bool` | `testing.T` | `import "unsafe"`, raw strings |
| **Rust** (`.rs`) | Comment-aware token lexer | `fn`/`pub fn`, `if/else` expressions, `i32`/`i64`/`bool` | `#[cfg(test)]` | `unsafe`, `macro_rules!`, `macro!()` |
| **TypeScript / JS** (`.ts`, `.mjs`, `.js`) | Token lexer | Typed & untyped functions, arrow functions, member guards | `node:test` | Non-primitive / lexically ambiguous code |
| **Java** (`.java`) | Token lexer | Typed `int`/`boolean` boundary guards | JUnit 5 `@Test` | Unmodeled classes / dynamic dispatch |
| **C** (`.c`) | Token lexer | Integer & comparison boundary guards | `<assert.h>` | Pointers / unsupported preprocessor logic |

---

## Quick Start

Requires **Python 3.11+** and **Git** (zero `pip install` needed):

```sh
bash scripts/judge-demo.sh
```
*(Runs all 172 tests, stdlib-only audit, Directive 06, Campaign Generalization holdout, 7-method `A4` latency replay, and isolated `+10` bonus sourcing fairness check.)*

### 1. Generate the Interactive Polyglot Visual Dashboard
```sh
python3.11 -m forkpoint.demo --out /tmp/forkpoint-showcase.html --sarif /tmp/forkpoint-showcase.sarif --intoto /tmp/forkpoint-showcase.intoto.json
open /tmp/forkpoint-showcase.html
```

### 2. Run Full-Repo Audit, Incremental PR Gate & Signed Attestation
```sh
python3.11 -m forkpoint.audit . --authorized-root .. --format json --out /tmp/forkpoint-audit.json --fail-on regressions,invariants,trojan_source,redos
python3.11 -m forkpoint.audit . --authorized-root .. --diff-base origin/main --format witness-yaml --out /tmp/forkpoint-witnesses.yml
python3.11 -m forkpoint.audit . --authorized-root .. --format html --out /tmp/forkpoint-audit.html
python3.11 -m forkpoint.audit . --authorized-root .. --format intoto --sign-key-env FORKPOINT_SIGNING_KEY --out /tmp/forkpoint.dsse.json
python3.11 -m forkpoint.baseline diff /tmp/base-audit.json /tmp/forkpoint-audit.json --fail-on-new
python3.11 -m forkpoint.baseline init-ci --repo-name forkpoint --out .github/workflows/forkpoint-audit.yml
python3.11 -m forkpoint.attestation /tmp/forkpoint-audit.json
```

If installed via `pip install --no-deps --no-build-isolation .` (see [INSTALLATION.md](INSTALLATION.md)), console entry points (`forkpoint-audit`, `forkpoint-attest`, `forkpoint-demo`, `forkpoint-mcp`, `forkpoint-baseline`, `forkpoint-contracts`, `forkpoint-repair`, `forkpoint-patch-gate`, `forkpoint-selfplay`, `forkpoint-interview`) are available directly on `PATH`.

### 3. Temporal Contract Model Checking, CEGIS Repair & Patch Gate
```sh
python3.11 -m forkpoint.contracts . contract.json --authorized-root ..
python3.11 -m forkpoint.repair . contract.json --authorized-root ..
python3.11 -m forkpoint.patch_gate . path/to/file.py /tmp/candidate.py --authorized-root ..
python3.11 -m forkpoint.selfplay . --authorized-root .. --out /tmp/forkpoint-selfplay.jsonl
```

### 4. Connect to Claude Desktop, Cursor, or Windsurf (MCP)
```sh
python3.11 -m forkpoint.mcp_server --authorized-root .. --print-config
```

<details>
<summary><strong>Available 9 MCP Tools</strong></summary>

1. `forkpoint_audit_repo` — Full-repo behavioral audit (`json`, `sarif`, or `intoto`)
2. `forkpoint_verify_claim` — 5-class deterministic claim firewall (`boundary_return`, `state_trace`, `idempotent`, `commutative`, `reachable`)
3. `forkpoint_verify_patch` — Pre-commit equivalence & faithfulness gate (`PatchCertificate`)
4. `forkpoint_check_contract` — Unbounded fixed-point temporal & boundary contract checker
5. `forkpoint_synthesize_repair` — Deterministic CEGIS verified unified-diff synthesizer
6. `forkpoint_export_tests` — 7-language idiomatic regression test generator
7. `forkpoint_diff_history` — Shortest behavioral regression sequence across Git commits
8. `forkpoint_export_selfplay` — Machine-verified SEQ/SINQ DPO/GRPO JSONL exporter
9. `forkpoint_verify_integrity` — Canonical SHA-256 & DSSE HMAC-SHA256 envelope verifier

</details>

---

## Documentation, Release & Governance

- **Getting Started & Architecture**: [INSTALLATION.md](INSTALLATION.md) · [ARCHITECTURE.md](ARCHITECTURE.md) · [CLI & Platform Reference](doc/README.md)
- **Release & Community**: [CHANGELOG.md](CHANGELOG.md) · [RELEASE.md](RELEASE.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md)
- **QA & Benchmarks**: [Final Quality & Audit Report (95/100)](qa/FINAL_QUALITY_REPORT.md) · [Security Report](qa/SECURITY_TEST_REPORT.md) · [Performance Report](qa/PERFORMANCE_REPORT.md)
- **Research & Directives**: [Deep Research & Innovation](research/FORKPOINT_DEEP_RESEARCH_AND_INNOVATION.md) · [Technical Research](research/TECHNICAL_RESEARCH.md) · [Feature Discovery](research/FEATURE_DISCOVERY_REPORT.md) · [Completion Campaign](doc/CAMPAIGN.md)
- **Semantic Audits**: [Directive 06](doc/DIRECTIVE_06.md) · [Directive 05](doc/DIRECTIVE_05.md) · [Directive 04](doc/DIRECTIVE_04.md) · [Directive 03](doc/DIRECTIVE_03.md) · [Directive 02](doc/DIRECTIVE_02.md)
- **CI/CD**: [GitHub Actions Behavioral CI Workflow](.github/workflows/forkpoint-ci.yml)

## License

License selection is pending (`LICENSE` has not yet been added by the repository owner). All rights are reserved until an explicit open-source license file is committed.
