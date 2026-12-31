## Forkpoint Behavioral Audit — `forkpoint-polyglot-showcase`

**Status:** REVIEW (4 finding(s) flagged) · **Commit:** `5aac341a67ff` · **Languages:** Python, C, Go, TypeScript, Rust · **Elapsed:** `96.55 ms`

| Metric | Count |
| :--- | ---: |
| Boundary Witnesses | 5 |
| Stateful Witnesses | 1 |
| Cross-Function Composed Witnesses | 1 |
| Invariant Violations (Idempotence / Commutativity / Dead States) | 3 |
| Commit Regressions | 1 |
| Contract Violations | 0 |
| Files Indexed | 6 |

<details open><summary><strong>Commit Regressions (1)</strong></summary>

| File | Function | Events | Previous Trace | Current Trace |
| :--- | :--- | :--- | :--- | :--- |
| `router.py` | `transition` | `['close', 'tick']` | `['closed', 'processing']` | `['closed', 'active']` |

</details>

<details><summary><strong>Stateful Witnesses (1)</strong></summary>

| File | Function | Hypothesis | Events | Reference | Rival |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `router.py` | `transition` | `INITIAL_STATE_GUARDS` | `['close', 'tick']` | `['closed', 'active']` | `['closed', 'closed']` |

</details>

<details><summary><strong>Boundary Witnesses (5)</strong></summary>

| Language | File:Line | Function | Guard | Expected | Rival |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Python | `admit.py:2` | `limit_ok` | `n <= 5` | `True` | `False` |
| C | `clamp.c:2` | `is_valid` | `n >= 0` | `1` | `0` |
| Go | `limits.go:3` | `Allow` | `count <= 25` | `True` | `False` |
| TypeScript | `quota.ts:2` | `checkQuota` | `count <= 10` | `True` | `False` |
| Rust | `tier.rs:2` | `tier` | `score >= 90` | `2` | `1` |

</details>

_Assurance Boundary: Verified statically on committed Git HEAD with zero candidate code execution. Audit SHA-256: `ae2ecdac368d3147...`_
