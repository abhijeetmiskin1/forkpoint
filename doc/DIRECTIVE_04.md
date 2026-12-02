# Forkpoint Directive 04 engineering report

2 December 2026 · IST

The live planner recovered all three previously missed misconceptions in the 17-profile replay. It matched the strongest fixed controls on target isolation. The fixed controls still asked fewer questions and collected more transition-concept observations on that benchmark. An independently authored two-atom case isolated its target one question earlier with the live planner, while the fixed control covered one more concept.

## Source and execution ledger

The clean baseline was `664959866ed597128c1981063d088b14c9c2d0f2` on `main`; its 55 tests passed. The continuation was used as the Directive 04 contract. The two earlier attachments titled Directive 04 were for other projects, and a separate Forkpoint Directive 04 master could not be located. `RESEARCH.md` and `SOLUTION.md` remain untouched.

| Workstream | Actual worker and integration |
| --- | --- |
| Live diagnosis and coverage | `/root/planning04` in `directive04/planning`; commit `072d34b` at 09:47:37 integrated as `521f3f7`. |
| Deterministic semantics | `/root/semantics04` in `directive04/semantics`; preserved and reviewed its draft and connected it to the ledger in `ea01628`. |
| Deployment | `/root/deploy04` in `directive04/deployment`; established cached AMD64 build and T4 blocker. The lead integrated the audit runner and reran it against the accepted image. |
| Independent benchmark, security and UI | `/root/review04` independently authored the pressure-station fixture after the initial integrated runtime, verified Chromium interactions, and found the quantifier overclaim. |
| Integration and workbench | Lead integrated the work, ran the strongest fixed controls, built the offline workbench, and fixed the overclaim in accepted runtime `3600b1800ffac70fa9dd11f7dfa7e7fa1b165393`. |

The initial three workers were dispatched on separate worktrees between the 09:45 checkout and the 09:47 planner commit. Their work overlapped. Session usage limits ended those turns before the remaining integration, which the lead completed from the preserved worktrees. The independent review ran against the integrated artifacts.

## Diagnosis and recovered live cases

The archived Directive 03 transcript had the same scheduling failure in all three misses. It first verified a correct retention explanation. It then spent two questions on the same behavior's singleton and sequence, followed by an ownership turn. No distinguishing probe reached the unresolved target before the four-question cap. Directive 04 prioritizes a validated separation while keeping reserved questions for still-uncovered official areas. Its sufficiency check also considers eligible frontier probes before stopping.

| Previously missed target | Directive 03 turns 2–4 | Directive 04 distinguishing result |
| --- | --- | --- |
| Equipment service, initial-state guards | Singleton audit, checkout/audit, ownership | Q3 `checkout, return`; carried state predicts `quarantine`, initial-state lookup predicts `stock`. |
| Reservation service, reset | Singleton tick, hold/tick, ownership | Q2 `1, 0`; source final state `1`, reset final state `0`. |
| Reservation service, initial-state guards | Singleton tick, hold/tick, ownership | Q3 `1, 3`; source final state `2`, initial-state guard final state `0`. |

The other two targets still isolated. The patch keeps conditional follow-ups when a stated misconception already determines the appropriate probe, and keeps the ten-actual-question accounting.

## Comparative evidence

The live benchmark used the same independently labeled 17 synthetic profiles and a four-question cap. Both fixed controls knew the opening and shared validated witness bank before the answer. The coverage control optimizes independent breadth and pair separations; the opener control gives the opening pair priority. Fixed controls spend their follow-up slots on transition probes, while the official planner also allocates interview areas. The counts below measure transition evidence, so they should guide the narrower replay decision.

| Policy | Targets isolated | Actual questions | Independent transition observations |
| --- | ---: | ---: | ---: |
| Directive 03 live | 2/5 | 68 | 10 |
| Directive 04 live | 5/5 | 68 | 12 |
| Fixed coverage order | 5/5 | 55 | 17 |
| Fixed opener order | 5/5 | 55 | 17 |

The independent pressure-station fixture checked two shortest witnesses against separate transition tables. Live found the second-atom misconception at Q2, versus Q3 for fixed opener. Both asked four questions. Live covered one concept and fixed opener covered two. That one case shows an earlier targeted result with a breadth cost. It does not establish superiority. The fixed control remains the stronger measured choice for aggregate transition coverage on the opened matrix. Production retains the improvement over Directive 03 under the broader interview contract. [Baseline raw data](validation/directive04/initial.json.gz) · [Accepted raw data](validation/directive04/release-live.json.gz) · [Independent fixture](validation/directive04/independent.json)

Two fresh-process replays produced identical stable trace digests, `0519b38e0ae0f0a571e198b4b9215f10eb78c58fe4d06f4186929eb8cf29538e`.

