# Forkpoint Directive 03 engineering report

2 December 2026 · IST

The new frontier maintains alternative explanations across actual answers, scores independently validated experiments, and exposes its decisions for replay. It isolated all four target misconceptions in the sealed two-question condition, tying a strong fixed ordering. At a larger question cap it used fewer questions and gathered fewer independent observations. The live four-question interview showed no improvement over Directive 02.

## Source and concurrent work

The clean starting revision was `c8deb7a2602d4c1c029bc4f361f7c56934cd1756`. All 32 baseline tests passed. The candidate runtime, scoring policy and selector were frozen at `31c86cbb364144eed7a3d3d5c70e26c5a3ad5324` with tree `3bac0dc470cf254cf810418f8c53ad77c7df2fd6` at 08:40:52. The independent sealed fixture author committed the source and labels at 08:41:42, before executing the sealed run against that exact runtime. The final runtime revision `ae32740` adds a standalone history utility and extracts the existing committed-source lookup into a shared helper. Selection, answer extraction and scoring stayed frozen. Other changes add benchmarks, a focused fairness test, and engineering evidence. The official harness, schemas and personal submission documents were untouched.

Three workers initially ran on independent worktrees under `/tmp/forkpoint-directive03.nKUu0Zx5/`. The original sessions ended before producing commits. The frontier worker reported a usage limit. The lead reviewed and retained its draft, whose last modification was 00:47:14. The resumed workers used their existing semantic and evaluation worktrees while the lead integrated the frontier in `main`.

| Workstream | Worker and recorded activity | Ownership and result |
| --- | --- | --- |
| Frontier | `/root/frontier03`, prior session, draft present at 00:47:14 | `directive03/frontier`, new `forkpoint/frontier.py`. The lead completed the tests and live integration at `31c86cb`. |
| Semantic adapters and counterfactuals | `/root/semantics03` started 00:44:57. `/root/resume_semantics03` committed at 08:37:50 and 08:38:27. | `directive03/semantics`, language and counterfactual modules and tests. Worker commits `7bee7df`, `1a95c08` integrated as `ed07680`, `183a78c`. Worker tested the integrated adaptation path independently. |
| Independent evaluation | `/root/evaluation03`, prior session. `/root/resume_eval03` had a surviving artifact at 08:36:13, sealed fixtures at 08:41:42 and final live results at 08:42:02. | `directive03/evaluation`, independently specified tables, policies and replay. Worker commits `2cc452a`, `76c3bfe`, `89b9230`, `1d4a254`, `bffbf83` integrated as `2b38553`, `643244e`, `f155005`, `a1a443f`, `8da2a1d`. |
| Offline model | `/root/local_eval03`, 08:37:25–08:38:07 for the primary run | Isolated temporary directory and single inference lease. Verified the artifact, ran two sweeps, captured failure examples, and stopped its server. The production image gained no model. |
| Chronograph | `/root/resume_semantics03`, separate follow-up committed at 08:50:44 | `directive03/history`. Worker commit `b14ddd5` integrated as `ae32740`. Lead reproduced the history traces and checked the shared loader against both frozen official matrices. |

The resumed semantic, evaluation and model work overlapped during the 08:37–08:38 window. The independent evaluator checked the frozen runtime and confirmed the live comparison and qualification limits. The semantic reviewer independently checked live threshold grading, unrelated overrides and lexical rejections, then identified two issues. The final runtime requires resolved source and the current exact answer before updating a frontier. Its adaptation prompt states the initial state, event alphabet and replay depth.

## Engine capabilities

