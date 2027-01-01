# Forkpoint Official Latency Report

Measured live on macOS ARM64 (`/opt/homebrew/bin/python3.11`, Python 3.11.18, stdlib-only, 100% offline, zero external dependencies).

## 1. Official 7-Method Harness Latencies (5-Run Measured)

| Harness Method | Official Hard Limit | Measured Median (p50) | Measured Max | Headroom | Status |
|---|---:|---:|---:|---:|---|
| `start` | 600,000 ms (600 s) | 47.050 ms | 48.189 ms | 12,450x | PASS |
| `suggest` | 20,000 ms (20 s) | 0.011 ms | 0.011 ms | 1,818,181x | PASS |
| `asked` | 20,000 ms (20 s) | 0.005 ms | 0.007 ms | 2,857,142x | PASS |
| `record` | 20,000 ms (20 s) | 0.134 ms | 0.344 ms | 58,139x | PASS |
| `notes` | 20,000 ms (20 s) | 0.003 ms | 0.003 ms | 6,666,666x | PASS |
| `report` | 20,000 ms (20 s) | 0.018 ms | 0.022 ms | 909,090x | PASS |
| `rank` | 600,000 ms (600 s) | 0.130 ms | 0.242 ms | 2,479,338x | PASS |

## 2. Official Competition Benchmark Latencies

| Benchmark | Result | Measured Latency |
|---|---|---:|
| `benchmarks.directive06_semantic_audit` | 29/29 PASS (0 mismatches) | 8.50 µs/case median (9.58 µs p95) |
| `benchmarks.campaign_generalization` | 5/5 verified paths, 2/2 abstentions | Exit 0 |
| `benchmarks.directive06_unseen` | 2/2 unseen projects verified | 100.3 ms preparation |
| `benchmarks.directive06_stress` | 5/5 stress sessions | Exit 0 |
| `benchmarks.directive05_demo` | Causal replay verified | Exit 0 |
| `benchmarks.directive06_holdout` | Holdout suite verified | Exit 0 |
| `scripts/run-full-qa.sh` | 156/156 tests + 9 MCP tools + 9 CLI formats | ~13.2 s total |
| 1,000-file polyglot monorepo stress (`C/Go/Py/Rust/TS`) | 48/48 bounded witnesses, deterministic SHA-256 | 116.7 ms cold / 112.3 ms warm (26.5 MB RSS) |

