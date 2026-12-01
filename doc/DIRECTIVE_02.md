# Forkpoint Directive 02 engineering report

2 December 2026 · IST

Forkpoint now finds and independently checks shortest distinguishing event sequences for supported Python transition bodies. Candidate answers can change the next experiment. The final package passed the official native and offline Docker matrices. The controlled comparison tied a fixed witness bank on two cases, and NVIDIA T4 validation remains blocked.

## A. Source identity

- Project root is `/Users/abhijeetmiskin/AppData/IICPC`. The initial files had no Git metadata. The seven baseline tests passed before the baseline was committed as `42fb8b87d017ad29853482adba6bde70b3ca26ab` on `main`. Its Git tree is `1ec6a50a653cfeebb7a2371bda031c638ca4ffdb`.
- The assessment and witness policy was frozen at `8484ff49b816e9b5ee88e9a27c0da6a863b5a064` before the sealed fixture was authored. The final runtime candidate is `98aac22ef998210f5fb9715f82fd7dd1d79507f2`. Changes after the policy freeze close a failed-session restart gap. The semantic compiler, witness search, oracle, and scoring policy are identical across these two revisions.
- Runtime changes are in `forkpoint/` and `Dockerfile`. Tests, independent benchmarks, and engineering evidence are in `tests/`, `benchmarks/`, and `doc/`. The existing blueprint remains at `Forkpoint.md`. The two participant-authored submission documents were not created or edited. The baseline and final runtime commits have clean working trees at their recorded checkpoints.
- The official starter kit and statement were reused from the verified local copy. The starter ZIP SHA-256 is `cf4e20bbc3a808cb73950d107860712b80f5c8405b8f40cf3e350f4415142337`. The statement PDF SHA-256 is `e0c9a56b9ba8cebf2b33d0c5c0733de27786aac6bb26073d507d112ea57ca3b3`. The harness and schemas were used unmodified. [Problem statement](https://drive.google.com/file/d/1OrSAri0b0zV7wlZkCemVz1pgIPsQoNTk/view) · [Starter kit](https://drive.google.com/drive/folders/1nsqbtnktHKO9HSg0QLYa8WURr8LqVoSh)

## B. Concurrency and review

All three worker worktrees were based on `42fb8b8` under `/tmp/forkpoint-directive02.wkcjiD2z/`. The first tasks overlapped from 00:21:56 to 00:27:15 IST. Worker commits below are the original branch commits. Related commits on `main` were integrated by cherry-pick.

| Worker | Recorded work window (IST) | Ownership | Branch commits and review |
| --- | --- | --- | --- |
| Lead integrator | Baseline at 00:21:11, policy frozen at 00:32:25, restart fix at 00:36:09 | `main`. Interview policy, claims, evidence, rank, wire protocol, integration | `8484ff4`, `98aac22`. Semantics worker reviewed binding, grading and typed outcomes. Validation worker reviewed the frozen engine and independently retested restart handling. |
| `/root/repository` | 00:21:40–00:28:28, model follow-ups 00:31:01–00:32:53 and 00:33:25–00:35:33 | `directive02/repository`. Repository, preparation, language structure and focused tests. Later model and T4 feasibility. | `23c2869` integrated as `63aeca5`. Lead and validation worker reviewed the Git boundaries and source evidence. |
| `/root/semantics` | 00:21:43–00:27:15, integration findings retested at 00:29:45 | `directive02/semantics`. Semantic IR, oracle, witness search and source-semantic tests. | `a52855b` integrated as `7affccd`. Validation worker tested independent observations, declaration provenance and shortest-path claims. |
| `/root/validation` | 00:21:56–00:34:56, restart review 00:36:20–00:36:57 | `directive02/validation`. Independent acceptance, benchmark datasets, harness runners and sealed audit. | `5d6a6a9`, `3822b96`, `102af09`, `381801a`, `0432e7e` integrated as `b8fb551`, `8f84643`, `1b4142c`, `5d5f449`, `b150343`. Lead reviewed fixture provenance and reproduced the harness and controlled comparison. |

Repository snapshots feed the semantic compiler and static structural extraction. Search pairs the compiled reference with a rival model. The independent AST replay gates experiments before the interview can offer them. A session-local ledger resolves exact answer and code references before the report assigns a level. Ranking consumes final reports through the separate official method.

## C. Feature ledger and contracts

| Capability | Status | Evidence or remaining scope |
| --- | --- | --- |
| Official adapter, both modes, read-only Docker and six-candidate ranking | Verified end to end | Native and Docker matrices, protocol edges, permutation equality and fresh-process replay. |
| Repository and resume analysis | Verified end to end for supplied cases | All twelve supplied repositories had committed-source evidence. Exact URL, name and conservative fallback matching, atomic claim checks, build status and ambiguous or missing paths are covered by focused tests. Compound claims remain unresolved. |
| Multilanguage extraction | Implemented and unit-tested | Conservative declarations and source signals for Python, JavaScript and TypeScript, Java and C/C++. Behavioral replay is limited to supported Python. |
| Boundary and finite-state semantics | Verified end to end within the supported fragment | Integer comparison boundaries and pure transition bodies with literal states/events and bounded guards. External calls, arbitrary globals, module initialization effects, concurrency and unbounded computation abstain. |
| Competing models and shortest witness | Verified end to end | Stable product-state BFS over a finite alphabet, independent replay, singleton contrast and explicit work limits. A search without a witness establishes no equivalence. |
| Candidate claims and adaptive interview | Partially implemented | Structured answer spans, explicit ambiguity, conditional trace selection and narrow actual-question rebinding. The deterministic grammar has measured language gaps. |
| Assessment and ranking | Partially implemented | Scoped level 2 understanding and matching trace requirements, evidence grouping, conflict abstention and deterministic standalone ranking. Design rationale and adaptation scoring are open. Ownership stays Inconclusive when contribution evidence cannot establish attribution. |
| Local model | Blocked for measured evaluation | The pinned artifact and a compatible local server binary were identified. Weight acquisition did not complete. The core stays CPU-only. |
| T4 acceptance | Blocked | No verified authorized T4 device or remote runtime was available. |
| Chronograph, Constraint Shift, visual workbench and sourcing | Planned | Optional expansion remains behind the assessment and competitive-validation gates. |

The typed public-to-internal boundary leaves the official response shape unchanged. Relevant records are `Snapshot`, `Source` and `Symbol` for committed source, `ResumeClaim` and `RequirementMatch` for preparation, `BehaviorAtom` and typed IR instructions for semantics, `Hypothesis`, `Scenario`, `StatefulWitness` and `OracleResult` for experiments, and `CandidateProposition`, `EvidenceRecord`, `InterviewState`, `SkillAssessment` and `RankingDecision` for interview results. Witness identity includes the pinned atom, hypothesis and ordered scenario. Unknown oracle results are distinct from the scalar `None`.

## D. Signature algorithm trace

The synthetic relay router commit is `26800b8efc785509b433f07e8bdb88b9bba406f4`. The relevant body is `relay_router.py` lines 4–9. Lines 1–2 declare the initial state and finite alphabet. The body changes route on ordered threshold comparisons and returns its input state on the remaining path.

The candidate said “It returns the initial state”. Forkpoint recorded a reset-on-retention proposition and asked for the output after the automatically selected events `7, -1`, starting from `wire`. No single event distinguishes the models on that alphabet.

| Step | Carried-state model | Candidate reset model |
| --- | --- | --- |
| Start | `wire` | `wire` |
| Event `7` | `relay` | `relay` |
| Event `-1` | `relay` | `wire` |

The restricted source-AST interpreter replayed the committed body and independently returned `relay`. A worker-authored transition table confirmed the complete trace. The candidate answered `wire` to the ordered replay, producing a contradicted note with the exact quote and committed lines. The next question isolated event `-1` from `wire`, where the oracle returned `wire`. A second run opened with the carried-state explanation, which led to the single-event question first and then the ordered trace. That run established scoped understanding level 2. Both runs left authorship Inconclusive. [Full synthetic transcripts](validation/directive02-synthetic.json)

The sealed incremental-index fixture was committed independently at 00:33:33 after the policy freeze at 00:32:25. On an archive of that frozen revision, the reset rival needed three events `merge, merge, poll` with trace `1 → 2 → 2` versus `1 → 2 → 0`. The initial-state-guard rival needed two events `merge, merge` with trace `1 → 2` versus `1 → 1`. Exhaustive enumeration using independently authored transition tables confirmed both minima, and one dynamic-dependency fixture abstained. [Sealed audit](validation/directive02-sealed.json)

## E. Official harness results

All sample runs used the organizer's three-turn demo script and shared job description. Every row passed schema and evidence checks with three actual questions and zero warnings or failures on both platforms. Each matrix checked 652 evidence reference occurrences, including repeated references. Every project was represented with committed source, and the supplied failed build retained its failure status. This checks compatibility and grounding of references. The official placeholder answers do not provide assessment quality labels.

The official limits are 600 seconds each for preparation and ranking, 20 seconds for other calls, and ten actual questions per interview. Neither matrix recorded a limit violation.

| Candidate | Mode | macOS start (ms) | Docker start (ms) | macOS slowest suggestion (ms) | Docker slowest suggestion (ms) |
| --- | --- | ---: | ---: | ---: | ---: |
| candidate_01 | `copilot` | 809.6 | 420.6 | 0.246 | 0.729 |
| candidate_01 | `ai_only` | 584.2 | 363.8 | 0.146 | 0.764 |
| candidate_02 | `copilot` | 491.8 | 333.0 | 0.184 | 0.521 |
| candidate_02 | `ai_only` | 497.5 | 344.4 | 0.199 | 0.587 |
| candidate_03 | `copilot` | 518.0 | 352.9 | 0.201 | 0.577 |
| candidate_03 | `ai_only` | 547.1 | 368.6 | 0.226 | 0.690 |
| candidate_04 | `copilot` | 376.0 | 347.6 | 0.297 | 1.164 |
| candidate_04 | `ai_only` | 337.0 | 312.2 | 0.166 | 0.649 |
| candidate_05 | `copilot` | 418.4 | 335.6 | 0.169 | 0.656 |
| candidate_05 | `ai_only` | 406.4 | 332.7 | 0.156 | 0.578 |
| candidate_06 | `copilot` | 439.5 | 311.7 | 0.210 | 0.635 |
| candidate_06 | `ai_only` | 440.4 | 325.8 | 0.224 | 0.693 |

Native and offline Docker ranking matched under reversed input order, and both harness replay runs had identical replies. Four additional synthetic harness runs passed with distinct condition-driven follow-ups. The protocol edge runs covered zero, one and ten actual questions, an unanswered suggestion, and AI-only termination at seven questions when the grounded bank ran out. Repeated suggestions and consecutive sessions were also tested directly. [Native matrix](validation/directive02-native.json) · [Docker matrix](validation/directive02-docker-arm64.json) · [Protocol edge results](validation/directive02-protocol-edges.json)

## F. Controlled comparisons

| Experiment | Actual result | Scope |
| --- | --- | --- |
| ADW versus fixed prevalidated bank | Both separated 2/2 pairs with median witness length 2 | Both covered the same two finite alphabets. The comparison shows a tie. |
| Independent trace audit | 2/2 emitted witnesses matched the complete independent trace and the shortest bound | Twenty-five compile/search repetitions per supported family reproduced the same result. |
| Sealed post-policy family | 2/2 pairs with independently confirmed minima of 3 and 2 | Different nested-state and event semantics. This check did not compare interview quality. |
| Unsupported semantics | 1/1 abstention in each independent audit | Two unsupported cases total. |
| Claim paraphrases | 13/20 equivalent variants recognized, 7 abstained, 9/9 meaningful changes recognized | Zero wrong single classifications on these 29 English examples. Broader language fairness is unmeasured. |
| Synthetic adaptive interview | 4/4 runs passed and both family pairs showed a different next question | The reference answers earned scoped understanding. Contradictory rival answers yielded null understanding. |

The controlled studies measure behavioral trace generation and narrow answer extraction. Broader retrieval-plus-model, coverage-planner, and ablation comparisons remain unmeasured. The fixture results cannot establish superiority, real hiring validity, or a human ownership false-positive rate. [Comparison data](validation/directive02-baselines.json) · [Paraphrase data](validation/directive02-paraphrases.json)

## G. Security and fairness

Thirty-two tests passed on the final runtime. Coverage includes committed-source selection despite a dirty working tree, symlink and alternate-object rejection, authorized roots, malformed JSON, sanitized diagnostics, fabricated citation rejection, previous-answer reuse, question overrides, the ten-turn limit, and ranking conflicts. The read-only Git data view ignores candidate Git configuration. The runtime does not import candidate code, run build commands, or install candidate dependencies.

Independent review exposed an overly broad guard-policy question, a typed `None` ambiguity, same-source override ambiguity, and prior-session notes surviving a malformed second start. All were corrected and covered by targeted tests. The reviewer separately tried four rejected direct starts and five rejected JSON-lines starts against the final runtime. Each cleared prior state. Malformed record calls preserved the live interview and still allowed a valid answer. The official harness uses a fresh process per interview. Native mode trusts the caller-provided harness layout unless `FORKPOINT_DATA_ROOT` is set. Docker enforces `/data`.

The engine grades grounded technical propositions and emits uncertainty for unsupported or ambiguous answers. It does not derive merit from identity, school, answer fluency or resume length. Seven equivalent paraphrases still abstained in the controlled audit. Demographic substitution at scale, controlled contribution histories and human fairness validation are open.

## H. Performance and offline execution

Measurements used Python 3.11.18 on an Apple M5 Pro running macOS 26.3, and a Linux ARM64 Docker image on the same host. Preparation includes application or container startup because the harness measured the JSON-lines interface. There were twelve preparations and thirty-six suggestions per platform. Tests ran as development workloads. They do not isolate every component's cold and warm time.

| Metric | macOS ARM64 | Linux ARM64 Docker |
| --- | ---: | ---: |
| Preparation p50 / p95 / max | 466 / 810 / 810 ms | 340 / 421 / 421 ms |
| Suggestion p50 / p95 / max | 0.127 / 0.246 / 0.297 ms | 0.392 / 0.764 / 1.164 ms |
| Six-report ranking, forward | 39.2 ms | 250.7 ms |
| Python process peak RSS on a 14-call sample replay | 23.1 MiB | 22.8 MiB |

The macOS maximum child RSS was 4.4 MiB and is a separate peak. The Linux child RSS counter was unavailable. The Linux cgroup peak on the measured replay was 17.1 MiB, which uses container accounting and is distinct from process RSS. The applications used CPU only. No actual T4 latency, total host-memory peak or VRAM was measured. An AMD64 package build was stopped before producing a runnable image. [Memory observations](validation/directive02-memory.json)

The harness ran Docker with networking disabled and the data mount read-only. The local T4 probe found no NVIDIA device or configured authorized T4 runtime. No cloud job or paid service was started.

A local model experiment was prepared for Qwen3-4B Q4_K_M at revision `bc640142c66e1fdd12af0bd68f40445458f3869b`, Apache-2.0. The published 2,497,280,256-byte artifact has SHA-256 `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. The local Metal llama-server executable reported version `1.0.0-dev` at commit `33aeb17`. Two range requests timed out at 101–147 kB/s. Those transfers imply over four hours for the artifact at the observed throughput. No model loaded. Structured-output reliability, inference latency, ranking value and memory remain unmeasured. [Pinned upstream artifact](https://huggingface.co/Qwen/Qwen3-4B-GGUF/blob/bc640142c66e1fdd12af0bd68f40445458f3869b/Qwen3-4B-Q4_K_M.gguf) · [llama.cpp structured output guide](https://github.com/ggml-org/llama.cpp/blob/master/grammars/README.md)

## I. Reproduction and highest-priority gaps

Run from the project root after unpacking the official kit separately.

```sh
export FORKPOINT_KIT=/absolute/path/to/starter-kit
python3.11 -m unittest discover -s tests -v
python3.11 -m benchmarks.official_matrix --kit "$FORKPOINT_KIT" --out runs/directive02-native
docker build -t forkpoint:directive02-final .
python3.11 -m benchmarks.official_matrix --kit "$FORKPOINT_KIT" \
  --docker-image forkpoint:directive02-final --out runs/directive02-docker
python3.11 -m benchmarks.harness_stateful --kit "$FORKPOINT_KIT" --out runs/directive02-synthetic
python3.11 -m benchmarks.stateful_witness --repeats 25 --out runs/directive02-baselines.json
python3.11 -m benchmarks.sealed_witness --out runs/directive02-sealed.json
python3.11 -m benchmarks.answer_paraphrases --out runs/directive02-paraphrases.json
```

For an authorized NVIDIA host, build the image locally, run the same matrix with `--gpus-all`, and record device and host memory alongside the timings. Keep reports from hardware runs distinct from the ARM64 measurements above. The optional inference probe requires a checksum-verified model already loaded by a loopback llama.cpp server with reasoning disabled for the capped structured reply. Run `python3.11 -m benchmarks.local_model_probe --port 8080` for the frozen paraphrase set. The probe was syntax-checked and remains unrun with weights.

The main open work is contribution evidence and levels 3–4, broader answers and semantic families, a fair multi-baseline comparison, and real T4 verification. Unverified semantic coverage does not become a negative verdict.

## J. Participant acceptance

Review the supported source fragment, the finite search domain and the independent oracle. Confirm the observed distinction and the limits of the two controlled comparisons. Validate the final package on an authorized evaluation-equivalent T4 environment. The participant independently writes the required personal submission documents and decides the submission configuration.