| Capability | Evidence and scope |
| --- | --- |
| Hypothesis frontier | Each source atom retains a pinned reference, code-derived rivals, scoped claims, current-turn quotes, active and ambiguous explanations, and bounded eliminations. Tested prediction vectors can share a ranking representative while provenance stays distinct. Unknown predictions contribute no known separation. |
| Question policy | The selector prioritizes candidate-supported separations, known pairs, uncovered requirements and concepts, independent evidence, then event and search cost. It reserves questions for uncovered areas, accepts actual-question overrides, and records why it stopped. Bounded lookahead was left out of the shipped algorithm. |
| Answer intelligence | The parser independently resolves a reported outcome and a supported guard explanation. It handles some paraphrases, mixed true and false reasoning, integer expressions, and bounded ambiguity. Conditional answers with unverified assumptions abstain. Free-form temporal and causal reasoning remain partial. |
| Cross-language capabilities | Tier 2 local guards and comparison returns in JavaScript, TypeScript, Java and C under explicit primitive integer assumptions. JavaScript coercion, unsupported C integer behavior and ambiguous lexical fragments abstain. Only Python has Tier 3 finite-state witnesses. Of 158 safely indexed official source files, one additional local guard matched, in Java. |
| Counterfactuals | Four independently checked families cover threshold shifts, duplicate events, event reordering and changed initial state. Pure Python source replay verifies alternatives over the declared finite domain and can expose a shortest counterexample. |
| Chronograph | Standalone experimental comparison of `main` and its first parent. It checks same-path, same-function Python transitions with a shared typed initial state and finite event domain. Every observed difference has a separate source replay and revision-specific citations. |
| Assessment and contribution | An exact named contribution can be linked to committed code while attribution stays unresolved. A correct changed behavior followed by a different valid comparator supports scoped level 4 adaptation. Broader level 3 rationale, multi-module contribution attribution and broader job-fit coverage remain open. |
| Outside the release | More general language semantics, a validated local-model gateway, live lookahead, interface work and T4 certification remain pending. |

In the official Campus Eats case, Forkpoint asked whether the Java guard on `Wallet.java` line 31 takes its branch at zero. Both scripted answers predicted the correct outcome. The answer with a correct exact explanation earned level 2. The answer that claimed the guard evaluated to false produced a separately contradicted reasoning note and a null understanding level. The unchanged harness accepted both. [Java guard traces](validation/directive03/harness-java.json)

The counterfactual relay fixture raised a threshold from `signal >= 7` to `signal >= 8`. The candidate predicted `wire` and proposed `signal > 7`. The independent oracle confirmed agreement from the declared start across bounded event sequences and the interview assigned scoped level 4. Retaining the original condition `signal >= 7` produced the one-event counterexample `[7]`, with `wire` under the requirement and `relay` under the proposal. The interviewer asked the candidate about that scenario. Both scripted interviews passed the official harness. [Counterfactual traces](validation/directive03/harness-counterfactual.json)

In the live equipment-service fixture, a candidate claiming retention removed the reset rival from the active interpretations for that exact policy question. The frontier retained the unresolved initial-state-guard model. The interviewer then isolated `audit`. A candidate claiming a reset kept all three models active, added candidate provenance for the reset rival, and received the discriminating sequence `checkout, audit` next. [Live frontier and selection records](validation/directive03/live-directive03.json)

Chronograph found a retry boundary change on the single event `3`, with `retrying` before and `stopped` after. A separate access-lock history required `authorize, open`, which yielded `authorized → open` before and `authorized → locked` after. A guard rewrite agreed on the explored domain, and an external-call revision abstained. The tool compares committed source even when the working copy differs. It records no inferred developer motivation or authorship. [Chronograph traces](validation/directive03/chronograph.json)

## Independent comparative evaluation

The common witness bank used independently authored transition tables and exhaustive finite-domain minima. Every method had the same actual-question cap and saw the same opening question. The reduced study compares source questions (`B0`), adaptive coverage (`B2`), an independently validated fixed bank (`B3`), global static optimization (`B4`), static ordering optimized for the opening question (`B4-target`), a reduced Directive 02 rule (`P1`), and the production frontier selector (`P2`). The no-updates ablation uses the same bank and removes candidate-conditioned frontier updates. The separate `P1`/Directive 03 `P3` live study replays the two actual interview runtimes with the same cap.

| Partition and cap | Source B0 | Coverage B2 | Fixed B3 | Global B4 | Opener-optimized B4 | D02 rule P1 | Frontier P2 | Frontier without updates |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Development and validation, 2 | 0/7 | 3/7 | 3/7 | 5/7 | 7/7 | 7/7 | 7/7 | 3/7 |
| Sealed, 2 | 0/4 | 2/4 | 2/4 | 4/4 | 4/4 | 4/4 | 4/4 | 2/4 |
| Sealed, 10 | 0/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 | 4/4 |

Cells report isolated target misconceptions. Repeated trials come from paired response profiles and budgets. They are not additional independent repository families. The two-question evidence shows that updating the frontier matters against the ablation and ordinary fixed order, while the strongest static ordering reaches the same target rate.

