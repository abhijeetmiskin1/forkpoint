"""Zero-execution temporal and behavioral contract model checker with unbounded fixed-point inductive proofs."""

import argparse
from collections import deque
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import sys

from . import oracle
from .export import verify_agent_claim
from .repository import Source, snapshot
from .semantics import MAX_EVENT_VALUES, UNKNOWN, Hypothesis, advance, compile_transitions, key


DEFAULT_MAX_DEPTH = 16
DEFAULT_MAX_STATES = 256


@dataclass(frozen=True)
class RuleVerdict:
    rule_id: str
    kind: str
    path: str
    function: str
    status: str  # "satisfied" | "violated" | "abstained"
    reason: str
    proof_scope: str = "bounded"  # "unbounded_fixed_point" | "bounded_depth" | "exact_witness" | "incomplete"
    witness_events: tuple = ()
    witness_trace: tuple = ()
    evidence: tuple[dict, ...] = ()

    def to_dict(self) -> dict:
        data = asdict(self)
        data["witness_events"] = list(data["witness_events"])
        data["witness_trace"] = list(data["witness_trace"])
        data["evidence"] = list(data["evidence"])
        return data


@dataclass(frozen=True)
class ContractReport:
    status: str  # "passed" | "violated" | "abstained"
    repo: str
    revision: str
    total_rules: int
    satisfied: int
    violated: int
    abstained: int
    verdicts: tuple[dict, ...]
    contract_report_sha256: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data["verdicts"] = list(data["verdicts"])
        return data


