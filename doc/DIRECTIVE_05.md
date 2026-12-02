# Forkpoint Directive 05 engineering report

2 December 2026 · IST

Directive 05 adds a four-strategy controller and an offline decision inspector. The benchmark favored the fixed controls for transition-only efficiency. The new deployable coverage and hybrid policies missed more four-question targets than Directive 04. The release therefore keeps Directive 04 as the official default and retains the new policies for opt-in evaluation.

## A. Source identity

The checkout was clean at `80a72fbf7b8d59de3d56226d28e19112dedcd6dd`. Planner code and sealed evaluation settings were frozen at `afa463133ca380c868b89411a30053bbf52d3f35`. The runtime shipped in the offline image is `f3bc66fe7e04ccae788425b4289d30a259a116d5`. It adds a conservative spoken-identifier abstention without changing policy selection. The sealed results remain tied to the original freeze. Later commits add demonstration, browser, release and documentation tooling. Integration used `main` with separate `directive05/strategy`, `directive05/semantics` and `directive05/evaluation` worktrees. The implementation changes cover `forkpoint/interview.py`, `forkpoint/strategy.py`, `forkpoint/claims.py`, benchmark tooling and the offline Workbench. Both protected documents were absent before and after, and their Git diff is empty.

## B. Concurrency evidence

| Worker | Actual scope and timing (IST) | Evidence and integration |
| --- | --- | --- |
| `/root/strategy05` | Strategy and interview wiring in `forkpoint/strategy.py`, `forkpoint/interview.py` and `tests/test_strategy05.py`; ran alongside audit and semantics beginning around 10:48; commit at 10:50:39 | `2db4a5f` integrated as `afa4631`. Hybrid passed two targeted official mode checks. |
| `/root/semantics05` | Answer verification in `forkpoint/claims.py` and `tests/test_semantics05.py`, 10:47:23–10:48:28. Independent runtime review 10:51:28–10:52:11 | `a70c353` integrated as `c0153f7`; independently verified strategy evidence gates, replay isolation, actual-question binding and the ten-question cap. |
| `/root/evaluation05` | Audit, comparators and independently authored cases in `benchmarks/directive05_audit.py`, `benchmarks/directive05_compare.py` and `benchmarks/directive05_sealed_cases.py`. Audit committed at 10:48:01; sealed labels committed at 10:51:25 | `e2de269`, `38d372c`, `3c1a548`, and `4eaf38d` integrated. Benchmarked exact A4 and frozen controller worktrees. |
| Lead | Repository reconciliation, release decision, Workbench 2.0 and hardware checks on `main`, overlapping the three workstreams | Kept the stronger deployable incumbent. Verified the candidate archive, three official matrices, and browser integrity. |

## C. Benchmark truth audit

All 17 paired Directive 04 profiles and opening questions matched. A transition observation counts one independently verified or contradicted concept for a profile. Contribution, policy, discussion and counterfactual turns consumed the actual budget without scoring as transition observations.

| Measured question class | Directive 04 live | Fixed control |
| --- | ---: | ---: |
| Outside the transition metric | 41 | 17 |
| New transition observations | 12 | 17 |
| Repeated transition observations | 11 | 11 |
| Unresolved transition responses | 4 | 10 |
| **Actual questions** | **68** | **55** |

The live policy spent its extra time primarily on broader interview scope. The fixed controller still produced more measured transition evidence and fewer total questions in that scoped comparison. It had the shared validated bank and knew the opener, with no candidate-response access when ordering its follow-ups. Historical experiment-generation timings were incomparable. New comparisons separately record shared bank setup and candidate preparation. [Question-level audit](validation/directive05/d04-truth-audit.json)

## D. Strategy implementation

The deterministic controller operates over the existing witness bank and ledger. It resolves references, checks oracle status for stateful and counterfactual experiments, reserves slots for uncovered official areas, and excludes nonseparating or redundant adaptive questions. It scores the remaining choices using targeted separations, freshness, verifiability, official area coverage and bounded cost. Decision IDs and reason records are internal. No official JSON fields changed.

