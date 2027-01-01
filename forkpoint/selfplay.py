"""Synthesize machine-verified SEQ/SINQ DPO/GRPO preference pairs from committed code."""

import argparse
import hashlib
import json
from pathlib import Path

from .counterfactual import counterfactual_scenarios, verify_threshold_proposal
from .invariants import transition_commutativity, transition_idempotence, transition_reachability
from .language_semantics import language_witnesses
from .repository import Source, snapshot
from .stateful import stateful_witnesses
from .witness import witnesses


_EQUIVALENT_INTEGER_REWRITE = {
    "<=": ("<", 1),
    "<": ("<=", -1),
    ">=": (">", -1),
    ">": (">=", 1),
}


def _seal_pair(record: dict) -> dict:
    canonical = json.dumps(record, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return {**record, "pair_sha256": hashlib.sha256(canonical.encode("ascii")).hexdigest()}


def synthesize_selfplay_pairs(source: Source, revision: str) -> list[dict]:
    """Generate formally verified SEQ (equivalence) and SINQ (inequivalence) RLVR/DPO pairs.

    Each record contains:
      - task_type: "sinq_boundary" | "sinq_stateful" | "seq_threshold_equivalence" | "sinq_idempotence" | "sinq_commutativity"
      - prompt: grounded technical question citing the exact committed file and function
      - chosen: oracle-verified behavior or equivalent rewrite
      - rejected: formally refuted rival interpretation or counterexample-violating claim
      - witness: minimal distinguishing input or event sequence
      - evidence: exact committed source spans
      - pair_sha256: deterministic SHA-256 integrity seal
    """
    pairs: list[dict] = []

    # 1. SINQ Boundary pairs across all 7 supported languages
    boundary_items = witnesses(source) if source.path.endswith(".py") else language_witnesses(source)
    for w in boundary_items:
        if w.branch_only:
            continue
        lang = getattr(w, "language", "Python")
        pairs.append(_seal_pair({
            "task_type": "sinq_boundary",
            "repo": source.repo, "path": source.path, "revision": revision,
            "language": lang, "function": w.function,
            "prompt": w.question(source.repo),
            "chosen": f"Returns {w.expected!r} because guard `{w.parameter} {w.comparison} {w.argument}` holds={w.comparison in {'<=', '>='}} at {w.argument}.",
            "rejected": f"Returns {w.alternative!r} (confuses strict vs. inclusive boundary at {w.argument}).",
            "witness": {"argument": w.argument, "expected": w.expected, "rival": w.alternative},
            "evidence": [w.evidence],
        }))

    if not source.path.endswith(".py"):
        return pairs

    # 2. SINQ Stateful distinguishing-sequence pairs
    for sw in stateful_witnesses(source, revision):
        pairs.append(_seal_pair({
            "task_type": "sinq_stateful",
            "repo": source.repo, "path": source.path, "revision": revision,
            "language": "Python", "function": sw.function,
            "prompt": sw.question(source.repo),
            "chosen": f"Final state is {sw.expected!r} (trace: {list(sw.reference_trace)!r}).",
            "rejected": f"Final state is {sw.alternative!r} (matches rival hypothesis {sw.hypothesis.name}, trace: {list(sw.alternative_trace)!r}).",
            "witness": {
                "initial": sw.initial, "events": list(sw.events),
                "reference_trace": list(sw.reference_trace),
                "alternative_trace": list(sw.alternative_trace),
                "rival_hypothesis": sw.hypothesis.name,
            },
            "evidence": list(sw.evidence_refs),
        }))

    # 3. SEQ Formally Verified Integer Threshold Equivalence pairs
    for case in counterfactual_scenarios(source, revision, max_cases=4):
        if case.family != "threshold" or not case.threshold:
            continue
        th = case.threshold
        alt_op, delta = _EQUIVALENT_INTEGER_REWRITE.get(th.new_operator, (None, 0))
        if not alt_op:
            continue
        alt_val = th.new_value + delta
        check = verify_threshold_proposal(case, alt_op, alt_val)
        if check.status == "agrees_in_bounds":
            pairs.append(_seal_pair({
                "task_type": "seq_threshold_equivalence",
                "repo": source.repo, "path": source.path, "revision": revision,
                "language": "Python", "function": case.atom.function,
                "prompt": (
                    f"In {source.repo}:{source.path} line {th.line}, give an integer comparison "
                    f"semantically equivalent to `{th.variable} {th.new_operator} {th.new_value}` "
                    f"over the declared finite alphabet."
                ),
                "chosen": f"`{th.variable} {alt_op} {alt_val}` (verified equivalent over all bounded traces; 0 counterexamples).",
                "rejected": f"`{th.variable} {th.old_operator} {th.old_value}` (diverges on {list(case.changed.events)!r}).",
                "witness": {
                    "target_guard": f"{th.variable} {th.new_operator} {th.new_value}",
                    "equivalent_guard": f"{th.variable} {alt_op} {alt_val}",
                    "checked_work": check.work,
                },
                "evidence": list(case.evidence_refs),
            }))

    # 4. SINQ Metamorphic Invariant pairs (Idempotence + Commutativity)
    for finding in transition_idempotence(source, revision):
        if finding.status == "counterexample":
            pairs.append(_seal_pair({
                "task_type": "sinq_idempotence",
                "repo": source.repo, "path": source.path, "revision": revision,
                "language": "Python", "function": finding.function,
                "prompt": f"Is `{finding.function}` in `{source.path}` idempotent across repeated events?",
                "chosen": f"No — repeating the final event in {list(finding.events)!r} changes state from {finding.trace[-2]!r} to {finding.trace[-1]!r}.",
                "rejected": "Yes — repeating any event always leaves the state unchanged.",
                "witness": {"events": list(finding.events), "trace": list(finding.trace)},
                "evidence": list(finding.evidence),
            }))

    for finding in transition_commutativity(source, revision):
        if finding.status == "counterexample":
            pairs.append(_seal_pair({
                "task_type": "sinq_commutativity",
                "repo": source.repo, "path": source.path, "revision": revision,
                "language": "Python", "function": finding.function,
                "prompt": f"Is `{finding.function}` in `{source.path}` order-independent (commutative) on event pairs?",
                "chosen": f"No — {list(finding.order_ab)!r} yields {finding.trace_ab[-1]!r}, whereas {list(finding.order_ba)!r} yields {finding.trace_ba[-1]!r}.",
                "rejected": "Yes — swapping any two events produces the same final state.",
                "witness": {
                    "order_ab": list(finding.order_ab), "trace_ab": list(finding.trace_ab),
                    "order_ba": list(finding.order_ba), "trace_ba": list(finding.trace_ba),
                },
                "evidence": list(finding.evidence),
            }))

    for finding in transition_reachability(source, revision):
        if finding.status == "dead_states_detected":
            pairs.append(_seal_pair({
                "task_type": "sinq_reachability",
                "repo": source.repo, "path": source.path, "revision": revision,
                "language": "Python", "function": finding.function,
                "prompt": f"Are all declared literal return states in `{finding.function}` ({source.path}) reachable from {finding.initial!r}?",
                "chosen": f"No — unreachable declared states within bounded BFS: {list(finding.unreachable_declared_states)!r}.",
                "rejected": "Yes — every literal return state is reachable.",
                "witness": {
                    "reachable": list(finding.reachable_states),
                    "unreachable": list(finding.unreachable_declared_states),
                },
                "evidence": list(finding.evidence),
            }))

    return pairs


def export_repo_selfplay_jsonl(repo_path: str | Path, *, authorized_root: str | Path) -> list[dict]:
    """Synthesize all verified SEQ/SINQ pairs across every committed file in a Git repo."""
    repo_dir = Path(repo_path).absolute()
    committed = snapshot({"name": repo_dir.name, "path": str(repo_dir)},
                         authorized_root=Path(authorized_root).absolute())
    if committed.head is None:
        return []
    revision = committed.head["commit"]
    all_pairs: list[dict] = []
    for src in committed.sources:
        all_pairs.extend(synthesize_selfplay_pairs(src, revision))
    return all_pairs


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("repository", type=Path)
    parser.add_argument("--authorized-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, help="optional JSONL output path")
    args = parser.parse_args()
    pairs = export_repo_selfplay_jsonl(args.repository, authorized_root=args.authorized_root)
    lines = "\n".join(json.dumps(item, ensure_ascii=True, allow_nan=False) for item in pairs)
    if args.out:
        args.out.write_text(lines + ("\n" if lines else ""), encoding="utf-8")
        print(json.dumps({"status": "exported", "pairs": len(pairs), "out": str(args.out)}))
    else:
        if lines:
            print(lines)


if __name__ == "__main__":
    main()
