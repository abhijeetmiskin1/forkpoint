"""Zero-execution pre-commit patch equivalence and behavioral regression firewall."""

import argparse
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import sys
import time

from .chronograph import HISTORY_LIMITS, HISTORY_SECONDS, compare_transitions
from .invariants import transition_commutativity, transition_idempotence, transition_reachability
from .language_semantics import language_witnesses
from .repository import Source, snapshot
from .semantics import compile_transitions
from .witness import witnesses


@dataclass(frozen=True)
class PatchCertificate:
    status: str  # "equivalent" | "divergent" | "verification_evasion" | "abstained"
    repo: str
    path: str
    baseline_revision: str
    candidate_sha256: str
    equivalent_functions: tuple[str, ...]
    boundary_divergences: tuple[dict, ...]
    stateful_divergences: tuple[dict, ...]
    invariant_regressions: tuple[dict, ...]
    faithfulness_warnings: tuple[dict, ...]
    assumptions: tuple[str, ...]
    patch_certificate_sha256: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        for key in (
            "equivalent_functions", "boundary_divergences", "stateful_divergences",
            "invariant_regressions", "faithfulness_warnings", "assumptions",
        ):
            data[key] = list(data[key])
        return data


def _seal(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _eval_boundary_witness(w, value: int):
    """Evaluate a boundary witness deterministically at an exact integer input."""
    if value == w.argument:
        return w.expected
    on_true = w.expected if w.comparison in {"<=", ">="} else w.alternative
    on_false = w.alternative if w.comparison in {"<=", ">="} else w.expected
    if w.comparison == "<":
        cond = value < w.argument
    elif w.comparison == "<=":
        cond = value <= w.argument
    elif w.comparison == ">":
        cond = value > w.argument
    else:
        cond = value >= w.argument
    return on_true if cond else on_false


def _diverging_boundary_input(bw, cw) -> tuple[int, object, object]:
    """Find a concrete integer where baseline and candidate boundary witnesses disagree."""
    probes = (bw.argument, cw.argument, bw.argument - 1, bw.argument + 1, cw.argument - 1, cw.argument + 1)
    for probe in probes:
        b_val = _eval_boundary_witness(bw, probe)
        c_val = _eval_boundary_witness(cw, probe)
        if type(b_val) is not type(c_val) or b_val != c_val:
            return probe, b_val, c_val
    return bw.argument, bw.expected, _eval_boundary_witness(cw, bw.argument)


def _boundary_map(source: Source) -> dict[tuple[str, str], object]:
    items = witnesses(source) if source.path.endswith(".py") else language_witnesses(source)
    result = {}
    for item in items:
        if not item.branch_only and item.function:
            result.setdefault((item.function, item.parameter), item)
    return result


def verify_patch(
    baseline: Source,
    candidate_text: str,
    baseline_revision: str,
) -> PatchCertificate:
    """Compare a proposed candidate patch against a committed baseline without executing code.

    Combines:
      1. 7-language boundary witness equivalence & off-by-one shift detection.
      2. Python stateful transition relational equivalence & shortest counterexample synthesis.
      3. Invariant regression delta (idempotence, commutativity, dead-state reachability).
      4. Static faithfulness check (F_stat) flagging deleted/evaded verified functions.
    """
    cand_sha = hashlib.sha256(candidate_text.encode("utf-8")).hexdigest()
    candidate = Source(baseline.repo, baseline.path, candidate_text)

    base_bounds = _boundary_map(baseline)
    cand_bounds = _boundary_map(candidate)

    equivalent_fns = []
    boundary_divs = []
    faithfulness = []

    for (fn, param), bw in sorted(base_bounds.items()):
        cw = cand_bounds.get((fn, param))
        if cw is None:
            faithfulness.append({
                "kind": "boundary_witness_evaded",
                "function": fn,
                "parameter": param,
                "reason": "Verified baseline boundary function is missing or became unanalyzable (e.g., unsafe/macro/dynamic) in candidate patch.",
                "baseline_evidence": bw.evidence,
            })
            continue
        if (bw.comparison, bw.argument, bw.expected, bw.alternative) == (
            cw.comparison, cw.argument, cw.expected, cw.alternative
        ):
            equivalent_fns.append(fn)
        else:
            div_input, base_val, cand_val = _diverging_boundary_input(bw, cw)
            boundary_divs.append({
                "function": fn,
                "parameter": param,
                "language": getattr(bw, "language", "Python"),
                "baseline_guard": f"{param} {bw.comparison} {bw.argument}",
                "candidate_guard": f"{param} {cw.comparison} {cw.argument}",
                "diverging_input": div_input,
                "baseline_expected": base_val,
                "candidate_expected": cand_val,
                "baseline_evidence": bw.evidence,
                "candidate_evidence": cw.evidence,
            })

    stateful_divs = []
    invariant_regs = []

    if baseline.path.endswith(".py"):
        cand_rev = f"cand-{cand_sha[:12]}"
        base_compiled = {c.atom.function: c for c in compile_transitions(baseline, baseline_revision)}
        cand_compiled = {c.atom.function: c for c in compile_transitions(candidate, cand_rev)}
        base_idem = {f.function: f for f in transition_idempotence(baseline, baseline_revision)}
        cand_idem = {f.function: f for f in transition_idempotence(candidate, cand_rev)}
        base_comm = {f.function: f for f in transition_commutativity(baseline, baseline_revision)}
        cand_comm = {f.function: f for f in transition_commutativity(candidate, cand_rev)}
        base_reach = {f.function: f for f in transition_reachability(baseline, baseline_revision)}
        cand_reach = {f.function: f for f in transition_reachability(candidate, cand_rev)}

        tracked_fns = sorted(set(base_compiled) | set(base_idem) | set(base_comm) | set(base_reach))
        deadline = time.monotonic() + HISTORY_SECONDS
        for fn in tracked_fns:
            older = base_compiled.get(fn)
            newer = cand_compiled.get(fn)
            if older is not None and newer is None:
                faithfulness.append({
                    "kind": "stateful_function_evaded",
                    "function": fn,
                    "reason": "Verified baseline stateful transition is missing or became unanalyzable in candidate patch.",
                })
                continue
            if older is not None and newer is not None:
                diff = compare_transitions(older, newer, HISTORY_LIMITS, deadline)
                if diff.status == "changed":
                    stateful_divs.append({
                        "function": fn,
                        "initial": diff.initial,
                        "events": list(diff.events),
                        "baseline_trace": list(diff.previous_trace),
                        "candidate_trace": list(diff.current_trace),
                        "domain": diff.domain,
                    })
                elif diff.status == "equivalent_in_bounds":
                    if fn not in equivalent_fns:
                        equivalent_fns.append(fn)

            # Invariant regression delta: only flag NEW violations not present in baseline.
            bi, ci = base_idem.get(fn), cand_idem.get(fn)
            if ci and ci.status == "counterexample" and (not bi or bi.status != "counterexample"):
                invariant_regs.append({
                    "kind": "new_idempotence_violation",
                    "function": fn,
                    "events": list(ci.events),
                    "trace": list(ci.trace),
                })
            bc, cc = base_comm.get(fn), cand_comm.get(fn)
            if cc and cc.status == "counterexample" and (not bc or bc.status != "counterexample"):
                invariant_regs.append({
                    "kind": "new_commutativity_violation",
                    "function": fn,
                    "order_ab": list(cc.order_ab),
                    "order_ba": list(cc.order_ba),
                    "trace_ab": list(cc.trace_ab),
                    "trace_ba": list(cc.trace_ba),
                })
            br, cr = base_reach.get(fn), cand_reach.get(fn)
            if cr and cr.status == "dead_states_detected":
                base_dead = set(br.unreachable_declared_states) if br else set()
                new_dead = sorted(set(cr.unreachable_declared_states) - base_dead, key=repr)
                if new_dead:
                    invariant_regs.append({
                        "kind": "new_dead_states",
                        "function": fn,
                        "new_unreachable_states": new_dead,
                    })

    if boundary_divs or stateful_divs or invariant_regs:
        status = "divergent"
    elif faithfulness:
        status = "verification_evasion"
    elif equivalent_fns:
        status = "equivalent"
    else:
        status = "abstained"

    assumptions = (
        "Evaluated statically on committed baseline vs. candidate patch without executing candidate code.",
        "Equivalence is bounded to supported numeric guard boundaries and declared finite transition domains.",
    )
    body = {
        "status": status,
        "repo": baseline.repo,
        "path": baseline.path,
        "baseline_revision": baseline_revision,
        "candidate_sha256": cand_sha,
        "equivalent_functions": sorted(set(equivalent_fns)),
        "boundary_divergences": boundary_divs,
        "stateful_divergences": stateful_divs,
        "invariant_regressions": invariant_regs,
        "faithfulness_warnings": faithfulness,
        "assumptions": list(assumptions),
    }
    return PatchCertificate(
        status=status,
        repo=baseline.repo,
        path=baseline.path,
        baseline_revision=baseline_revision,
        candidate_sha256=cand_sha,
        equivalent_functions=tuple(sorted(set(equivalent_fns))),
        boundary_divergences=tuple(boundary_divs),
        stateful_divergences=tuple(stateful_divs),
        invariant_regressions=tuple(invariant_regs),
        faithfulness_warnings=tuple(faithfulness),
        assumptions=assumptions,
        patch_certificate_sha256=_seal(body),
    )


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("repository", type=Path)
    parser.add_argument("source_path", help="repository-relative committed file to compare against")
    parser.add_argument("candidate_file", type=Path, help="path to proposed candidate source file")
    parser.add_argument("--authorized-root", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repository.absolute()
    committed = snapshot({"name": repo.name, "path": str(repo)}, authorized_root=args.authorized_root.absolute())
    baseline = next((s for s in committed.sources if s.path == args.source_path), None)
    if not committed.head or baseline is None:
        print(json.dumps({"status": "abstained", "reason": "Committed baseline source not found."}))
        sys.exit(2)
    try:
        candidate_text = args.candidate_file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        parser.error(f"Invalid candidate_file `{args.candidate_file}`: {exc}")
    cert = verify_patch(baseline, candidate_text, committed.head["commit"])
    print(json.dumps(cert.to_dict(), indent=2, ensure_ascii=False, allow_nan=False))
    if cert.status in {"divergent", "verification_evasion"}:
        sys.exit(2)


if __name__ == "__main__":
    main()