The opened cap-four hybrid runs recorded 30 structured-coverage, five adaptive-discrimination and 33 counterfactual selections. The structured opener in the equipment-service demonstration was followed by a validated adaptive probe after an explicit reset claim. The answer predicted the correct final state while making a false claim about the singleton. The two findings remained distinct. Clarification is eligible only for a scoped ambiguous policy claim. It was not selected in those 68 turns. Focused tests verify its eligibility and its rejection under the fixed coverage configuration. Too many counterfactual turns with unsubstantiated answers became the sealed failure mode.

Strategy replay exposes four hypothetical question proposals with no assigned answers, evidence gain or measured outcome. It may show a candidate even when the live sufficiency rule would stop. Session identifiers identify deterministic context and are unsuitable as unique interview handles. [Causal demonstration](validation/directive05/causal-demo.json)

## E. Semantic intelligence

| Extractor | Directive 04 | Directive 05 | Meaning-changing cases |
| --- | ---: | ---: | ---: |
| Narrow outcome extractor | 17/20 | 18/20 | 9/9 before and after |
| Production outcome and reason entry | 18/20 | 19/20 | 9/9 before and after |

The opened corpus had no incorrect classifications in either comparison. “Yes, the condition is met” is a safe affirmative in the asked branch context. The production parser already extracted the outcome from a trailing threshold explanation. Vague reasoning still abstains. “It preserves its earlier result when nothing matches” remains unresolved because the actual question may cover a matched guard returning existing state. Spoken zero now preserves the comparison, negation and entity, and abstains when both operands can refer to a parameter named zero. General temporal and causal interpretation remains partial. [Baseline semantic audit](validation/directive05/semantic-baseline.json) · [Updated semantic audit](validation/directive05/semantic-current.json)

## F. Comparative benchmark

F0 and F1 are the strong transition-only fixed controls. A4 is the Directive 04 live runtime. C5 is deployable structured coverage with official reservation and no adaptive switching. It is the same effective policy as the H5-C ablation. H5 is the hybrid. In the opened cap-four comparison, A4 was **5/5, 12 observations, 68 questions**, F0/F1 were **5/5, 17, 55**, C5 was **3/5, 17, 68**, and H5 was **2/5, 4, 68**. At the opened cap of two, F1 reached 3/5 and F0 reached 2/5, so both were preserved.

The sealed evaluation uses newly authored families, including an unsupported source. The source and labels were committed at 10:51:25 after the 10:50:39 runtime freeze. The independent evaluator audited four shortest witnesses. The unsupported family abstained. The following cells give **isolated targets · independent observations / actual questions**. Every compared policy recorded zero false transition contradictions under the synthetic labels.

| Question cap | A4 | F0 / F1 | C5 | H5 |
| ---: | --- | --- | --- | --- |
| 2 | 2/3 · 6 / 24 | 2/3 · 7 / 21 | 2/3 · 7 / 24 | 2/3 · 2 / 24 |
| 4 | 3/3 · 9 / 48 | 3/3 · 10 / 35 | 2/3 · 10 / 48 | 2/3 · 5 / 48 |
| 6 | 3/3 · 9 / 66 | 3/3 · 10 / 45 | 3/3 · 10 / 66 | 2/3 · 7 / 66 |
| 8 | 3/3 · 10 / 77 | 3/3 · 10 / 50 | 3/3 · 10 / 76 | 3/3 · 10 / 76 |
| 10 | 3/3 · 10 / 87 | 3/3 · 10 / 50 | 3/3 · 10 / 86 | 3/3 · 10 / 86 |

At cap four, H5 spent Q2–Q4 on counterfactuals the responder could not substantiate, leaving the air-quality guard rival untested. C5 missed the same family's reset rival after testing two non-discriminating probes and a contribution question. Fixed controls were the strongest for transition evidence. The live A4/C5 breadth differences depend on the budget and target, and the sealed set is too small for inference about human performance. Older A2/A3 archived results remain separate. The campaign did not run additional hybrid ablations beyond H5-C or a new retrieval-model baseline.

At cap four the fixed controls produced 0.286 observations per question, against 0.188 for A4, 0.208 for C5 and 0.104 for H5. Median candidate preparation was 35–37 ms for the fixed controls, 42 ms for A4, 36 ms for C5 and 37 ms for H5. Shared witness-bank setup was below 1 ms per family in both archived runs. These are local synthetic-run timings.