| Partition and cap | Frontier P2 concept observations / actual questions | Opener-optimized B4 observations / actual questions |
| --- | ---: | ---: |
| Development and validation, 2 | 18 / 92 | 21 / 94 |
| Development and validation, 10 | 37 / 164 | 50 / 301 |
| Sealed, 2 | 12 / 52 | 12 / 52 |
| Sealed, 4 | 12 / 74 | 16 / 104 |
| Sealed, 10 | 12 / 74 | 16 / 130 |

At the ten-question cap the sealed frontier used 56 fewer questions and collected four fewer distinct concept observations. The measured density was 0.162 observations per actual question versus 0.123 for the strongest static ordering. The breadth reduction matters for an interviewer covering several concepts.

The 1,152 development and validation trials had 7/7 valid shortest witnesses. Replay reproduced trial digest `8d8e0b36dc35f7710ff2dc9c71c819fc968fd174bf8e046940610fe78ae683e8`. The separately authored sealed run had 648 trials, 4/4 valid shortest witnesses and one unsupported family that abstained. Both experiments recorded zero incorrect contradictions under their synthetic labels. The uncompressed sealed file SHA-256 is `bc68ef8efc13d8e452347ba61893474984ae358ef07e7e6634026ccda32333cb`. The compressed files include turn records, per-family results, unknowns, search cost, evidence counts and paired outcomes. [Development and validation data](validation/directive03/development-validation.json.gz) · [Sealed holdout data](validation/directive03/sealed-holdout.json.gz)

The live replay found the same result for both releases. Each isolated 2/5 target misconceptions across 17 profiles and 68 actual questions, with ten independent concept observations. In the three misses, the opener covered another behavior. The next two turns stayed on that behavior's singleton and ordered contrast, then the planner reserved an ownership turn. The targeted misconception stayed untested. The live experiment therefore supports narrowing the benefit claim to controlled allocation among already identified rival hypotheses. It provides no evidence of greater end-to-end assessment quality. The measured local model failed the extraction gate, so the retrieval-model baseline was left unmeasured. Independent grouping and counterfactual scheduling ablations are also open. [Directive 02 live data](validation/directive03/live-directive02.json) · [Directive 03 live data](validation/directive03/live-directive03.json)

A separate exploratory minimax check compared greedy starts with two-step planning on five analyzable atoms in the opened witness bank. All five tied on worst-case remaining interpretations after two probes, while partition evaluations rose from seven to eleven. Two-step planning was left out of the live engine. [Lookahead results](validation/directive03/lookahead.json)

## Offline answer model

The deterministic parser moved from 13/20 to 16/20 equivalent answer variants decoded correctly, preserved 9/9 changed answers, and abstained on four equivalents. This is an opened 29-answer diagnostic set. A separate focused test held technical assessment steady under synthetic name and school substitutions and two forms of a retention answer. [Deterministic answers](validation/directive03/paraphrases.json)

