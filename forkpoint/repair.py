"""Zero-execution deterministic CEGIS repair synthesizer for behavioral contract violations."""

import argparse
import ast
from dataclasses import asdict, dataclass
import difflib
import hashlib
import json
from pathlib import Path
import sys

from .contracts import check_contract
from .repository import Source, snapshot
from .witness import witnesses


_FLIP_OP = {"<": "<=", "<=": "<", ">": ">=", ">=": ">"}


@dataclass(frozen=True)
class RepairCertificate:
    status: str  # "repaired" | "already_satisfied" | "unrepaired" | "abstained"
    repo: str
    revision: str
    target_path: str
    candidates_evaluated: int
    before_violated: int
    after_violated: int
    after_satisfied: int
    proof_scopes: tuple[str, ...]
    unified_diff: str
    repaired_source: str
    repair_certificate_sha256: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data["proof_scopes"] = list(data["proof_scopes"])
        return data


def _seal(payload: dict) -> str:
    canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def _make_certificate(
    *, status: str, repo: str, revision: str, target_path: str,
    candidates_evaluated: int, before_violated: int, after_violated: int,
    after_satisfied: int, proof_scopes: list[str], unified_diff: str, repaired_source: str,
) -> RepairCertificate:
    body = {
        "status": status,
        "repo": repo,
        "revision": revision,
        "target_path": target_path,
        "candidates_evaluated": candidates_evaluated,
        "before_violated": before_violated,
        "after_violated": after_violated,
        "after_satisfied": after_satisfied,
        "proof_scopes": proof_scopes,
        "unified_diff": unified_diff,
        "repaired_source": repaired_source,
    }
    return RepairCertificate(
        status=status,
        repo=repo,
        revision=revision,
        target_path=target_path,
        candidates_evaluated=candidates_evaluated,
        before_violated=before_violated,
        after_violated=after_violated,
        after_satisfied=after_satisfied,
        proof_scopes=tuple(proof_scopes),
        unified_diff=unified_diff,
        repaired_source=repaired_source,
        repair_certificate_sha256=_seal(body),
    )


def _candidate_patches_for_violation(source: Source, violation: dict) -> list[str]:
    """Generate minimal, surgical AST-guided candidate source texts for a violated Python rule."""
    if not source.path.endswith(".py"):
        return []
    lines = source.text.splitlines(keepends=True)
    kind = violation.get("kind", "")
    fn_name = violation.get("function", "")
    candidates = []

    if kind == "boundary_must_return":
        for w in witnesses(source):
            if w.function == fn_name and w.comparison in _FLIP_OP:
                idx = w.start - 1
                if 0 <= idx < len(lines):
                    flipped = _FLIP_OP[w.comparison]
                    new_line = lines[idx].replace(f" {w.comparison} ", f" {flipped} ", 1)
                    if new_line == lines[idx]:
                        new_line = lines[idx].replace(w.comparison, flipped, 1)
                    if new_line != lines[idx]:
                        patched = lines.copy()
                        patched[idx] = new_line
                        candidates.append("".join(patched))
                    arg_str = str(w.argument)
                    for delta in (-1, 1):
                        shifted = lines[idx].replace(arg_str, str(w.argument + delta), 1)
                        if shifted != lines[idx]:
                            patched = lines.copy()
                            patched[idx] = shifted
                            candidates.append("".join(patched))
        return candidates

    if kind in {"never_transition", "always_not_reachable"}:
        try:
            tree = ast.parse(source.text, filename=source.path)
        except SyntaxError:
            return []
        fn_node = next(
            (n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn_name),
            None,
        )
        if fn_node is None or not fn_node.args.args:
            return []
        state_param = fn_node.args.args[0].arg
        # Identify offending return literals from the witness trace.
        bad_states = set()
        if violation.get("witness_trace"):
            bad_states.add(violation["witness_trace"][-1])
        for node in ast.walk(fn_node):
            if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant):
                if node.value.value in bad_states and node.lineno is not None:
                    idx = node.lineno - 1
                    if 0 <= idx < len(lines):
                        indent = lines[idx][: len(lines[idx]) - len(lines[idx].lstrip())]
                        newline = "\n" if lines[idx].endswith("\n") else ""
                        patched = lines.copy()
                        patched[idx] = f"{indent}return {state_param}{newline}"
                        candidates.append("".join(patched))
        return candidates

    return candidates


