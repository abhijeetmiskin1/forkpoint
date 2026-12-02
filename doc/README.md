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
