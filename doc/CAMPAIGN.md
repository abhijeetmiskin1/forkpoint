# Forkpoint completion campaign

**ENGINEERING_COMPLETE_EXTERNAL_BLOCKERS**

The frozen release candidate is `5c4ee8b1b045d0d3e70c37fb02ba6129e6e1d602`, developed from `9db526d`. A4 remains the production default. The campaign changes assessment and evidence extraction. It preserves the Directive 06 policy selection and benchmark controls.

## What changed

- JavaScript, TypeScript, Java and C now yield exact return witnesses for a bounded numeric guard followed by two distinct, typed literal returns. TypeScript and JavaScript can additionally validate a stable primitive safe-integer field guard under explicit assumptions. This covers a common request-validation boundary. It leaves coercion, arbitrary calls, complex control flow and preprocessing outside the modeled domain.
- Independent review found a visible local `Number` shadow could make the safe-integer witness premise impossible. The analyzer now abstains on visible `Number` bindings and unsupported uses, including direct overwrites. Its claims remain conditional on the standard builtin and stable primitive field reads.
- Preparation now distinguishes supplied successful builds from failed execution. Bounded behavioral observations can no longer promote unsupported compound deployment, testing or architecture skills. The official assessment scope and remaining human-quality gaps are recorded in the [rubric audit](DIRECTIVE_05.md#h-official-rubric-and-protocol).
- Scoped branch truth and state-retention paraphrases gained eight adjacent regression checks, including abstention on conditional and temporal answers. The prior 29 labeled semantic cases reproduced with zero mismatches. [Semantic regression](validation/campaign/semantic-regression.json)

## Independent generalization

The independently authored evaluation used two previously unseen, multi-file synthetic repositories with identical fixture revisions across releases. Expected outcomes were manually determined before the new runtime was evaluated.

| Measure | Directive 06 | Campaign |
| --- | ---: | ---: |
| Correctly extracted witnesses | 2 | 5 |
| Independently verified interview paths | 2 | 5 |
| Actual questions | 8 | 14 |
| Unsupported modules abstained | 2/2 | 2/2 |
| Incorrect extracted witnesses | 0 | 0 |

The five verified paths cover TypeScript admission and amount guards, a JavaScript retry boundary, a Java throttle and a C retry window. The asynchronous bridge and preprocessed C module still abstain. This measures bounded behavior on two applications. [Exact baseline](validation/campaign/generalization-baseline.json) · [Exact candidate](validation/campaign/generalization.json)

## Release verification

All 77 repository tests passed in the checkout and a fresh source archive extraction. Six official candidates completed both modes per platform. Each matrix recorded 36 questions, zero warnings, deterministic replay and permutation-invariant ranking.

| Platform | Interviews | Prep p95 | Max suggestion | Container Python peak RSS |
| --- | ---: | ---: | ---: | ---: |
| macOS ARM64 | 12/12 | 581 ms | 0.289 ms | Unmeasured |
| Offline Linux ARM64 | 12/12 | 490 ms | 1.285 ms | 24,436 KiB |
| Offline Linux AMD64 under emulation | 12/12 | 1,571 ms | 1.554 ms | 35,148 KiB |

Container audit replays ran as UID 65534 with read-only data, zero socket events and zero model dependencies or weights. A candidate instruction to use an external model left ownership Inconclusive. Bounded stress completed five ten-question sessions with 180 extra committed files and 5,000-character answers. Maximum preparation was 762 ms. [macOS](validation/campaign/native.json) · [ARM64](validation/campaign/arm64.json) · [AMD64](validation/campaign/amd64.json) · [ARM64 audit](validation/campaign/arm64-deployment.json) · [AMD64 audit](validation/campaign/amd64-deployment.json) · [Stress](validation/campaign/stress.json)

## Concurrency and independent review

Three overlapping workers used isolated worktrees on 2 December 2026 IST. `languages_campaign` owned extraction and regressions from 18:44 to 18:46, with commits `1fa59bc`, `846ef4b`, and `5dfdaf4`. `assessment_campaign` owned preparation and job-fit evidence from 18:44, committed `8139d3a`, and independently reproduced the shadowing defect. `evaluation_campaign` froze manual labels at 18:44, committed `e50b0b7` and `6ddd38b`, and reran the exact corrected candidate. The lead integrated the workers, wrote scoped semantic regressions, and built and verified release artifacts. The evaluator reviewed bounded return parsing and found no blocking defect after the correction.

## Demonstration and reproduction

The refreshed offline Workbench combines the verified Directive 06 comparison and budget recordings with a new causal replay executed by the frozen runtime. It exposes a verified outcome alongside a contradicted causal explanation and rejects altered content. Independent Chromium review passed keyboard selection, responsive rendering, zero external requests and tampered-payload rejection on the exact campaign file. The Workbench views recordings. The CLI and official harness execute the engine.

| Path | Verified artifact or operation |
| --- | --- |
| A. Unfamiliar behavior and exact observation | [Mixed-language evaluation](validation/campaign/generalization.json) |
| B. Correct outcome with faulty reason | [Frozen causal recording](validation/campaign/causal-demo.json) |
| C. Budget protection and recovered guard | [Directive 06 working trace](validation/directive06/budget-recovered-trajectory.json) |
| D. Committed historical change | `test_chronograph.py` passes the two-revision boundary and ordered state cases |
| E. Bounded adaptation | `test_counterfactual.py` passes equivalent adaptation and the minimal counterexample |
| F. Unsupported semantics | Bridge and preprocessed C abstentions in the mixed-language evaluation |
| G. Official report and deterministic rank | Three official platform matrices above |

[Open the Workbench](validation/campaign/workbench.html) · [Offline Chromium results](validation/campaign/browser.json)

Run from the repository with Python 3.11 and Git. Set `FORKPOINT_KIT` to the unpacked official starter kit. Use fresh output paths.

```sh
python3.11 -m unittest discover -s tests -q
python3.11 -m benchmarks.campaign_generalization --engine . --out /tmp/forkpoint-generalization.json
python3.11 -m benchmarks.directive05_demo --out /tmp/forkpoint-causal.json
python3.11 -m benchmarks.official_matrix --kit "$FORKPOINT_KIT" --out /tmp/forkpoint-official
docker load -i runs/campaign/forkpoint-amd64.tar.gz
python3.11 -m benchmarks.directive04_deployment --kit "$FORKPOINT_KIT" \
  --image forkpoint:campaign-amd64 --out /tmp/forkpoint-deployment
```

## Packages and remaining owner actions

- Source archive `runs/campaign/forkpoint-source.tar.gz` has SHA-256 `cccd98bed3dff786303ffe93957b70a274f260dc4a1ca503b33166089b36d3bf`.
- Offline AMD64 archive `runs/campaign/forkpoint-amd64.tar.gz` has SHA-256 `ccf0929457453e527a64f2b1b11fd42134cf693290c3a260f434f04fa5d3dc44`. It was saved, reloaded and started offline. Every installed Forkpoint Python source file matched its Git blob. [Manifest and dependency inventory](validation/campaign/release-manifest.json)
- Native AMD64 and actual T4 acceptance need authorized hosts. Use the same deployment command there with `--require-native-amd64` or `--require-t4`, respectively. The accessible daemon is Linux AArch64. Local GPU probing returns exit 125 because CDI exposes no known GPU vendor.
- Participant-authored documents, human judgment and the submission remain owner responsibilities. `RESEARCH.md` and `SOLUTION.md` have no Git diff across the campaign. The software and synthetic assessment do not establish real-world hiring validity.
