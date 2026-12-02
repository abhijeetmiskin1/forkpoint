# Forkpoint Directive 06

## A. Source provenance

Directive 06 began on a clean `main` at `ca9bac3`. The baseline suite passed all 67 tests. This report and the validation artifacts are stored separately from the frozen runtime. The participant documents `RESEARCH.md` and `SOLUTION.md` are outside the change set.

## B. Worker concurrency

Independent workers used three separate Git worktrees. `/root/budget06` owns the interview strategy and budget regressions, `/root/semantics06` owns deterministic claim verification and semantic regressions, and `/root/evaluation06` owns the sealed labels, comparator, and unseen repository checks. The lead owns deployment and Workbench. The evaluator sealed the labels at 11:07:02 IST in `84bd554` and wired paired replay at 11:07:29 IST in `019a708` while the runtime workers were active.

## C. Hybrid failure analysis

In the Directive 05 sealed air-quality case, the first answer correctly described state retention. H5 then spent Q2–Q4 on changed-scenario questions the responder could not substantiate. None resolved the live guard rival. A fallback to the globally highest-ranked replay still missed the guard by switching concepts. The corrected policy prefers a validated replay on the stalled concept when coverage reserves allow it. It isolated the guard at Q4 with the ten-question runtime and external cap-four evaluation. The answer predicted `queued`, while the validated result was `active`. The native four-question runtime still missed because official area reservations bound earlier. [Original trace](validation/directive06/failed-hybrid-trajectory.json) · [Corrected trace](validation/directive06/budget-recovered-trajectory.json)

## D. Evidence budget controller

`budget` records actual questions, remaining slots, independent progress, unresolved obligations, recent strategy outcomes, reservation and stopping reasons. Two stalled counterfactual turns suppress a third consecutive investment in the same strategy. The next validated replay can prioritize the same stalled concept. The selected default remains `legacy`. The deterministic `fixed` comparator uses source-prepared priorities plus actual-question deduplication and official area reservations. F0/F1 remain transition-only controls with access to the shared benchmark bank.

## E. Production policy comparison

The independent evaluator required protocol and proof integrity, then prioritized isolation, independent observations and question cost. A material lower-budget regression disqualified promotion. The final recommendation retains A4 as the production default and keeps B6 and F6 opt-in. F6 gains one observation at cap four and loses one isolated target at cap two. F0/F1 remain strongest for transition-only efficiency. F6 is a deployable adaptation with source-prepared ordering and official coverage reserves.

| Policy | Cap 2 isolation | Cap 2 observations / questions | Cap 4 isolation | Cap 4 observations / questions |
| --- | ---: | ---: | ---: | ---: |
| A4 | 3/4 | 7 / 26 | 4/4 | 10 / 52 |
| H5 | 2/4 | 2 / 26 | 3/4 | 5 / 52 |
| C5 | 2/4 | 8 / 26 | 2/4 | 11 / 52 |
| F0/F1 | 2/4 | 8 / 23 | 4/4 | 11 / 43 |
| B6 | 2/4 | 2 / 26 | 4/4 | 7 / 52 |
| F6 | 2/4 | 8 / 26 | 4/4 | 11 / 52 |

Across 455 trials, all matched frontier policies recorded zero false transition contradictions. At cap four, B6 reduced the longest consecutive unclear counterfactual streak from three to two and kept three verified counterfactuals. It recorded 21 strategy switches across 13 profiles. The independent audit flagged that an original-program reference table could be reused for a changed threshold. No answered trial used a threshold change. The benchmark now explicitly abstains when no independent changed-program label exists. Both frontier sets reproduced with identical stable trajectory digests after the correction. The fresh fixtures were specified independently before the runtime freeze. [Archived-runtime reference runs](validation/directive06/reference.json.gz) · [Directive 06 frontier](validation/directive06/frontier.json.gz)

## F. Semantic generalization

On 29 development cases, equivalent answers improved from 2/7 to 7/7 and meaning-changing answers from 4/7 to 7/7. Unsupported abstentions rose from 10/11 to 11/11 after removing a false unnamed-guard contradiction. Uncertainty stayed 2/2 and alternative proposals stayed 1/1. The one partial answer now verifies the correct outcome while leaving its rationale unresolved. The previous Directive 05 audit reproduced byte-for-byte. Its remaining conditional wording abstention was retained because the statement is narrower than the actual guard. [Baseline](validation/directive06/semantic-baseline.json) · [Updated](validation/directive06/semantic-updated.json)

## G. Unseen repositories

The independent suite prepared two previously unseen synthetic applications, each with two commits and multiple source files. It checked Python lease behavior against an independent transition table. Four Queue Dispatch predictions were verified, including two sequences and two counterfactuals. The mixed TypeScript, JavaScript, Java and C application exposed a generalization limit. Preparation found source and generic design topics, but the interview did not independently corroborate gateway semantics. Build records were omitted in this test. These results support narrow static generalization and leave cross-language semantic assessment open. [Baseline run](validation/directive06/unseen-baseline.json) · [Candidate run](validation/directive06/unseen.json)

## H. Official rubric audit

The protocol harness validates requests, output structure, evidence references, ranking and replay. The rubric separately requires judgment about contribution, reasoning and job fit. Protocol pass counts and synthetic isolation should be interpreted within those scopes. The official baseline and rubric walk-through are documented in [Directive 05](DIRECTIVE_05.md).

## I. Hardware status

The host is Darwin ARM64 and both Docker contexts use local sockets. The daemon reports Linux AArch64. Native AMD64 preflight exits 1 and records the architecture mismatch. The GPU probe exits 125 with `no known GPU vendor found` from CDI. No new remote host or cloud resource was used. [Hardware preflight](validation/directive06/hardware-preflight.json)

