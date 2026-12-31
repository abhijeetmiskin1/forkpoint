# Forkpoint
## Experimental software intelligence — from claims to independently validated behavior

**Project concept and engineering blueprint · v0.1 · 1 December 2026**  
**Competition:** IICPC Winter AI Hackathon 2026 — Asysment AI Interviewer track  
**Status:** proposed design, not an implemented or benchmarked system  
**Development model:** solo participant; local models; offline evaluation

> **One-line idea:** Forkpoint turns explanations of software into competing behavioral models, finds the smallest meaningful experiment that separates them, checks the result against real program evidence, and uses that result to guide the next technical question.

**Document boundary:** This is an AI-assisted product/engineering planning document, not the participant's required `RESEARCH.md` or `SOLUTION.md`, nor a draft of either. If retained in the competition repository, keep it under `doc/` (e.g. `doc/Forkpoint.md`). The participant must personally write the two required documents without AI drafting, rewriting or creation, and independently understand and validate every algorithm. All names, priorities, targets and architecture decisions below are proposals. No implementation, performance, novelty, legal/IP or human-assessment guarantee is claimed.

---

## 1. Product vision

Forkpoint is an experimental software intelligence engine. Its first application is project-grounded technical interviewing; its long-term product is a workbench that lets developers, reviewers and AI coding agents turn assumptions about a codebase into reproducible, inspectable tests.

Instead of accepting a plausible explanation, Forkpoint asks: **What observation would actually distinguish this explanation from another reasonable explanation?** It derives that observation from a repository, generates a minimal input or event sequence, establishes the expected result using a bounded analysis or an isolated experiment, and exposes the remaining uncertainty.

The ambition is to build a reusable capability, not a chatbot with a recruiting interface. The same core can support debugging, AI-generated code verification, regression discovery, project handover, developer onboarding and interactive software education.

### What changes for users

| Current approach | Forkpoint experience |
|---|---|
| Read a resume and ask generic questions | Match claims to the actual implementation, history and build evidence |
| Ask a model to score an answer | Translate supported parts of an answer into explicitly testable propositions |
| Ask another generic follow-up | Find a scenario where plausible explanations predict different outcomes |
| Trust a generated explanation | Inspect a source-linked witness, trace, or bounded proof and its assumptions |
| Treat a wrong answer as a negative verdict | Separate contradiction, uncertainty, miscommunication and ownership evidence |
| Receive an opaque score | Review the exact evidence, question, response and remaining ambiguity |
| Read a codebase manually after a handover | Reuse a bank of validated behavioral experiments |

### Non-goals

- Proving a person's identity, intelligence, honesty or authorship from answers alone.
- Running arbitrary untrusted repositories on the host or installing their dependencies during evaluation.
- Claiming universal program verification or a digital twin of arbitrary software.
- Detecting AI usage from writing style, nervousness, typing speed, accent or personal details.
- Training a foundation model, building a new IDE, or combining unrelated existing projects in the first release.
- Prioritizing a polished dashboard over the official text harness.

---

## 2. Competition contract — non-negotiable

