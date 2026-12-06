# Forkpoint development build

This page records the initial development build. See the latest commands, benchmark and workbench in the [completion campaign report](CAMPAIGN.md). Earlier results are in the [Directive 06 report](DIRECTIVE_06.md), the [Directive 05 report](DIRECTIVE_05.md), the [Directive 04 report](DIRECTIVE_04.md), [Directive 03 report](DIRECTIVE_03.md) and [Directive 02 report](DIRECTIVE_02.md).

Forkpoint implements the seven methods in the Asysment AI Interviewer harness. It indexes committed files from each supplied project, records the evaluator's build results and asks source-grounded questions. For simple Python comparisons it asks for the result at the exact boundary, then checks the answer and the comparison against the committed code.

## Run locally

Use Python 3.11 and Git. From the Forkpoint directory, run the focused tests and set the import path for the official harness.

```sh
python3.11 -m unittest discover -s tests -v
export PYTHONPATH="$PWD"
```

Download and unpack the [official starter kit](https://drive.google.com/drive/folders/1nsqbtnktHKO9HSg0QLYa8WURr8LqVoSh) separately. From the extracted `starter-kit` directory, run the native interface in either mode.

```sh
python3.11 -m harness run --cmd 'python3.11 -m forkpoint' \
  --script examples/scripts/demo_script.json --mode copilot
python3.11 -m harness run --cmd 'python3.11 -m forkpoint' \
  --script examples/scripts/demo_script.json --mode ai_only
```

For Docker, build from the Forkpoint directory and run from the extracted starter kit. The harness mounts candidate data read-only and disables networking.

```sh
docker build -t forkpoint:dev .
# From the starter-kit directory
python3.11 -m harness run --docker-image forkpoint:dev \
  --script examples/scripts/demo_script.json --mode ai_only
```

For a reproducible two-turn exchange with the default sample in AI-only mode, use this script with `harness run` or `harness repro`.

```json
{
  "notes_after_each_turn": true,
  "turns": [
    {"question": null, "answer": "No"},
    {"question": null, "answer": "seconds < 0"}
  ]
}
```

## Current scope

- The static oracle supports strict and inclusive Python comparisons against a literal integer. It can validate a return value for a small function body or a single branch decision given its local value. The branch result is conditional on reaching the cited line. Candidate code is never imported or executed.
- The answer parser checks explicit literals and comparison expressions. A correct prediction and comparison for the same witness support level 2 understanding for that behavior. Other responses and interviewer questions need review when the supported checks cannot bind to them.
- Project relevance counts fixed indicators found in committed source. Resume claims remain marked unverifiable. Ownership, design reasoning and job-fit assessment still need implementation. Ranking orders supplied reports by total evidenced job-fit level, then ownership verdict and candidate ID. Early AI-only termination occurs when the source-grounded questions are exhausted.
- Runtime uses the Python standard library and Git. The Docker base image is pinned by digest. Git follows the starter image's Debian package policy. There is no model or accelerator dependency in this build.

## Local measurements

The official validator accepted six fabricated candidates in each mode with no warnings. Each run used the starter kit's three-turn demo script and the shared job description. All 12 repositories received committed-code references. The validator checks the protocol and evidence references.

Measured on an Apple M5 Pro with Python 3.11.18. Times below come from the official harness in native JSON-lines mode. The suggestion column records the slowest suggestion across the two modes for each candidate.

| Sample candidate | Copilot preparation | AI-only preparation | Slowest suggestion |
| --- | ---: | ---: | ---: |
| 01 | 564 ms | 470 ms | 0.194 ms |
| 02 | 376 ms | 363 ms | 0.148 ms |
| 03 | 398 ms | 374 ms | 0.154 ms |
| 04 | 208 ms | 249 ms | 0.140 ms |
| 05 | 358 ms | 344 ms | 0.148 ms |
| 06 | 301 ms | 230 ms | 0.132 ms |

The native two-turn witness run reached 17.9 MiB peak RSS for the Forkpoint Python process as measured by `/usr/bin/time -l`. The engine used CPU only. ARM64 Linux Docker runs covered the correct witness, a copilot override followed by incorrect predictions, and the failed-build sample. Native and Docker brief, notes and report matched byte for byte on the correct witness. The harness reproduced the witness run on a fresh process and the separate six-report ranking took 23.2 ms. Reversing the ranking inputs produced identical output. An AI-only sample stopped itself after eight questions. T4 timing, total system memory and GPU measurements remain pending.

## Upgraded verification & developer platform

In addition to the Asysment AI Interviewer harness (`A4` legacy production default preserved), Forkpoint includes an offline, zero-execution behavioral verification suite built purely on Python 3.11 stdlib + Git:

- **7-language static boundary matrix (`forkpoint/language_semantics.py`)**: Extracts oracle-verified boundary witnesses for Python (including single-line ternary `IfExp`), JavaScript, TypeScript, Java, C, and token-lexed Go and Rust (multi-parameter headers, block comments, reversed comparisons, idiomatic Rust `if/else`), with strict abstention on `unsafe`, Rust macros, and unmodeled constructs.
- **Unbounded fixed-point temporal contract model checker (`forkpoint/contracts.py`)**: Statically verifies safety (`always_not_reachable`), liveness (`eventually_reachable`), monotonicity (`never_transition`), scenarios (`must_trace`), 7-language boundaries, and algebraic invariants, emitting `"unbounded_fixed_point"` proofs when BFS reaches inductive closure or shortest counterexample traces on violation (SARIF `FP008`).
- **Deterministic CEGIS repair synthesizer (`forkpoint/repair.py`)**: Synthesizes and formally verifies minimal 1-line surgical unified-diff patches for violated Python boundary and temporal safety/monotonicity contracts without executing code.
- **Pre-commit patch equivalence firewall (`forkpoint/patch_gate.py`)**: Compares proposed candidate refactors against committed Git HEAD across 7 languages with FALCON-style static faithfulness checks (`verification_evasion`) and invariant regression deltas.
- **Stateful invariants, cross-file composition & Git history (`forkpoint/invariants.py`, `forkpoint/composition.py`, `forkpoint/differential.py`, `forkpoint/chronograph.py`)**: Detects idempotence violations, non-commutative event pairs, dead/unreachable literal states, cross-module composed boundaries, differential mismatches, and historical Git commit behavioral regressions.
- **Batched Git I/O & content-addressed cache (`forkpoint/repository.py`, `forkpoint/cache.py`)**: Single-view `git diff-tree` + `git cat-file --batch` + bounded LRU `BlobAnalysisCache` (512 entries) delivering 6.45x faster cold repo audits and 176.3x warm analysis speedups.
- **7-language regression export & 5-class claim firewall (`forkpoint/export.py`)**: Verifies agent claims (`boundary_return`, `state_trace`, `idempotent`, `commutative`, `reachable`) into SHA-256-sealed `ClaimCertificate` bundles and exports idiomatic regression tests for Python, Go, Rust, JS/TS, Java, and C.
- **SARIF 2.1.0, DSSE-signed in-toto v1 attestation & offline HTML dashboard (`forkpoint/audit.py`, `forkpoint/sarif.py`, `forkpoint/attestation.py`, `forkpoint/demo.py`)**: Audits full Git repositories into JSON, interactive offline HTML, GitHub Code Scanning SARIF 2.1.0 (`FP001`–`FP008`), and optional HMAC-SHA256 DSSE-signed in-toto Statement v1 attestations with CLI tamper verification.
- **Zero-dependency 9-tool MCP server (`forkpoint/mcp_server.py`)**: Exposes `forkpoint_audit_repo`, `forkpoint_verify_claim`, `forkpoint_export_tests`, `forkpoint_diff_history`, `forkpoint_export_selfplay`, `forkpoint_verify_integrity`, `forkpoint_verify_patch`, `forkpoint_check_contract`, and `forkpoint_synthesize_repair` over stdio JSON-RPC 2.0 (with `--print-config`).
- **Machine-verified self-play preference exporter (`forkpoint/selfplay.py`) & CI/CD behavioral gate (`.github/workflows/forkpoint-ci.yml`)**: Synthesizes DPO/GRPO JSONL preference pairs and runs compilation, the 128-test suite, Directive 06 semantic audit, `--fail-on` policy gate, SARIF upload, and attestation verification in CI.

### Platform CLI quick reference

```sh
python3.11 -m forkpoint.demo --out /tmp/forkpoint-showcase.html
python3.11 -m forkpoint.audit . --authorized-root .. --format json --out /tmp/forkpoint-audit.json --fail-on regressions,invariants
python3.11 -m forkpoint.audit . --authorized-root .. --format intoto --sign-key-env FORKPOINT_SIGNING_KEY --out /tmp/forkpoint.dsse.json
python3.11 -m forkpoint.attestation /tmp/forkpoint-audit.json
python3.11 -m forkpoint.contracts . contract.json --authorized-root ..
python3.11 -m forkpoint.repair . contract.json --authorized-root ..
python3.11 -m forkpoint.patch_gate . path/to/file.py /tmp/candidate.py --authorized-root ..
python3.11 -m forkpoint.export . forkpoint/witness.py --authorized-root .. --format unittest
python3.11 -m forkpoint.selfplay . --authorized-root .. --out /tmp/forkpoint-selfplay.jsonl
python3.11 -m forkpoint.mcp_server --authorized-root .. --print-config
```