The sealed runs comprise 240 H5/C5/fixed trials and 60 A4 trials from its separate archived checkout. Uncompressed sealed SHA-256 hashes are `a7c65704e5b798512f6f543980ec817fc3d450b651971323166699745b12b6ec` and `6ca07e9ce32a1bd5355bfa179e9cce17a9ef4f80863e0d719b5d9729a388e121`, respectively. [Opened controls](validation/directive05/opened-control05.json.gz) · [Opened new policies](validation/directive05/opened-hybrid05.json.gz) · [Sealed A4](validation/directive05/sealed-a405.json.gz) · [Sealed H5/C5/fixed](validation/directive05/sealed-hybrid05.json.gz)

## G. Release policy

The predeclared decision prioritized isolation and independent breadth, then question cost for comparable quality, while requiring official area coverage. The strongest reference ordering won the transition-only study but omits the broader interview allocation required of the shipped engine. Its deployable counterpart C5 lost four-question isolation, as did H5. The release keeps A4 under the internal `legacy` default. C5 and H5 are opt-in through `Forkpoint(question_policy="coverage")` and `Forkpoint(question_policy="hybrid")`. ADW, validated counterfactuals and historical analysis remain available. The rejected model remains disabled and disconnected from correctness, ranking and evidence.

## H. Official rubric and protocol