All 70 repository tests passed. The integrated candidate passed 36 official interviews across native macOS, offline Linux ARM64 and emulated Linux AMD64 with zero warnings. Each matrix covered both modes, 36 actual questions, identical replay and permutation-invariant ranking.

| Platform | Preparation p95 | Suggestion maximum | Ranking maximum | Container Python peak RSS |
| --- | ---: | ---: | ---: | ---: |
| macOS ARM64 | 892 ms | 0.362 ms | 61 ms | Unmeasured |
| Linux ARM64 | 596 ms | 3.650 ms | 271 ms | 24,396 KiB |
| Linux AMD64 under emulation | 2,604 ms | 1.995 ms | 359 ms | 35,132 KiB |

The bounded stress run prepared a repository with 180 additional committed files and completed five ten-question sessions with 5,000-character answers. Maximum preparation was 651 ms and maximum answer recording was 0.026 ms on macOS. This run does not test maximum-size ranking or parser input. [macOS](validation/directive06/native.json) · [ARM64](validation/directive06/arm64.json) · [AMD64](validation/directive06/amd64.json) · [Stress](validation/directive06/stress.json)

## J. Release artifact

The Directive 05 archive was verified against SHA-256 `f3e04b0dd5c1b659dcb805bba2c8f6896eeeb21c80449e125d2e13a021f1de24`. The loaded image is Linux AMD64 at `sha256:6fd2ba87285954b7111a3514c675068cdaef906ebc851e73a173f15052233d2e` with entrypoint `python -m forkpoint`. It is the archived Directive 05 control.

The fresh candidate source is `1385623f60ea23ed250cdbf5fc3f1b201bfb6a1c`. Its exact AMD64 archive is `runs/directive06/forkpoint-amd64.tar.gz`, SHA-256 `2a87092903d9851569d4d0ace5c37473e437fc277db90080b2eb1208329d9008`. The manifest records the Python version, installed package inventory, source hashes and official starter identity. The runtime requires neither network access nor model artifacts. [Candidate manifest](validation/directive06/release-manifest.json)

## K. Workbench

The existing Workbench is an offline recording viewer. An independent review passed the B6 budget inspector, keyboard selection, 390 px layout, zero network and page errors, and tampered payload rejection. [Open the Workbench](validation/directive06/workbench.html) · [Browser evidence](validation/directive06/browser.json) The exporter now combines checksum-verified comparison runs while retaining the source identity of each run. The browser exposes the recorded evidence budget when available. Archived recordings still render, with older demonstration runtime provenance shown as unrecorded when absent. Offline Chromium compatibility, responsive layout, and altered-payload rejection passed on the previous recording.

## L. Security and trust

The proof gate continues to bind scoring to the actual asked question and source evidence. Repository material is read through committed blobs. Both instrumented container replays ran non-root with read-only data and zero socket events, model packages or weights. An instruction embedded in a candidate answer left ownership Inconclusive. [AMD64 audit](validation/directive06/amd64-deployment.json) · [ARM64 audit](validation/directive06/arm64-deployment.json) The new causal guard check requires evidence that the cited guard is named before a deterministic contradiction can be recorded.

## M. Reproduction

Run from the repository with Python 3.11, Git, Docker and the separately unpacked starter kit.

```sh
python3.11 -m unittest discover -s tests -q
python3.11 -m benchmarks.directive06_semantic_audit --engine .
python3.11 -m benchmarks.directive06_unseen --engine . --out /tmp/forkpoint-unseen06.json
git worktree add --detach /tmp/forkpoint-a4 ca9bac3
git worktree add --detach /tmp/forkpoint-frozen06 1385623
python3.11 -m benchmarks.directive05_compare --engine /tmp/forkpoint-a4 \
  --directive06-holdout --policies A4 H5 C5 F0 F1 --trace-decisions --out /tmp/forkpoint-reference06.json
python3.11 -m benchmarks.directive05_compare --engine /tmp/forkpoint-frozen06 \
  --directive06-holdout --policies B6 F6 --trace-decisions --out /tmp/forkpoint-frontier06.json
python3.11 -m benchmarks.directive05_workbench /tmp/forkpoint-frontier06.json /tmp/forkpoint-workbench06.html \
  --comparison /tmp/forkpoint-reference06.json --budget 4 --production A4 \
  --demonstration doc/validation/directive05/causal-demo.json
docker load -i runs/directive06/forkpoint-amd64.tar.gz
python3.11 -m benchmarks.directive06_stress --out /tmp/forkpoint-stress06.json
python3.11 -m benchmarks.directive04_deployment --kit "$FORKPOINT_KIT" \
  --image forkpoint:directive06-amd64 --out /tmp/forkpoint-amd64-check
```

Add `--require-native-amd64` on the native AMD64 machine and `--require-t4` on the T4 machine. Use a fresh output directory for each execution.

## N. Remaining release blockers

- Engineering and evaluation: Hard four-question coverage reservations still crowd out behavioral replay. Mixed-language behavior, richer contribution evidence, maximum-size ranking stress and broader fairness remain open. The strongest tested production default is frozen.
- Hardware: Native Linux AMD64 and actual NVIDIA T4 acceptance require authorized hardware.
- Human acceptance: Official protocol tests and independently labeled synthetic outcomes do not measure human interview judgment.
- Participant-owned documents: `RESEARCH.md`, `SOLUTION.md`, hardware sign-off and submission remain participant-owned.
- Optional extension: The offline Workbench can replay recorded supported cases. A live interface and arbitrary witness verification are outside this release.