def synthesize_repair(
    sources: tuple[Source, ...] | list[Source],
    revision: str,
    repo_name: str,
    contract: dict,
) -> RepairCertificate:
    """Synthesize and verify a minimal zero-execution repair for violated behavioral contracts."""
    baseline = check_contract(sources, revision, repo_name, contract)
    if baseline.violated == 0:
        scopes = sorted({v["proof_scope"] for v in baseline.verdicts})
        return _make_certificate(
            status="already_satisfied" if baseline.satisfied > 0 else "abstained",
            repo=repo_name, revision=revision, target_path="",
            candidates_evaluated=0, before_violated=0, after_violated=0,
            after_satisfied=baseline.satisfied, proof_scopes=scopes,
            unified_diff="", repaired_source="",
        )

    orig_by_path = {s.path: s for s in sources}
    current_sources = tuple(sources)
    current_report = baseline
    evaluated = 0
    seen_states = set()
    edited_paths: list[str] = []

    for _round in range(4):
        violations = [v for v in current_report.verdicts if v["status"] == "violated"]
        if not violations:
            break
        improved = False
        for viol in violations:
            path = viol.get("path", "")
            src = next((s for s in current_sources if s.path == path), None)
            if src is None:
                continue
            for cand_text in _candidate_patches_for_violation(src, viol):
                if (path, cand_text) in seen_states:
                    continue
                seen_states.add((path, cand_text))
                evaluated += 1
                cand_sources = tuple(
                    Source(s.repo, s.path, cand_text) if s.path == path else s
                    for s in current_sources
                )
                checked = check_contract(cand_sources, revision, repo_name, contract)
                if checked.violated == 0 and checked.satisfied >= baseline.satisfied:
                    if path not in edited_paths:
                        edited_paths.append(path)
                    target_path = edited_paths[0] if len(edited_paths) == 1 else ",".join(edited_paths)
                    diff_parts = []
                    for ep in edited_paths:
                        orig_src = orig_by_path[ep]
                        new_src = next(s for s in cand_sources if s.path == ep)
                        diff_parts.append("".join(difflib.unified_diff(
                            orig_src.text.splitlines(keepends=True),
                            new_src.text.splitlines(keepends=True),
                            fromfile=f"a/{ep}",
                            tofile=f"b/{ep}",
                        )))
                    final_src = next(s.text for s in cand_sources if s.path == edited_paths[0])
                    scopes = sorted({v["proof_scope"] for v in checked.verdicts})
                    return _make_certificate(
                        status="repaired",
                        repo=repo_name,
                        revision=revision,
                        target_path=target_path,
                        candidates_evaluated=evaluated,
                        before_violated=baseline.violated,
                        after_violated=checked.violated,
                        after_satisfied=checked.satisfied,
                        proof_scopes=scopes,
                        unified_diff="".join(diff_parts),
                        repaired_source=final_src,
                    )
                if checked.violated < current_report.violated and checked.satisfied >= current_report.satisfied:
                    current_sources = cand_sources
                    current_report = checked
                    if path not in edited_paths:
                        edited_paths.append(path)
                    improved = True
                    break
            if improved:
                break
        if not improved:
            break

    first_viol = next((v for v in baseline.verdicts if v["status"] == "violated"), {})
    return _make_certificate(
        status="unrepaired",
        repo=repo_name,
        revision=revision,
        target_path=first_viol.get("path", ""),
        candidates_evaluated=evaluated,
        before_violated=baseline.violated,
        after_violated=current_report.violated,
        after_satisfied=current_report.satisfied,
        proof_scopes=sorted({v["proof_scope"] for v in current_report.verdicts}),
        unified_diff="",
        repaired_source="",
    )


def synthesize_repository_repair(
    repo_path: str | Path,
    contract: dict,
    *,
    authorized_root: str | Path,
) -> dict:
    """Snapshot a committed Git repository and synthesize a verified repair for any violated contract."""
    repo_dir = Path(repo_path).absolute()
    committed = snapshot({"name": repo_dir.name, "path": str(repo_dir)}, authorized_root=Path(authorized_root).absolute())
    if committed.head is None:
        return {"status": "abstained", "reason": "Authorized committed Git main branch is unavailable."}
    return synthesize_repair(committed.sources, committed.head["commit"], repo_dir.name, contract).to_dict()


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
    cert = synthesize_repository_repair(args.repository, contract, authorized_root=args.authorized_root)
    print(json.dumps(cert, indent=2, ensure_ascii=False, allow_nan=False))
    if cert.get("status") not in {"repaired", "already_satisfied"}:
        sys.exit(2)


if __name__ == "__main__":
    main()