def _seal(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _explore_fsm(compiled, *, max_depth: int = DEFAULT_MAX_DEPTH, max_states: int = DEFAULT_MAX_STATES):
    """Oracle-verified BFS over a compiled finite transition, detecting inductive fixed-point closure."""
    atom = compiled.atom
    if not atom.alphabet or len(atom.alphabet) > MAX_EVENT_VALUES:
        return None
    initial = atom.initial
    visited = {key(initial): ((), ())}  # state_key -> (events, trace)
    edges = []  # list of (from_state, event, to_state, prefix_events, prefix_trace)
    queue = deque([(initial, (), ())])
    truncated_at_depth = False
    hit_state_cap = False
    unmodeled_steps = 0
    max_reached_depth = 0

    while queue:
        state, evs, trace = queue.popleft()
        if len(evs) > max_reached_depth:
            max_reached_depth = len(evs)
        at_depth_limit = len(evs) >= max_depth
        for ev in atom.alphabet:
            modeled = advance(atom, state, ev, Hypothesis.RETAIN_STATE)
            direct = oracle.validate(compiled.original, state, (ev,))
            if (modeled is UNKNOWN or direct.status != "validated"
                    or len(direct.trace) != 1 or key(modeled) != key(direct.trace[0])):
                unmodeled_steps += 1
                continue
            nxt = direct.trace[0]
            new_evs = (*evs, ev)
            new_trace = (*trace, nxt)
            edges.append((state, ev, nxt, new_evs, new_trace))
            k = key(nxt)
            if k not in visited:
                if at_depth_limit:
                    truncated_at_depth = True
                    continue
                if len(visited) >= max_states:
                    hit_state_cap = True
                    break
                visited[k] = (new_evs, new_trace)
                queue.append((nxt, new_evs, new_trace))
        if hit_state_cap:
            break

    inductive_fixed_point = (not truncated_at_depth) and (not hit_state_cap) and (unmodeled_steps == 0)
    return {
        "initial": initial,
        "visited": visited,
        "edges": edges,
        "complete": (not hit_state_cap) and (unmodeled_steps == 0),
        "inductive_fixed_point": inductive_fixed_point,
        "truncated_at_depth": truncated_at_depth,
        "hit_state_cap": hit_state_cap,
        "unmodeled_steps": unmodeled_steps,
        "max_reached_depth": max_reached_depth,
    }


def _evaluate_rule(rule: dict, sources_by_path: dict[str, Source], revision: str, fsm_cache: dict | None = None) -> RuleVerdict:
    rule_id = str(rule.get("id") or f"{rule.get('kind', 'rule')}:{rule.get('function', '')}")
    kind = str(rule.get("kind", ""))
    path = str(rule.get("path", ""))
    fn = str(rule.get("function", ""))
    source = sources_by_path.get(path)
    if source is None:
        return RuleVerdict(rule_id, kind, path, fn, "abstained", f"Committed source `{path}` not found.", "incomplete")

    # Delegate boundary and algebraic invariant rules to verify_agent_claim.
    if kind == "boundary_must_return":
        cert = verify_agent_claim(
            source, revision, function=fn, claim_kind="boundary_return",
            argument=rule.get("argument"), claimed_output=rule.get("expected"),
        )
        status = {"verified": "satisfied", "refuted": "violated"}.get(cert.status, "abstained")
        scope = "exact_witness" if status in {"satisfied", "violated"} else "incomplete"
        reason = (f"Boundary `{fn}({rule.get('argument')!r})` returns {cert.expected!r}."
                  if status == "satisfied" else
                  f"Expected {rule.get('expected')!r} at {rule.get('argument')!r}, got {cert.expected!r}."
                  if status == "violated" else cert.assumptions[0])
        return RuleVerdict(rule_id, kind, path, fn, status, reason, scope, cert.counterexample, (), cert.evidence)

    if kind == "must_trace":
        evs = tuple(rule.get("events") or ())
        cert = verify_agent_claim(
            source, revision, function=fn, claim_kind="state_trace",
            initial=rule.get("initial"), events=evs, claimed_output=rule.get("expected"),
        )
        status = {"verified": "satisfied", "refuted": "violated"}.get(cert.status, "abstained")
        scope = "exact_witness" if status in {"satisfied", "violated"} else "incomplete"
        reason = (f"Trace {list(evs)!r} reaches {cert.expected!r}."
                  if status == "satisfied" else
                  f"Trace {list(evs)!r} reached {cert.expected!r} instead of {rule.get('expected')!r}."
                  if status == "violated" else cert.assumptions[0])
        return RuleVerdict(rule_id, kind, path, fn, status, reason, scope, evs,
                           (cert.expected,) if cert.expected is not None else (), cert.evidence)

    if kind in {"must_be_idempotent", "must_be_commutative", "no_dead_states"}:
        claim_map = {
            "must_be_idempotent": "idempotent",
            "must_be_commutative": "commutative",
            "no_dead_states": "reachable",
        }
        cert = verify_agent_claim(
            source, revision, function=fn, claim_kind=claim_map[kind], claimed_output=True,
        )
        status = {"verified": "satisfied", "refuted": "violated"}.get(cert.status, "abstained")
        scope = "exact_witness" if status == "violated" else ("bounded_depth" if status == "satisfied" else "incomplete")
        reason = (f"Invariant `{kind}` satisfied within bounded scan."
                  if status == "satisfied" else
                  f"Invariant `{kind}` violated: counterexample {list(cert.counterexample)!r}."
                  if status == "violated" else cert.assumptions[0])
        return RuleVerdict(rule_id, kind, path, fn, status, reason, scope, cert.counterexample, (), cert.evidence)

    # Temporal model-checking rules: always_not_reachable, eventually_reachable, never_transition.
    if kind not in {"always_not_reachable", "eventually_reachable", "never_transition"}:
        return RuleVerdict(rule_id, kind, path, fn, "abstained", f"Unsupported contract rule kind: {kind}", "incomplete")

    if not path.endswith(".py"):
        return RuleVerdict(rule_id, kind, path, fn, "abstained", "Temporal state-machine contracts require Python transitions.", "incomplete")
    compiled = next((c for c in compile_transitions(source, revision) if c.atom.function == fn), None)
    if compiled is None:
        return RuleVerdict(rule_id, kind, path, fn, "abstained", f"Function `{fn}` is outside the supported finite transition fragment.", "incomplete")

    max_depth = max(1, min(int(rule.get("max_depth", DEFAULT_MAX_DEPTH)), 32))
    max_states = max(1, min(int(rule.get("max_states", DEFAULT_MAX_STATES)), 1024))
    cache_key = (path, fn, max_depth, max_states)
    if fsm_cache is not None and cache_key in fsm_cache:
        fsm = fsm_cache[cache_key]
    else:
        fsm = _explore_fsm(compiled, max_depth=max_depth, max_states=max_states)
        if fsm_cache is not None:
            fsm_cache[cache_key] = fsm
    if fsm is None:
        return RuleVerdict(rule_id, kind, path, fn, "abstained", "Transition lacks a bounded finite event alphabet.", "incomplete")

    n_states = len(fsm["visited"])
    n_edges = len(fsm["edges"])
    closure_scope = "unbounded_fixed_point" if fsm["inductive_fixed_point"] else "bounded_depth"

    if kind == "always_not_reachable":
        forbidden = rule.get("forbidden_state")
        fk = key(forbidden)
        if fk in fsm["visited"]:
            evs, trace = fsm["visited"][fk]
            return RuleVerdict(
                rule_id, kind, path, fn, "violated",
                f"Safety violation: forbidden state {forbidden!r} is reachable via {list(evs)!r}.",
                "exact_witness", evs, trace, compiled.atom.evidence,
            )
        if not fsm["complete"]:
            return RuleVerdict(
                rule_id, kind, path, fn, "abstained",
                "State cap reached or unmodeled step encountered; cannot certify safety.",
                "incomplete", (), (), compiled.atom.evidence,
            )
        reason = (
            f"Unbounded safety proved (inductive fixed point: {n_states} states, {n_edges} edges closed over all trace lengths): "
            f"{forbidden!r} is unreachable."
            if fsm["inductive_fixed_point"] else
            f"Bounded safety verified within depth {max_depth} ({n_states} states explored; frontier truncated): "
            f"{forbidden!r} not reached."
        )
        return RuleVerdict(rule_id, kind, path, fn, "satisfied", reason, closure_scope, (), (), compiled.atom.evidence)

    if kind == "eventually_reachable":
        target = rule.get("target_state")
        tk = key(target)
        if tk in fsm["visited"]:
            evs, trace = fsm["visited"][tk]
            return RuleVerdict(
                rule_id, kind, path, fn, "satisfied",
                f"Liveness verified: target state {target!r} is reachable via {list(evs)!r}.",
                "exact_witness", evs, trace, compiled.atom.evidence,
            )
        if not fsm["complete"]:
            return RuleVerdict(
                rule_id, kind, path, fn, "abstained",
                "State cap reached or unmodeled step encountered; cannot refute reachability.",
                "incomplete", (), (), compiled.atom.evidence,
            )
        reason = (
            f"Unbounded liveness violation (inductive fixed point: {n_states} states, {n_edges} edges closed): "
            f"{target!r} is unreachable for all trace lengths."
            if fsm["inductive_fixed_point"] else
            f"Bounded liveness violation: target state {target!r} not reached within depth {max_depth}."
        )
        return RuleVerdict(rule_id, kind, path, fn, "violated", reason, closure_scope, (), (), compiled.atom.evidence)

    if kind == "never_transition":
        from_state = rule.get("from_state")
        to_state = rule.get("to_state")
        fk, tk = key(from_state), key(to_state)
        for src_s, ev, dst_s, evs, trace in fsm["edges"]:
            if key(src_s) == fk and key(dst_s) == tk:
                return RuleVerdict(
                    rule_id, kind, path, fn, "violated",
                    f"Monotonicity violation: forbidden edge {from_state!r} --({ev!r})--> {to_state!r} via {list(evs)!r}.",
                    "exact_witness", evs, trace, compiled.atom.evidence,
                )
        if not fsm["complete"]:
            return RuleVerdict(
                rule_id, kind, path, fn, "abstained",
                "State cap reached or unmodeled step encountered; cannot certify monotonicity.",
                "incomplete", (), (), compiled.atom.evidence,
            )
        reason = (
            f"Unbounded monotonicity proved (inductive fixed point: {n_states} states, {n_edges} edges closed over all trace lengths): "
            f"no transition from {from_state!r} to {to_state!r}."
            if fsm["inductive_fixed_point"] else
            f"Bounded monotonicity verified within depth {max_depth} ({n_states} states explored; frontier truncated): "
            f"no transition from {from_state!r} to {to_state!r}."
        )
        return RuleVerdict(rule_id, kind, path, fn, "satisfied", reason, closure_scope, (), (), compiled.atom.evidence)

    return RuleVerdict(rule_id, kind, path, fn, "abstained", "Unreachable rule branch.", "incomplete")


def check_contract(
    sources: tuple[Source, ...] | list[Source],
    revision: str,
    repo_name: str,
    contract: dict,
) -> ContractReport:
    """Statically model-check a declarative behavioral contract against committed sources."""
    rules = contract.get("rules") or []
    sources_by_path = {s.path: s for s in sources}
    fsm_cache = {}
    verdicts = [_evaluate_rule(r, sources_by_path, revision, fsm_cache).to_dict() for r in rules]
    satisfied = sum(1 for v in verdicts if v["status"] == "satisfied")
    violated = sum(1 for v in verdicts if v["status"] == "violated")
    abstained = sum(1 for v in verdicts if v["status"] == "abstained")
    status = "violated" if violated else ("passed" if satisfied else "abstained")
    body = {
        "status": status,
        "repo": repo_name,
        "revision": revision,
        "total_rules": len(verdicts),
        "satisfied": satisfied,
        "violated": violated,
        "abstained": abstained,
        "verdicts": verdicts,
    }
    return ContractReport(
        status=status,
        repo=repo_name,
        revision=revision,
        total_rules=len(verdicts),
        satisfied=satisfied,
        violated=violated,
        abstained=abstained,
        verdicts=tuple(verdicts),
        contract_report_sha256=_seal(body),
    )


def check_repository_contract(
    repo_path: str | Path,
    contract: dict,
    *,
    authorized_root: str | Path,
) -> dict:
    """Snapshot a committed Git repository and model-check a behavioral contract against HEAD."""
    repo_dir = Path(repo_path).absolute()
    committed = snapshot({"name": repo_dir.name, "path": str(repo_dir)}, authorized_root=Path(authorized_root).absolute())
    if committed.head is None:
        return {"status": "abstained", "reason": "Authorized committed Git main branch is unavailable."}
    return check_contract(committed.sources, committed.head["commit"], repo_dir.name, contract).to_dict()


def main():
    from . import __version__

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"forkpoint {__version__}")
    parser.add_argument("repository", type=Path)
    parser.add_argument("contract_file", type=Path, help="JSON behavioral contract specification")
    parser.add_argument("--authorized-root", type=Path, required=True)
    args = parser.parse_args()
    try:
        contract = json.loads(args.contract_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        parser.error(f"Invalid contract_file `{args.contract_file}`: {exc}")
    if not isinstance(contract, dict):
        parser.error(f"Invalid contract_file `{args.contract_file}`: top-level JSON value must be an object.")
    report = check_repository_contract(args.repository, contract, authorized_root=args.authorized_root)
    print(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False))
    if report.get("status") == "violated":
        sys.exit(2)


if __name__ == "__main__":
    main()
