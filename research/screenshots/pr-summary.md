## Forkpoint Behavioral Audit — `IICPC`

**Status:** PASS (0 blocking findings) · **Health:** `100/100 (A)` · **Commit:** `4c390438d29e` · **Languages:** Python · **Elapsed:** `196.93 ms`

| Metric | Count |
| :--- | ---: |
| Boundary Witnesses | 2 |
| Stateful Witnesses | 0 |
| Cross-Function Composed Witnesses | 0 |
| Invariant Violations (Idempotence / Commutativity / Dead States) | 0 |
| Commit Regressions | 0 |
| Contract Violations | 0 |
| Files Indexed | 48 |

<details><summary><strong>Boundary Witnesses (2)</strong></summary>

| Language | File:Line | Function | Guard | Expected | Rival |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Python | `forkpoint/language_semantics.py:415` | `_go_rust_header` | `ret_idx < 0` | `False` | `True` |
| Python | `forkpoint/language_semantics.py:431` | `_go_rust_header` | `open_p < 2` | `False` | `True` |

</details>

_Assurance Boundary: Verified statically on committed Git HEAD with zero candidate code execution. Audit SHA-256: `df8a08420867838d...`_
