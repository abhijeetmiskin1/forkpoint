"""Separate optional online candidate sourcing pipeline (IICPC +10 bonus track).

Strictly isolated from the offline `forkpoint` core engine:
- Uses only the Python 3.11 standard library.
- Rejects overly vague job descriptions instead of guessing.
- Queries only permitted public APIs (GitHub REST API v3) and only when `--online` is explicitly enabled.
- Strips personal/demographic fields before ranking and preserves deterministic, permutation-invariant ordering.
"""

from .sourcing import (
    evaluate_candidates,
    extract_requirements,
    run_sourcing_pipeline,
)

__all__ = [
    "evaluate_candidates",
    "extract_requirements",
    "run_sourcing_pipeline",
]
