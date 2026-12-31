# Forkpoint Performance Report

Measured live on macOS ARM64 (`/opt/homebrew/bin/python3.11`) against `/Users/abhijeetmiskin/AppData/IICPC` (48 Python files).

## End-to-End CLI Latencies

| Workload | Elapsed Time | Output Size | Exit Code | Verdict |
|---|---:|---:|---:|---|
| `forkpoint.audit --format json` | **304.3 ms** | 1,775 bytes | 0 | PASS |
| `forkpoint.audit --format html` | **279.8 ms** | 56,721 bytes | 0 | PASS |
| `forkpoint.audit --format sarif` | **282.9 ms** | 3,586 bytes | 0 | PASS |
| `forkpoint.demo --out <dir>` (6 artifacts) | **317.9 ms** | 1,039 bytes stdout | 0 | PASS |
| `forkpoint.baseline diff --fail-on-new` | **75.9 ms** | 972 bytes | 0 | PASS |

## Core Engine & Protocol Latencies

| Benchmark | Metric | Measured Result | Verdict |
|---|---|---:|---|
| Directive 06 Benchmark (29 cases) | Median latency per case | **8.50 µs/case** | PASS |
| Directive 06 Benchmark (29 cases) | p95 latency per case | **9.58 µs/case** | PASS |
| Directive 06 Benchmark (29 cases) | Accuracy / Mismatches | **29/29 PASS (0 mismatches)** | PASS |
| MCP Stdio 9-Tool Sweep | Total wall time (8 tools + integrity) | **603.4 ms** | PASS |
| Full `unittest` Suite (148 tests) | Total wall time | **12.247 s** | PASS |

## Observations
- Sub-320 ms cold-start CLI execution across all primary audit and demo workflows, well below interactive developer latency budgets (< 1 s).
- Zero external dependencies eliminate cold-import overhead and keep HTML dashboard bundles compact (~56.7 KB self-contained).