The statement awards 80 system points and 20 for participant-authored documents, with a separate optional ten-point sourcing bonus. Its local-only rule excludes hosted models. No required model inference was found. Harness checks establish formats, provenance resolution, latency and replay. They do not assign judgment-quality scores. [Official statement](https://drive.google.com/file/d/1OrSAri0b0zV7wlZkCemVz1pgIPsQoNTk/view)

| Area and official weight | Verified capability and material gap |
| --- | --- |
| Preparation, 15 | Resume-project mapping, repository and build evidence, brief and plan. Compound claim verification and wider structural source coverage remain partial. |
| Interview, 25 | Both modes, actual-question binding, question cap, notes and grounded tests. Adaptive stopping and language breadth need larger evaluations. |
| Final report, 10 | Exact evidence, separate outcome and rationale, conservative inconclusive verdicts. Ownership attribution and broad design-reasoning levels remain limited. |
| Ranking, 10 | Standalone and permutation-invariant. Relevant job-fit evidence is intentionally narrow. |
| Trust, 10 | Source-only Proof Gate, actual-turn ledger, replay, session reset, no model authority. Wider independent fairness evaluation remains open. |
| Efficiency, 10 | CPU-only offline execution on three tested configurations. Native AMD64 and T4 measurement remain open. |
| Documents, 20 | Participant-owned. |
| Sourcing bonus, +10 | Outside the release. |

## I. Hardware and frozen package

All 67 repository tests passed. Both modes across all six candidates passed on native macOS, offline Linux ARM64 Docker and offline Linux AMD64 under Apple Silicon emulation. Each matrix validated 36 actual questions with zero warnings. All three reproduced replay and permutation-invariant rankings.

| Platform | Preparation p95 | Suggest p95 | Sample container Python RSS peak |
| --- | ---: | ---: | ---: |
| macOS native | 566 ms | 0.230 ms | Unmeasured here |
| Linux ARM64 Docker | 357 ms | 0.806 ms | 24,348 KiB |
| Linux AMD64 Docker under emulation | 1,430 ms | 0.886 ms | 35,140 KiB |

Both container audits confirmed a read-only mount, non-root process, zero socket events, zero model dependencies or weights, and no GPU visible. The GPU probe failed with exit 125 because Docker could not discover a GPU vendor through CDI. The accessible Docker contexts point to local sockets. The saved cloud configuration inventory did not identify a verified authorized native AMD64 or T4 host. No remote job or paid service was started. No estimate is presented as native performance.

The AMD64 image archive was saved and successfully loaded locally. It is at `runs/directive05/forkpoint-amd64.tar.gz`. The manifest provides actual Python, installed Debian package versions, package inventory digest, policy hashes, starter archive SHA, archive SHA, and image identity. The artifact locks the installed software. The source build pins its base image digest and still resolves Git through the Debian mirror. Use the saved image and checksum for exact offline deployment. [Manifest](validation/directive05/release-manifest.json) · [macOS matrix](validation/directive05/native.json) · [ARM64 matrix](validation/directive05/arm64.json) · [AMD64 matrix](validation/directive05/amd64.json) · [AMD64 audit](validation/directive05/amd64-deployment.json)

## J. Workbench

The existing offline viewer now groups real trial records by policy and cap. It displays turn-level decisions with rejected alternatives and unmeasured proposals, the separate causal finding, source identities and recorded witness predictions. Selecting an event sequence shows its existing oracle status and reference result. It does not recompute arbitrary inputs or run a live interview. The exporter checks the trial checksum, then pins the embedded payload checksum in the browser application. This detects inconsistent payloads and is not a cryptographic publisher signature.

An independent reviewer reproduced the offline Chromium pass at 390 px. The reviewer verified the cap-four H5 strategy and its ten-question budget, then opened turn two of the demonstration and observed a verified outcome alongside a contradicted causal explanation. The altered recording raised the integrity alert with zero timeline entries. The browser recorded no page errors or network requests. [Offline Workbench](validation/directive05/workbench.html) · [Browser evidence](validation/directive05/browser.json) · [Turn recordings](validation/directive05/workbench-live.json.gz)

## K. Security and independent review

The independent reviewer checked the frozen runtime for evidence gating, replay isolation, unrelated interviewer override, separate partial findings, fabricated-answer absence, restart isolation and the ten-question limit. Eight focused tests passed on the archived revision. No blocking defects emerged. The spoken-identifier collision was tightened after review and outside the sealed comparison. This release preserves the existing co-pilot schema, sentinel unknowns, restricted source replay, model quarantine, and distinction between technical understanding and contribution.

## L. Reproduction

Run from the repository with the separately unpacked official kit and its ZIP.

```sh
export FORKPOINT_KIT=/absolute/path/to/starter-kit
export FORKPOINT_STARTER_ZIP=/absolute/path/to/starter.zip
mkdir -p runs/directive05
# The engine uses Python 3.11 and Git directly from the checkout.
export PYTHONPATH="$PWD"
python3.11 -m unittest discover -s tests -p 'test_*05.py' -v
python3.11 -m unittest discover -s tests -q
git worktree add --detach runs/directive05/frozen afa4631
git worktree add --detach runs/directive05/a4 80a72fb
python3.11 -m benchmarks.directive05_compare --engine runs/directive05/frozen --sealed \
  --policies H5 C5 F0 F1 --out runs/directive05/sealed-comparison.json
python3.11 -m benchmarks.directive05_compare --engine runs/directive05/a4 --sealed \
  --policies A4 --out runs/directive05/sealed-a4.json
python3.11 -m benchmarks.directive05_compare --engine . --policies A4 F1 C5 H5 --budgets 4 \
  --trace-decisions --out runs/directive05/workbench-recording.json
python3.11 -m benchmarks.directive05_demo --out runs/directive05/causal-demo.json
python3.11 -m benchmarks.directive05_workbench runs/directive05/workbench-recording.json \
  runs/directive05/workbench.html --demonstration runs/directive05/causal-demo.json

(cd "$FORKPOINT_KIT" && python3.11 -m harness run \
  --cmd 'python3.11 -m forkpoint' --script examples/scripts/demo_script.json --mode ai_only)
docker load -i runs/directive05/forkpoint-amd64.tar.gz
python3.11 -m benchmarks.directive04_deployment --kit "$FORKPOINT_KIT" \
  --platform linux/amd64 --image forkpoint:directive05-amd64 --out runs/directive05/offline-check
```

For a fresh source build use `docker build --platform linux/amd64 -t forkpoint:directive05-amd64 .`, then run the same acceptance. Record native host identity before labeling a run native. On an authorized T4 host append `--require-t4`. The benchmark labels are now opened and reruns are reproduction only.

## M. Remaining work

- Engineering: Compare turn allocation on another sealed set, explicitly accounting for unanswered counterfactuals. Broader source and causal coverage and stronger contribution evidence remain open.
- Hardware: Native AMD64 and actual T4 require an authorized host. Repeat the same offline acceptance there and record the host identity.
- Human acceptance: Protocol validation and synthetic labels leave interviewer judgment and fairness to human evaluation.
- Participant documents: The participant owns the required personal documents, hardware sign-off and submission.
- Optional Workbench extension: Interactive validation for arbitrary experiment parameters.