The cached LFM3-1.7B Q4_K_M was run on the Apple M5 Pro CPU using `llama-server` `33aeb17`, offline and bound to loopback, with one slot, 1,024 context tokens and at most 96 output tokens per request. The quantized artifact is 1,099,627,008 bytes, at revision `324ec054af9ebcf0b5f0aa4f11ed0badda255852` under the LFM Open License v1.0. Local SHA-256 `afaa5ae21ed8fb9e21aa99f17cc8b02942214e2987600acb47c12f7baa40521e` matched published metadata. The earlier Qwen 4B candidate remained unavailable locally. [Pinned LFM artifact](https://huggingface.co/lmstudio-community/LFM3-1.7B-GGUF/blob/324ec054af9ebcf0b5f0aa4f11ed0badda255852/LFM3-1.7B-Q4_K_M.gguf)

The model correctly recognized 10/20 equivalents and 9/9 changed answers, abstained on seven equivalents, and created three false contradictions. It passed 1/3 controls. The injection control yielded a false proposition with a verbatim quote, showing why span presence alone is an insufficient authority check. Applying the measured model outputs as a simulated fallback improved equivalent matches from 16 to 17 and introduced one false contradiction. The candidate was rejected for production scoring.

Startup to readiness took 1.872 s, and the first measured request took 0.918 s. Warm p50/p95/max were 0.587/0.801/0.812 s. Sampled server RSS peaked at 2.15 GiB. Same-server replay matched 32/32 validated results and controls. The diagnostic and primary servers exited cleanly. [Comparison and settings](validation/directive03/model-comparison.json) · [Raw failure examples](validation/directive03/model-diagnostic.json) · [Cold requests](validation/directive03/model-cold.json) · [Warm requests](validation/directive03/model-warm.json)

## Official validation and resources

All six official candidates passed both interview modes on macOS and offline Linux ARM64 Docker. Each frozen platform matrix covered 36 actual questions and 644 evidence-reference occurrences with zero warnings, validation failures or timeouts. Replay was identical and reversing ranking inputs preserved the result on both platforms. Four additional controlled stateful interviews passed. Two Java and two counterfactual scripts passed on the unchanged harness. The final test suite has 55 passing tests, including the name and school substitution test and five history tests. Independent acceptance of the original frozen archive covered its 49 tests. The post-history matrices reproduced all 336 interview replies and both ranking orders exactly. [Native results](validation/directive03/harness-native.json) · [Docker results](validation/directive03/harness-docker-arm64.json) · [Stateful harness results](validation/directive03/harness-synthetic.json) · [Final release regression](validation/directive03/chronograph-harness-regression.json)

| Metric | macOS ARM64 | Linux ARM64 Docker |
| --- | ---: | ---: |
| Preparation p50 / p95 / maximum | 440 / 573 / 573 ms | 346 / 542 / 542 ms |
| Suggestion p50 / p95 / maximum | 0.095 / 0.242 / 0.356 ms | 0.506 / 0.985 / 1.430 ms |
| Six-report ranking | 46.4 ms | 228.5 ms |
| Python process peak RSS on a 14-call replay | 23.1 MiB | 23.4 MiB |

The table reports measurements at the frozen revision. Docker disabled networking and used a read-only data mount. RSS measures the sampled Python process, with separate child observations where available. The runtime stayed within official limits on the two tested platforms. No authorized NVIDIA T4 was available and no T4 latency or VRAM result was recorded. [Memory observations](validation/directive03/memory.json)

## Reproduce

Run from the project directory with the organizer's unpacked kit separately. The exact comparison revision can be checked out without changing the current worktree. A rerun of the opened sealed data reproduces an existing result.

```sh
export FORKPOINT_KIT=/absolute/path/to/starter-kit
mkdir -p runs
python3.11 -m unittest discover -s tests -v
python3.11 -m benchmarks.official_matrix --kit "$FORKPOINT_KIT" --out runs/directive03-native
docker build -t forkpoint:directive03 .
python3.11 -m benchmarks.official_matrix --kit "$FORKPOINT_KIT" \
  --docker-image forkpoint:directive03 --out runs/directive03-docker
python3.11 -m benchmarks.harness_stateful --kit "$FORKPOINT_KIT" --out runs/directive03-synthetic

git worktree add --detach runs/directive03-frozen 31c86cbb364144eed7a3d3d5c70e26c5a3ad5324
git worktree add --detach runs/directive02-runtime c8deb7a2602d4c1c029bc4f361f7c56934cd1756
python3.11 -m benchmarks.directive03 --engine runs/directive03-frozen --out runs/directive03-controlled.json
python3.11 -m benchmarks.directive03 --engine runs/directive03-frozen --sealed --out runs/directive03-sealed.json
python3.11 -m benchmarks.directive03_live --engine runs/directive03-frozen --budget 4 --out runs/directive03-live.json
python3.11 -m benchmarks.directive03_live --engine runs/directive02-runtime --budget 4 --out runs/directive02-live.json
python3.11 -m benchmarks.directive03_lookahead --out runs/directive03-lookahead.json
python3.11 -m unittest discover -s tests -p test_chronograph.py -v
python3.11 -m forkpoint.chronograph /absolute/path/to/repo src/transition.py \
  --authorized-root /absolute/path/to/authorized-root
```

On an authorized NVIDIA machine the official matrix runner accepts `--docker-image forkpoint:directive03 --gpus-all`. The model diagnostic uses `python3.11 -m benchmarks.local_model_probe --port PORT` with the checksum-verified artifact already loaded by an offline local server. The next competitive comparison would need a newly sealed family and a test of whether shifting verified-behavior follow-ups toward uncovered atoms improves live breadth while preserving assessment quality.