## Semantic and security verification

Deterministic parsing handles leading, trailing and separate causal clauses with exact spans. Guard paraphrases must preserve the actual comparison and typed boundary. For ordered behavior, claims about the final transition or earlier inputs are checked against the validated full sequence and independently replayed singleton. Outcome and reasoning remain separate findings.

On the opened 29-item diagnostic, equivalent recognition increased from 16/20 to 17/20, with three abstentions. The parser preserved 9/9 meaningful changes. The independent fixture checks true, false, conditional, injected and overquantified causal claims. Review found that “only the current state in all guards” could pass even when the event was required. The accepted runtime abstains on that claim and on a singular earlier-event attribution when a longer prefix cannot identify it. Broader free-form causality, language Tier expansion and stronger contribution attribution remain open. [Paraphrase results](validation/directive04/semantic.json) · [Independent checks](validation/directive04/independent.json)

The rejected local model remains quarantined. The deployment audit supplied hostile candidate instructions and fake OpenAI/Ollama endpoints while exercising the container. It verified a non-root process, a read-only data mount, zero socket audit events, zero model packages or weights, and an Inconclusive ownership verdict. The workbench HTML escapes embedded data, uses text nodes for evidence and pins the application script with a CSP hash. A script-closing answer remained inert in Chromium.

## Hardware and official harness

All 59 tests passed. The accepted runtime passed both interview modes for all six samples on native macOS, offline Linux ARM64 Docker, and offline Linux AMD64 Docker. Per platform, the matrix checked 36 actual questions and 644 evidence references with zero warnings. Ranking was invariant under reversal and replay matched. AMD64 ran as verified `x86_64` under Docker Desktop emulation on Apple Silicon, so its timings do not represent native AMD64 or GPU performance.

| Platform | Preparation p95 | Suggestion p95 |
| --- | ---: | ---: |
| Native macOS | 892 ms | 0.486 ms |
| Linux ARM64 Docker | 383 ms | 0.904 ms |
| Linux AMD64 Docker, emulated | 1,662 ms | 1.168 ms |

The actual GPU probe returned exit 125 with `failed to discover GPU vendor from CDI: no known GPU vendor found`. No NVIDIA T4 was available. No GPU latency or VRAM value is reported. [Native matrix](validation/directive04/native.json) · [ARM64 matrix](validation/directive04/arm64.json) · [AMD64 matrix](validation/directive04/amd64.json) · [AMD64 architecture and isolation audit](validation/directive04/amd64-deployment.json)

## Experiment Workbench

Open the self-contained HTML locally to select a policy and scenario, replay turns, inspect exact answers and source evidence, and expand the recorded hypothesis matrix. It reads the benchmark evidence embedded at export time and uses no server, model or external fetch. It is a recorded experiment viewer; it does not run a new interview.

The lead and independent reviewer exercised the browser with offline mode enabled. Checks covered policy switching, retaining the selected scenario, keyboard interaction, expected outcomes, referenced source, expanded hypotheses, 390 px layout, no application errors or HTTP requests, and malicious embedded text. [Open Workbench](validation/directive04/workbench.html) · [Browser check](validation/directive04/workbench-check.json)

## Reproduce

```sh
export FORKPOINT_KIT=/absolute/path/to/starter-kit
mkdir -p runs
python3.11 -m unittest discover -s tests -q
git worktree add --detach runs/directive03 6649598
python3.11 -m benchmarks.directive04_live --engine runs/directive03 --out runs/d03-live.json
python3.11 -m benchmarks.directive04_live --engine . --include-fixed --out runs/d04-live.json
python3.11 -m benchmarks.directive04_independent --out runs/d04-independent.json
python3.11 -m benchmarks.answer_paraphrases --out runs/d04-semantic.json
python3.11 -m benchmarks.directive04_workbench runs/d04-live.json runs/d03-live.json runs/workbench.html
node workbench/browser-test.cjs "$PWD/runs/workbench.html"

docker build --platform linux/amd64 -t forkpoint:d04-amd64 .
python3.11 -m benchmarks.directive04_deployment --kit "$FORKPOINT_KIT" \
  --image forkpoint:d04-amd64 --platform linux/amd64 --out runs/d04-amd64
```

The browser check uses Playwright and optionally takes `FORKPOINT_PLAYWRIGHT` for a module path and `FORKPOINT_CHROME` for an installed browser. On authorized T4 hardware add `--require-t4` to the deployment runner. The remaining competitive work is improving breadth without sacrificing targeted recovery, checking more independent families, extending bounded causal and language coverage, and measuring native AMD64 and T4 hardware.
