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

- **7-language static boundary matrix (`forkpoint/language_semantics.py`)**: Extracts oracle-verified boundary witnesses for Python (including single-line ternary `IfExp`), JavaScript, TypeScript, Java, C, Go, and Rust, with strict abstention on `unsafe`, Rust macros (`!`), Go raw strings, and unmodeled constructs.
- **Stateful invariants & cross-file composition (`forkpoint/invariants.py`, `forkpoint/composition.py`, `forkpoint/differential.py`, `forkpoint/chronograph.py`)**: Detects idempotence violations, non-commutative event pairs, dead/unreachable literal states, cross-module composed boundaries, differential mismatches, and historical Git commit behavioral regressions.
- **Shannon EIG adaptive questioning (`forkpoint/frontier.py`)**: Computes exact `expected_information_gain` (bits) per candidate question in `DiscriminationRow.snapshot()`.
- **Content-addressed analysis cache (`forkpoint/cache.py`)**: Bounded LRU `BlobAnalysisCache` (512 entries, keyed by SHA-256 blob digest and oracle binding) delivering a measured 176.3x warm speedup (87.82 ms cold vs. 0.50 ms warm over 200x runs).
- **AI-agent claim firewall & regression export (`forkpoint/export.py`)**: Verifies agent claims (`boundary_return`, `state_trace`, `idempotent`) into SHA-256-sealed `ClaimCertificate` bundles and exports standalone `unittest` regression suites.
- **SARIF 2.1.0, in-toto v1 attestation & offline HTML dashboard (`forkpoint/audit.py`, `forkpoint/sarif.py`, `forkpoint/attestation.py`)**: Audits full Git repositories into JSON, interactive offline HTML, GitHub Code Scanning SARIF 2.1.0 (`FP001`–`FP007`), and in-toto Statement v1 attestations with tamper verification.
- **Zero-dependency MCP server (`forkpoint/mcp_server.py`)**: Exposes `forkpoint_audit_repo`, `forkpoint_verify_claim`, `forkpoint_export_tests`, `forkpoint_diff_history`, and `forkpoint_export_selfplay` over stdio JSON-RPC 2.0.
- **Machine-verified self-play preference exporter (`forkpoint/selfplay.py`)**: Synthesizes DPO/GRPO JSONL preference pairs grounded in exact static witnesses.
- **CI/CD behavioral gate (`.github/workflows/forkpoint-ci.yml`)**: Runs compilation, the 115-test suite, Directive 06 semantic audit, SARIF upload, and in-toto attestation artifacts on every push and pull request.

### Platform CLI quick reference

```sh
python3.11 -m forkpoint.demo --out /tmp/forkpoint-showcase.html
python3.11 -m forkpoint.audit . --authorized-root .. --format json --out /tmp/forkpoint-audit.json --fail-on regressions,invariants
python3.11 -m forkpoint.attestation /tmp/forkpoint-audit.json
python3.11 -m forkpoint.audit . --authorized-root .. --format html --out /tmp/forkpoint-audit.html
python3.11 -m forkpoint.audit . --authorized-root .. --format sarif --out /tmp/forkpoint-audit.sarif
python3.11 -m forkpoint.audit . --authorized-root .. --format intoto --out /tmp/forkpoint-attestation.intoto.json
python3.11 -m forkpoint.export . forkpoint/witness.py --authorized-root .. --format unittest
python3.11 -m forkpoint.selfplay . --authorized-root .. --out /tmp/forkpoint-selfplay.jsonl
python3.11 -m forkpoint.mcp_server --authorized-root .. --print-config
```