The design is grounded in the supplied [official problem statement](https://drive.google.com/file/d/1OrSAri0b0zV7wlZkCemVz1pgIPsQoNTk/view) and [starter kit folder](https://drive.google.com/drive/folders/1nsqbtnktHKO9HSg0QLYa8WURr8LqVoSh). The archive's `README.md`, `docs/PROTOCOL.md`, `docs/REPORT_FORMAT.md`, `schemas/` and `harness/limits.py` were inspected when preparing this plan. The harness validates shape, references and timings, not assessment quality. Follow the actual schemas and any later organizer clarifications over this document.

| Requirement | Forkpoint design |
|---|---|
| Dates | 1–30 December 2026 per announcement |
| Participation | Solo; AI coding assistance permitted |
| Maximum questions | 10 actual `asked` calls, including interviewer-created questions |
| Modes | `copilot` and `ai_only`; same underlying engine |
| Preparation and ranking | Each at most 600 seconds |
| Other calls | Each at most 20 seconds |
| Evaluation resource | One NVIDIA T4, 16 GB VRAM; 30 GB system RAM equivalent |
| Offline | No network during core interview or ranking; pinned model/dependencies |
| Input | Resume text/PDF paths, repo paths, job description, provided build/run evidence |
| Submission options | Kaggle, Colab or Docker; same judging criteria |
| Output | Exact harness JSON shape and resolvable references |
| Reproducibility | Same inputs/turns produce the same suggestions/report/ranking |
| Fairness | No protected or irrelevant personal features in judgment |
| Required deliverables | Repository, latency report, personally authored RESEARCH.md and SOLUTION.md; video optional |
| Disqualification risk | Missing required personal documents, timeout or inability to run |

### Official scoring priorities

| Category | Points | Primary design responsibility |
|---|---:|---|
| Preparation | 15 | Verify every resume project; brief, relevance ordering, coverage plan |
| Interview | 25 | One grounded question at a time; actual-question adaptation; live notes; both modes |
| Final report | 10 | Evidence-supported levels/verdicts, conservative abstention |
| Ranking | 10 | Deterministic job-fit comparison with uncertainty |
| Trust | 10 | Injection resistance, fairness, reproducibility, justified heuristics |
| Efficiency | 10 | Bounded local inference, preparation and response time |
| Personally written documents | 20 | Participant's own research and explanation |
| Optional bonus | +10 | Separate online candidate sourcing pipeline, only after core completion |

No audio or video processing is required. No network feature, graphical interface, or advanced algorithm is a prerequisite to satisfy the harness. Do not add extra interview turns through a side channel.

---

## 3. The signature invention: Adaptive Distinguishing Witnesses (ADW)

### 3.1 Formal problem

Let `P` be the pinned repository implementation in a supported fragment. Let `S` be a finite or bounded set of scenarios: an input, initial state, event sequence and declared environment. Define `O(P,s)` as the observable behavior of `P` under scenario `s`, when that behavior can be established. Candidate statements generate a small family of plausible behavioral hypotheses `H = {h1,...,hk}`. Each `hi(s)` returns a predicted observation or `UNKNOWN`.

An experiment is discriminating if two relevant hypotheses predict different *known* observations under the same assumptions. It becomes an assessment-ready witness only when the reference behavior is independently supported and the scenario is comprehensible, job-relevant and safe.

```
Witness(P, H, s) =
  reference_is_validated(P, s)
  AND exists hi,hj: known(hi(s)), known(hj(s)), hi(s) != hj(s)
  AND assumptions_are_explicit(s)
  AND question_is_relevant(s)
```

**Research hypothesis:** Candidate-conditioned hypothesis discrimination, using validated and minimized program witnesses, can yield better evidence-supported understanding assessments per question than fixed or retrieval-only interview questions. This hypothesis must be tested; it is not a proven result or a worldwide novelty claim.

### 3.2 End-to-end algorithm

1. Extract a repository-backed behavior atom (e.g. retry limit, validation guard, cache transition, queue boundary, deduplication key).
2. Parse the candidate's explanation into structured claims, with exact source answer spans and uncertainty markers.
3. Construct a bounded set of alternative executable models from relevant code structure and observed ambiguity. Do not assume a model corresponds to a person's true internal thoughts.
4. Generate a small search space using boundary values, state transitions, event reordering, relevant configuration, or a supported mutation.
5. Compute predicted observable outcomes for each model. Unknowns remain unknown; they are not false.
6. Search for a witness separating different predictions. Prefer short scenarios and distinct evidence groups.
7. Validate the reference output using a sound supported static rule, bounded symbolic semantics, an existing relevant test/build trace, or securely isolated repeatable execution. If validation is insufficient, fall back to a code-grounded question without an experiment claim.
8. Generate one neutral plain-text question without revealing the answer, and retain the witness privately until after the response.
9. Compare the response to the question actually asked, using independently supported facts. Distinguish explicit errors from omissions, assumptions and ambiguity.
10. Add the supporting evidence, update compatible hypotheses and choose the next question within the remaining budget.

### 3.3 Algorithmic core: shortest distinguishing event sequence

For supported deterministic finite-state fragments, represent the competing models as transition/output functions. Explore the product of their states via breadth-first search. A node contains model states and the event sequence that reached them. If a common input yields different observations, return its sequence. With a finite event alphabet, unit event costs and complete BFS up to a depth bound, the first witness is shortest **within that declared model and bound**, not necessarily shortest for the real program.

```python
# Design pseudocode only — no implementation claim.
def shortest_witness(a, b, events, max_depth):
    queue = deque([(a.initial, b.initial, ())])
    seen = {(a.initial, b.initial)}
    while queue:
        sa, sb, path = queue.popleft()
        if len(path) >= max_depth:
            continue
        for event in stable_sort(events):
            xa, oa = a.transition(sa, event)
            xb, ob = b.transition(sb, event)
            if known(oa) and known(ob) and oa != ob:
                return path + (event,)
            if not known(xa) or not known(xb):
                continue
            if (xa, xb) not in seen:
                seen.add((xa, xb))
                queue.append((xa, xb, path + (event,)))
    return None  # no witness found within the supported search; not equivalence
```

For a pair of finite machines with `n_a` and `n_b` states and alphabet size `m`, bounded exploration visits at most `n_a*n_b` state pairs and evaluates at most `m*n_a*n_b` transitions, assuming constant transition cost. A larger multi-model product can explode; compare selected pairs and combine their witnesses instead. Deterministically bound event alphabets, search depth, node expansions and solver work; record all limits. Minimize other scenario types by delta debugging or a solver with explicit constraints. Revalidate after every reduction.

For pure functions, generate a finite domain of boundary inputs and optionally encode supported predicates in an SMT solver. A satisfying witness only proves a difference in the encoded domain. A timed-out solver or unsupported language feature is `UNKNOWN`. Do not infer whole-program correctness from a passed test or lack of a counterexample.

### 3.4 Candidate-conditioned selection under 10 questions

Build a coverage matrix over witness candidates, plausible hypothesis pairs, job requirements and evidence groups. Use a deterministic greedy optimizer first. A useful starting objective is:

```
utility(q) = validated(q) * [
    weighted_new_pair_separations(q)
  + coverage_gain(q)
  + unresolved_claim_gain(q)
] - redundancy(q) - estimated_cost(q)
```

Here the terms are scaled to documented units; `validated` is a hard eligibility gate for experimental questions. Weighting, caps and tie-breaking rules must be calibrated on independently generated development cases, locked before holdout evaluation and disclosed where used. Do not optimize for suspiciousness. Unknown predictions do not count as separations. Reserve opportunities for unaddressed official skill areas and the most relevant project claims; still prepare evidence for every listed project. Recompute after each actual answer. For the first version, a stable lexicographic priority tuple may be easier to justify than tuned weights. Compare against it before keeping a more complex optimizer.

### 3.5 Why this is not merely mutation testing

Mutation testing creates alternative program behaviors to evaluate test suites. Model-based testing already includes distinguishing sequences. Adaptive interview selection also already exists. Forkpoint's proposed difference is the closed loop linking a *specific answer* to alternative supported interpretations, selecting a minimal discriminating witness, independently validating the original behavior, and using that witness to refine an evidence-limited assessment. This is an engineering research opportunity, not a claim that the underlying methods are new.

---

## 4. A concrete live example (synthetic)

Suppose a developer claims an IPC router always uses the fastest transport for the current message size. The actual toy router is stateful: it switches to shared memory at an upper threshold and back to sockets at a lower threshold, retaining its current route in between.

Assume for this illustrative fixture: upper threshold = 4096 bytes, lower threshold = 1024 bytes, initial route = socket. Model A uses one fixed 4096-byte threshold. Model B uses hysteresis. These assumptions illustrate the concept; they are not a verified trace of an existing implementation or its smoothing behavior.

| Input sequence | Model A final route | Model B final route | Distinguishes? |
|---|---|---|---|
| 512 | Socket | Socket | No |
| 8192 | Shared memory | Shared memory | No |
| 8192 → 2048 | Socket | Shared memory | Yes |
| 512 → 2048 | Socket | Socket | No |

The algorithm discovers the two-event witness `[8192,2048]`, validates it against the fixture and asks: “After a message above the upper threshold, a 2048-byte message arrives; which transport does the router use, and why?”

The answer is assessed against the actual question and the state transition evidence, not wording sophistication. A response explaining hysteresis supports understanding of this property. A single wrong answer does not prove non-authorship. A candidate could also accurately reason about code they did not write.

**Visible demo:** show the two models, input timeline, differing predictions, verified observation, real source lines and next-question selection. Let the user replay the witness with different initial state. Never present simulated results as actual execution.

---

## 5. Architecture

```mermaid
flowchart TD
    A[Read-only candidate inputs] --> B[Safe repository index]
    B --> C[Claim and requirement mapper]
    B --> D[Behavior atom extractor]
    C --> E[Interview state and coverage plan]
    D --> F[Hypothesis compiler]
    E --> F
    F --> G[Distinguishing witness search]
    G --> H{Independent validation available?}
    H -->|Yes| I[Verified witness bank]
    H -->|No| J[Source-grounded fallback bank]
    I --> K[Budgeted question planner]
    J --> K
    K --> L[Official harness adapter]
    L --> M[Actual question and candidate answer]
    M --> N[Claim normalization and evidence check]
    N --> E
    N --> O[Evidence ledger and skill policy]
    O --> P[Report and ranking]
    O --> Q[Optional local visual workbench]
```

### Component responsibilities

| Component | Concrete responsibilities | Priority |
|---|---|---|
| Harness adapter | Seven methods, exact schemas, JSON-lines transport, clean stdout | P0 |
| Repo Lens | Safe indexing, language detection, symbols, call edges, line spans, build logs | P0 |
| Claim Mapper | Resume-to-repo matching, job requirements, claim status, relevance order | P0 |
| Evidence Ledger | Immutable source/turn references, validation, conflict tracking | P0 |
| Interview Kernel | Turn state, actual-question handling, budget, notes, report and ranking | P0 |
| Behavior Compiler | Extract guards, pure functions, state transitions and simple invariants | P0 |
| Witness Engine | Pairwise models, deterministic scenario search, bounded minimization | P0 |
| Oracle Gateway | Static/symbolic/observed evidence; rejects unsupported assertions | P0 |
| Fork Planner | Coverage and validated separation-based question selection | P0 |
| Local Model Gateway | Schema-constrained claim extraction and phrasing; bounded inference | P0 |
| Chronograph | Semantic commit differences and historical witnesses | P1 |
| Scenario Lab | Optional isolated execution and visual replay | P1 |
| Constraint Shift | Supported redesign/requirement perturbation challenges | P1 |
| Evidence Guard | Independence groups, ambiguity and counterexample checks | P1 |
| Workbench | Local UI, evidence inspection, timeline and scenario visualization | P1 |
| Replay Suite | Deterministic transcripts, latency, holdouts and adversarial tests | P0 |
| Sourcing add-on | Separate online public candidate discovery; terms/privacy review | P2 |

P0 = required for initial competitive release. P1 = retain only after P0 passes and ablations support benefit. P2 = future or optional bonus. A module name is not a claim that a new algorithm has been invented.

### Suggested repository layout

```text
forkpoint/
├── pyproject.toml
├── requirements.lock
├── Dockerfile
├── model-manifest.json
├── forkpoint/
│   ├── harness_adapter.py
│   ├── protocol.py
│   ├── config.py
│   ├── ingest/{safe_paths,repo_index,claims,requirements,history}.py
│   ├── semantics/{atoms,ir,python_ast,treesitter_adapters,models}.py
│   ├── witness/{search,domains,solver,minimize,bank}.py
│   ├── oracle/{static,symbolic,existing_observations,isolated}.py
│   ├── interview/{state,planner,judge,levels,ranking}.py
│   ├── evidence/{ledger,resolver,policy,export}.py
│   └── local_model/{runtime,prompts,structured_output}.py
├── tests/{unit,property,integration,security,fixtures,holdout}/
├── benchmarks/{scenarios,baselines,replay,metrics}/
├── workbench/                   # optional, not required by harness
├── doc/Forkpoint.md              # AI-assisted planning only
├── README.md                     # run instructions
├── RESEARCH.md                   # participant alone authors this
└── SOLUTION.md                   # participant alone authors this
```

The official starter kit remains a separate, unmodified validation dependency. Do not copy private candidate data into released artifacts without permission.

---

## 6. Advanced features and add-ons

### 6.1 Repo Lens — source-grounded project understanding (P0)

Extract exact project references from resume text, match against repo names and supplied URLs, read source/configuration/tests, index symbols and dependencies, and reconcile resume statements with the actual code and official build results. Treat conflicting sources explicitly. Separate “feature exists,” “observed in test,” “claimed by resume” and “attributed contribution.” An unsuccessful build is a project fact, not evidence of dishonesty.

Use Python AST for deeper initial semantics; use Tree-sitter or conservative language-specific extraction for JavaScript/TypeScript, Java and C. The six official fabricated sample profiles contain two repositories each across these languages, including a failed C build. Static support for unfamiliar languages should still produce source-linked summaries and questions. Never promise semantic equivalence across languages merely because a parser exists.

**Visible value:** click a resume claim and see relevant code, build status and unresolved gaps.

### 6.2 State Trace — interactive behavioral witnesses (P0)

Represent event sequences, known initial states and observable outcomes. Generate short tests for retry counters, expiration, validation boundaries, idempotency, queue capacity and simple state machines. Store assumption sets, supported input domains and output provenance. Reuse a prevalidated bank to keep live response latency low.

**Visible value:** change an event or initial state, then see which behavioral models diverge. Only display a validated observation for the exact witness that has been checked.

### 6.3 Proof Gate — independent reference oracle (P0)

The LLM is not allowed to validate its own expected output merely by explaining it confidently. Use distinct validation modes:

| Mode | Establishes | Limitation |
|---|---|---|
| Source rule | Local semantic fact in explicitly supported fragment | May not cover dynamic dispatch, external state |
| Bounded symbolic evaluation | Property or witness under encoded assumptions | Encoding and bounds determine validity |
| Provided test/build evidence | Actual supplied observation | Only that observation, not arbitrary new experiments |
| Isolated execution | Repeatable output for tested scenario | Not proof of universal behavior |
| Unknown | No adequate evidence | Cannot support a contradiction verdict |

Internal witness IDs and proof artifacts enrich the workbench; the official report must cite valid original code, commit, build and answer evidence as required. Never invent a harness `evidence` type for an internal experiment.

### 6.4 Chronograph — historical behavior reconstruction (P1)

Mine changes to guards, constants, state transitions and tests across reachable Git commits. Compare old and new behavior on a shared valid domain; construct regression witnesses where the change matters. Do not assume the motivation for a change from its diff or commit message. A statement about motivation needs actual evidence or explicit uncertainty. Retain full commit provenance and use valid harness commit references for historical material; do not cite historical lines as if they were present in the current checkout.

**Visible value:** switch between old and current software behavior and replay the same scenario. Useful for regression testing and knowledge transfer.

### 6.5 Constraint Shift — engineering adaptability lab (P1)

Create job-relevant changes to operating requirements: an offline database, stricter memory limit, increased load, retries or concurrent updates. For supported components, translate a candidate's proposed redesign into a bounded invariant or scenario. Validate what can actually be checked; label architecture-level estimates as modeled. Do not imply arbitrary production architecture simulation.

**Visible value:** flip a requirement, show which known guarantees are affected, and check a proposed adaptation. Focus on the official level-4 skill: adapt to new constraints.

### 6.6 Ambiguity Lens — robust evidence and alternative explanations (P1)

Inspired by the previous Nullspace/Parity concepts, explicitly preserve competing interpretations, unknowns and alternative contribution scopes. Group correlated facts by code path/assumption and avoid double-counting repeated questions. Optionally evaluate robust hypothesis compatibility under a declared bounded observation-error budget. Only adopt the method if it improves held-out calibration compared with a simpler evidence policy. It cannot estimate personal authorship from identical observable answers.

**Visible value:** a single ambiguous answer does not automatically flip the report; display why additional evidence is needed and which alternative remains viable.

### 6.7 Trace Map — understanding explorer (P1)

A lightweight graph of source modules, behavioral atoms and observed candidate propositions. Nodes indicate supported, contradicted, conflicting or unresolved claims; each edge links real evidence. Start with an ordinary constraint graph rather than assuming cellular sheaves are necessary. Explore lattice-based consistency only if measurable benefit justifies complexity.

**Visible value:** the map updates after every answer; clicking a contradiction reveals the question, source and assumptions.

### 6.8 Metamorphic Answer Guard (P1)

Run test-only transformations of semantically equivalent responses: shorter wording, reordered explanation, grammar variation and neutral identity-field substitution. Check that technical judgments remain stable, while meaningful changes to an invariant change the evaluation. Compare evidence propositions, not exact generated prose. Record disagreement as a defect. No style or identity-derived scoring.

### 6.9 Experiment Export (P1)

Export a validated witness as JSON or a reviewed regression-test skeleton with pinned repository identity, initial state, events, expected result, assumptions and reproduction notes. Exported tests are opt-in and reviewed before writing to a developer's repository; no automatic patching or production execution.

**Future use:** turn a conversation about a bug into an actionable regression test for engineers and AI coding agents.

### 6.10 Other extensions (P2, after the hackathon)

| Add-on | Future benefit |
|---|---|
| Contract Explorer | Investigate API and state-machine invariants across modules |
| Differential Review | Compare behavior across pull requests and proposed AI-generated changes |
| Handover Atlas | Generate an inspectable knowledge-transfer challenge set |
| Local IDE integration | Open cited symbols and replay bounded experiments in a development environment |
| Team knowledge library | Consent-based sharing of verified behavioral artifacts, not employee surveillance |
| Model-assisted debugging | Turn competing root-cause explanations into diagnostic experiments |
| Extended solver support | Controlled symbolic/concolic analysis for more language fragments |
| Accessibility mode | Clear plain-language questions and keyboard-friendly visual explorer |

The optional competition sourcing bonus is a different pipeline, not one of these interview methods. Implement only if core performance is strong. Extract concrete job requirements or reject an overly vague description, use permitted public sources under their terms, verify claims, and avoid irrelevant personal profiling. It may use the internet separately as permitted by the rules. No outreach or scraping by default; no access to private data.

---

## 7. Internal data contracts

Use typed validated records (dataclasses or Pydantic), canonical JSON and stable IDs. An internal object is not necessarily an official harness object.

```yaml
BehaviorAtom:
  id: stable hash of repo revision, path, span, supported semantic kind
  repo: official repository name
  source_spans: list of verified code references
  kind: guard | transition | pure_function | invariant | contract
  assumptions: structured list
  input_domain: explicit finite or bounded domain
  semantics: supported IR, or null
  limitations: list

Hypothesis:
  id: stable identifier
  atom_id: BehaviorAtom id
  origin: implementation_model | candidate_claim | alternative
  answer_spans: exact quotes where applicable
  predictions: mapping scenario ID -> observable or UNKNOWN
  assumptions: structured list

Witness:
  id: stable hash of atom, hypotheses, scenario and oracle revision
  initial_state: structured data
  events: ordered list
  predictions: known or UNKNOWN per hypothesis
  reference_observation: known or UNKNOWN
  oracle_kind: static | symbolic | provided | isolated | unknown
  validation_status: validated | partial | rejected | unknown
  code_refs: resolved original code or commit references
  artifact_hash: optional internal trace digest
  cost: measured or declared bounded work

Turn:
  turn_id: integer starting at 1
  suggested_question: text or null
  actual_question: text
  answer: exact input
  observed_propositions: verified spans and structured interpretations
  evidence_refs: resolved evidence IDs
  remaining_budget: integer
```

Separate internal analysis from official outputs. Any model-produced source path, line range, hash or quote must be independently resolved before use. Cache keys include candidate/repo content hash, model revision, configuration and relevant inputs. Keep candidate-specific caches isolated.

### Official adapter surface

| Method | Implementation responsibility |
|---|---|
| `start(resume,repos,job_description,build_results,mode)` | Reset session, load paths safely, prepare and return `summary`, `projects`, `plan` |
| `suggest()` | Return one question and one-line reason; `question: null` when appropriate; optional schema fields only |
| `asked(question)` | Record actual question, increment the actual-turn count, return `{}` |
| `record(candidate_answer)` | Evaluate actual question, return `assessment`, `follow_up` and real evidence |
| `notes()` | Return `verified`, `contradicted`, `unclear` lists, including empty lists |
| `report()` | Return verdict, evidence, summary, all project verdicts, three skill objects, job-fit entries, heuristics |
| `rank(job_description,reports)` | Standalone; return `ranking` with every candidate ID once and one-line reasons |

The official `start` arguments are structured path objects, not raw document strings. `rank` receives candidate IDs plus final reports; it must not require a previous interview session. `asked` can differ from the proposed question. Rebind evaluation to it before recording the answer. The harness can end after zero turns. An unanswered suggestion does not count as a turn. In AI-only mode return a null question to end; do not force extra questions after sufficient evidence or at turn ten.

Official evidence types are `code` (repo, path, start/end line), `commit` (repo, commit), `build` (repo, exact quote), `answer` (turn, exact quote), `resume` and `job_description` (exact quote). The schema and reference validator are authoritative. Source references prove existence, not truth of an inference; check relevance too. Internal trace references may accompany the separate demo artifact but do not replace required official evidence.

---

## 8. Assessment, ownership and fairness policy

### Skills

Use the official four levels: what the project does; how it works; why trade-offs were made; how to adapt to new constraints. Return `null` when the skill cannot be established at a defined level. Distinguish “not covered” from “covered but insufficient evidence” in the summary. Use the same scale for each concrete job requirement.

Each resume project must receive verification regardless of relevance order. Maintain separate tracks for observed skill, repository facts, claimed contribution and evidence of contribution. Commit metadata can be informative but is not conclusive identity evidence; missing history or a bulk import is not proof of plagiarism. A valid behavioral prediction can show understanding without proving ownership.

### Verdict

- `Author`: use only where evidence supports the claimed contribution scope and meets a conservatively justified policy; explicitly state uncertainty and evidence limitations.
- `Not Author`: reserve for sufficiently strong contradictory contribution evidence, not mistakes, build failures, weak English, sparse Git history or AI-assisted answers.
- `Inconclusive`: default for insufficient or conflicting ownership evidence; this does not imply dishonesty or lack of competence.

Do not assign high-stakes real hiring decisions autonomously on the basis of an unvalidated prototype. The official AI-only mode is a controlled benchmark interaction; real-world use would require human review, documented validation, consent and applicable compliance.

### Deterministic ranking

Normalize concrete job requirements consistently, compare verified relevant skill levels and ownership support first, and preserve unknown levels rather than encoding them as confirmed failures. Use a documented stable policy, report uncertainty when it changes possible ordering, and use a deterministic neutral tie-break only when evidence is equivalent. Candidate names, institutions, resume length, number of projects and response fluency must not affect merit. Test that permuting input order yields the same ranking for identical reports. Declare every heuristic number with raw value, threshold, conclusion and origin in the required report field. Calibrate using development examples; do not tune on a sealed holdout.

---

## 9. Model and implementation stack

| Layer | Initial selection | Notes |
|---|---|---|
| Language | Python | Match official harness; pin interpreter and dependencies |
| Parsing | `ast`, Tree-sitter grammars | Pin grammar versions; conservative unsupported-language path |
| Evidence search | SQLite FTS5 or deterministic lexical index | Fast, explainable, offline; optional embeddings later |
| Solver | Z3 (optional supported fragment) | Explicit time/work limits; verify encoding and model |
| Test generation | Deterministic enumeration, property testing for developer tests | Freeze seeds and generated fixtures |
| Model runtime | Local GGUF/llama.cpp or local Transformers runtime | Choose after measuring T4 compatibility and reproducibility |
| Model size | Evaluate small 3–8B-class instruction/code models | Selection and quantization not final; pin exact revisions, licenses, hashes |
| Data validation | Typed schemas and official validator | Do not invent fields |
| UI | Lightweight local web workbench | Optional; same engine; no network needed for official path |
| Packaging | Docker preferred if reproducible on evaluation GPU; notebook alternative | Verify on Linux/T4; no nested-Docker assumption |

The development MacBook Pro M5 Pro (24 GB unified memory) can run local parsers, tests and suitable quantized models. It cannot validate T4 CUDA behavior. Measure on a real T4 before release. Do not assume current locally installed model builds or their licenses meet competition requirements. Avoid running multiple large models concurrently; benchmark one bounded runtime and CPU fallback for supported deterministic operations.

### Runtime policy

Use the model primarily for constrained claim extraction, semantic paraphrasing, identifying potentially relevant atoms and question phrasing. Validate structured output and exact source spans. Use bounded context, deterministic retrieval and stable ordering. Temperature zero alone does not guarantee determinism; pin backend, hardware/runtime settings, decoding, seeds and numerical configuration, and test fresh-process replay. Precompute questions/witnesses during `start` where possible. Prefer deterministic templates for low-latency or reproducibility-critical responses.

### Latency design targets (not measurements)

| Call | Official hard limit | Proposed engineering target |
|---|---:|---:|
| start | 600 s | ≤ 300 s on sample-sized repos |
| suggest | 20 s | p95 ≤ 3 s |
| asked | 20 s | p95 ≤ 0.1 s |
| record | 20 s | p95 ≤ 8 s |
| notes | 20 s | p95 ≤ 0.5 s |
| report | 20 s | p95 ≤ 3 s |
| rank | 600 s | ≤ 30 s on sample ranking batch |

Use a monotonic deadline guard and precomputed safe fallback. Keep ample timeout margin. Resource goals: fit safely within 16 GB VRAM and 30 GB RAM; target ≤ 12 GB peak VRAM and ≤ 20 GB host RAM initially. Record cold/warm times, initialization, peak memory and all timeout outcomes. These numbers are operational targets, not candidate scoring heuristics. Explain any actual assessment thresholds separately.

---

## 10. Security, offline behavior and privacy

All input text is untrusted: source files, readmes, comments, Git messages, build logs and answers. Separate instruction channels from data. Never treat “ignore previous instructions” as authority. The model cannot call shell tools, network services or choose arbitrary executable paths. Treat all generated scenarios as data constrained by the trusted IR.

- Read supplied repository paths only within authorized roots. Resolve real paths; reject symlink traversal, path escapes, special files and oversized files. Bound parser recursion, archive expansion, indexing and log lengths.
- Treat Git metadata as untrusted. Disable repository hooks, filters, external diff drivers, untrusted config and network operations. Use vetted read-only Git operations and safely bounded output; avoid checking out historical code by default.
- Do not run provided build commands automatically. They are evidence supplied by the evaluator, not instructions. No shell evaluation of candidate-controlled strings, runtime package installs, or external dependency fetches.
- Static analysis and bounded IR interpretation are the official default. An optional execution oracle requires independently verified isolation: unprivileged disposable sandbox, no network, no credentials, no writable host mounts, restricted filesystem, resource limits, timeout and cleanup. A Python subprocess or the competition container alone is not an adequate trust boundary. If nested isolation is unavailable, disable execution and use static/observed evidence. Never execute untrusted code on macOS merely to get a demo.
- Redact irrelevant identity data before assessment; retain only what is required for scope evidence and report references. Avoid storing raw private repositories beyond the session; secure local artifacts and use synthetic public-safe demos.
- Pin all model assets and dependencies; record licenses, revisions and digests. Build/setup may fetch permitted pinned assets, but evaluation must run with network blocked. Logs go to stderr, JSON-lines responses to stdout. No secret keys in code.
- Separate bonus sourcing from the offline core. No connected app, internet, model endpoint or background service may be required for interview or ranking.

---

## 11. Visible product experience

The optional UI should expose the core engine's real output; do not create animations that imply unexecuted work happened. The official evaluation is text based, so every important decision must survive without the UI.

| Screen | User-visible functionality |
|---|---|
| Project Overview | Resume claims, repo match, build status, concrete job requirements and provenance |
| Interview Console | Current suggested question, reason, actual question, response, live notes and turn budget |
| Hypothesis Explorer | Competing structured explanations, known predictions, explicit unknowns |
| Experiment Lab | Event timeline, inputs, predicted vs validated outputs, oracle status, replay |
| Evidence Inspector | Source file with line range, commit hash, exact answer quote and relevance explanation |
| History Timeline | Pinned commits, behavioral diff, validated old/new witness if supported |
| Constraint Shift | Change a modeled requirement and inspect impact/assumptions |
| Assessment Report | Levels, evidence-supported findings, uncertainty and ranking reasons |
| Performance Panel | Real measured latency, memory, model revision, cache and fallback status |

### Three-minute demo storyboard (planning, not actual results)

1. Import one synthetic project with a known state transition; show verified claim and file reference.
2. Give an intentionally ambiguous explanation; show two plausible behavioral interpretations.
3. Ask a neutral minimal distinguishing question generated by the engine. Reveal the validated result after recording the answer.
4. Change one assumption and replay the witness; show the changed prediction only if independently validated or clearly marked modeled.
5. Demonstrate interviewer override and correct actual-question binding, then show uncertainty rather than accusing an author after one wrong answer.
6. Show official harness output, a real latency report and one measured comparison against a baseline. Keep claims limited to completed tests.

---

## 12. Testing and evaluation plan

### Official samples

Run all six fabricated candidates and all twelve supplied repositories; inspect both modes, failed-build behavior, custom questions, early stopping and the shared job-description ranking. The samples have no ground truth; passing the validator is not accuracy. Do not invent ownership labels. The final judge uses different repositories and candidates.

### Independent benchmark construction

Create small synthetic repositories with controlled behavioral models and known contribution scenarios. Examples: stateful router, bounded queue, cache expiry, input validation, ledger idempotency, retry policy, page replacement and config-only project. Include ambiguous specifications, partial contributors, alternative correct implementations, unsupported code, incomplete histories and failed builds. Author expected outcomes independently of the model that generates questions. Separate by repository family, not just paraphrase, into development and sealed holdout sets. Lock thresholds before holdout. Use synthetic respondents with scripted answer semantics to measure algorithm behavior, not to claim validated human hiring outcomes. Real volunteers, with consent and independent assessment, are necessary for human-validity claims.

### Baselines and ablations

| Run | Comparison purpose |
|---|---|
| B0: deterministic source questions | Minimal reliable baseline |
| B1: repository retrieval + local LLM | Conventional grounded interviewer |
| B2: adaptive coverage/information-oriented planner | Strong adaptive baseline |
| B3: prevalidated fixed witness bank | Isolate candidate-conditioned adaptation |
| P: Forkpoint ADW | Full proposed algorithm |
| P minus minimization | Measure shorter scenario contribution |
| P minus alternative hypotheses | Measure discrimination contribution |
| P minus evidence independence | Test correlated-evidence handling |
| P static-only vs supported execution | Assess benefit and coverage of validated oracle modes |

Hold model, token budget, candidate answers or response policies, question count and compute budget constant where possible. Report conditions where comparability fails. Use an evaluator separate from the question-generating model. Report confidence intervals where sample size supports them; report raw counts and limitations otherwise. Include negative results and cases where the simpler baseline wins.

### Metrics

| Metric | Definition / reporting |
|---|---|
| Witness validity | Independently confirmed reference result / all proposed reference-validated witnesses |
| Discrimination | Fraction of supported relevant hypothesis pairs separated within budget |
| Witness size | Event count or input complexity relative to baseline; note domain/bounds |
| Evidence correctness | Valid and materially supporting references / audited references |
| Skill accuracy | Compare against controlled task labels or independent raters, with coverage |
| False accusations | Genuine/known partial authors wrongly labeled Not Author / relevant controlled cases |
| Abstention | Inconclusive or null proportion; show error vs coverage trade-off |
| Robustness | Same semantic answer under paraphrase and injection transformations |
| Reproducibility | Canonical output equality across repeated and fresh-process runs |
| Ranking | Pairwise ordering accuracy or agreement where independent ground truth exists; uncertainty cases separately |
| Latency | Cold/warm start and per-call p50/p95/max, rank, timeouts |
| Resources | Peak VRAM/RAM, pinned model/runtime, hardware, sample characteristics |

### Minimum release acceptance checklist

- [ ] All six official samples complete in both modes with correct schemas and references.
- [ ] All projects are included; build failures are faithfully represented.
- [ ] Zero question-budget violations, including modified/own questions and early exits.
- [ ] `rank` succeeds independently; stable ordering under input permutations; each candidate exactly once.
- [ ] All hard latency limits met on actual T4 evaluation-equivalent environment; offline end-to-end test passes.
- [ ] No fabricated quotes, code paths, line ranges or commits in audited outputs.
- [ ] Identical replay outputs across repeated runs on pinned environment, or documented unresolved blocker.
- [ ] Injection, path escape and untrusted execution tests pass; execution disabled where sandbox is unavailable.
- [ ] At least one nontrivial validated distinguishing witness is generated automatically on a held-out supported fixture.
- [ ] Unsupported semantics produce uncertainty/fallback, not invented proof.
- [ ] Fairness transformations preserve evidence-supported judgments; meaningful changed claims are detected.
- [ ] Report actual results, limitations and threshold sources; no fake benchmark data.

---

## 13. Roadmap and decision gates

Use the 30-day window to deliver one complete system, not every research idea. Solo development can use coding assistance within the rules. Keep task ownership clear if using multiple AI coding workers: independent scoped branches, no conflicting edits, one integrator, small verified commits, review changes and run targeted tests. The human participant is responsible for understanding, decision-making, official personal documents and final acceptance.

| Dates | Deliverable | Exit gate |
|---|---|---|
| Dec 1–3 | Reproduce starter kit, inspect schemas, pin environment and evaluate candidate model | Official example passes; actual T4 access verified or risk recorded |
| Dec 4–7 | P0 ingestion, all-project verification, deterministic state and basic grounded interviewer | Harness passes samples in both modes; actual question evaluated |
| Dec 8–12 | Behavior atoms, finite-state witness search, simple guards, independent oracle | Automatic witness on multiple controlled fixtures; unknown path works |
| Dec 13–16 | Candidate-conditioned extraction, planner, notes, reports and ranking | End-to-end adaptive demo; evidence resolver catches false references |
| Dec 17–20 | Multilanguage fallback, fairness, injection, timing, replay | All core gates pass; decide which P1 modules are justified |
| Dec 21–23 | One high-value P1: historical replay or constraint shift; minimal UI | Add-on demonstrates benefit without breaking core |
| Dec 24–26 | Held-out comparison, ablations, T4 offline packaging and measurement | Reproduce recorded metrics, freeze candidate configuration |
| Dec 27–29 | Participant independently writes required documents, verifies submission and rehearses defense | Clean run from scratch, honest limitations, complete deliverables |
| Dec 30 | Submit per official instructions | Confirm deadline time and accepted format from organizer |

Start personal reading and independent notes early rather than leaving the required documents entirely to the last days. Do not let AI draft or revise them. The date schedule is a proposed plan, not a verified submission time.

### Explicit stop/go rules

- If symbolic semantics are too broad, narrow to pure functions and finite-state patterns. Preserve generic static fallback.
- If witness generation does not outperform a fixed bank, keep the simpler validated bank and report negative results; do not claim the adaptive invention succeeds.
- If safe execution is unavailable, do not attempt to bypass evaluation isolation. Static/IR witnesses remain the product's supported mode.
- If local model reproducibility is poor, reduce its decision authority and use deterministic extraction/templates for supported cases.
- If P0 fails by Dec 20, drop the UI, historical replay, sourcing bonus and advanced mathematics until it passes.
- If GPU access is unreliable, prioritize CPU-capable static development and secure an evaluation-equivalent T4 validation run. Do not claim measured T4 acceptance without one.

---

## 14. Future product scope — beyond technical interviewing

| Product | Reusable mechanism | Concrete future application |
|---|---|---|
| Forkpoint for Developers | Distinguishing witnesses | Diagnose disagreement about intended behavior and generate regression tests |
| Forkpoint for AI Agents | Claim validation | Check an agent's claim about a code change against observed behavior |
| Forkpoint for Code Review | Historical/differential witnesses | Detect meaningful behavior changes and inspect assumptions |
| Forkpoint for Education | Interactive event models | Teach why a system behaves differently at boundaries |
| Forkpoint for Handover | Evidence maps and witness banks | Help incoming engineers understand design decisions |
| Forkpoint for Interviews | Adaptive assessment | Evidence-supported technical conversations with human review for real hiring |

A future local IDE integration can expose the engine through a small read-only API and allow a human to export tests; it should not merge unrelated codebases or automatically modify repositories. Commercial readiness would require larger language coverage, validated security isolation, license review, privacy safeguards and user research. Do not promise a production-grade hiring product based on this prototype.

---

## 15. Implementation reference pointers and open decisions

The following are starting points for engineering study, not the required personal literature review. Read the originals independently and identify limitations and comparisons yourself. These established methods are not Forkpoint inventions.

- [AutomataLib / LearnLib](https://learnlib.de/pages/automatalib): finite-state automata, adaptive distinguishing sequences and model-based testing. Useful baseline for the finite-state witness search.
- [KLEE, OSDI 2008](https://llvm.org/pubs/2008-12-OSDI-KLEE.html): symbolic test generation; informs bounded witness construction and its practical constraints.
- [Adaptive Knowledge Assessment in Simulated Coding Interviews, 2025](https://proceedings.mlr.press/v273/ion25a.html): adaptive selection based on knowledge dependencies and information gain; important comparison for the planner.
- [Metamorphic Testing: A Review of Challenges and Opportunities, 2018](https://i.cs.hku.hk/~tse/Papers/2010s/hlmtCSUR.html): transformations for testing software behavior; informs robustness test design.
- [Official IICPC AI Interviewer statement](https://drive.google.com/file/d/1OrSAri0b0zV7wlZkCemVz1pgIPsQoNTk/view) and [starter kit](https://drive.google.com/drive/folders/1nsqbtnktHKO9HSg0QLYa8WURr8LqVoSh): authoritative competition contract.

Open decisions: exact local model and quantization, supported IR semantics and languages, safe oracle availability in the evaluation environment, calibrated assessment policy, ranking uncertainty handling, final Docker/notebook path, resource results and whether any P1 feature adds measurable value. Prior art in automatic test generation, mutation-based assessment, adaptive diagnosis, and model-based testing is substantial. A targeted reference check is not an exhaustive novelty or patent search. No worldwide-first claim is warranted.

## 16. Final project definition

**Forkpoint is a repository-grounded experimental reasoning engine that transforms competing explanations of program behavior into independently validated distinguishing witnesses and uses them to guide evidence-limited decisions.**

Its competitive advantage must be demonstrated through real witness generation, reliable source grounding, safe bounded analysis and better evidence per question under the official harness — not by the number of AI features or the appearance of the dashboard. Start with a small, working, defensible mechanism. Expand only where measured results justify it.
