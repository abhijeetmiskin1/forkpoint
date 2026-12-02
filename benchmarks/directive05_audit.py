"""Account for every recorded Directive 04 question and its evidence opportunity."""

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path


def source_key(turn):
    if turn["stage"] not in {"sequence", "contrast"}:
        return None
    for item in turn["evidence"]:
        if item["type"] == "code":
            return item["repo"], item["path"], item["start_line"], item["end_line"]
    return None


def classify(rows):
    stages = Counter()
    novelty = Counter()
    details = []
    for trial in rows:
        seen = set()
        for turn in trial["turns"]:
            stage = turn["stage"]
            stages[stage] += 1
            key = source_key(turn)
            if key is None:
                category = "outside transition metric"
            elif turn["status"] not in {"verified", "contradicted"}:
                category = "unresolved transition"
            elif key in seen:
                category = "repeated transition evidence"
            else:
                category = "new scoped transition evidence"
                seen.add(key)
            novelty[category] += 1
            details.append({"family": trial["family"], "profile": trial["profile"],
                            "turn": turn["number"], "stage": stage, "status": turn["status"],
                            "source_group": key, "category": category})
    return {"stages": dict(stages), "novelty": dict(novelty), "turns": details}


def audit(artifact):
    data = json.loads(gzip.decompress(artifact.read_bytes()))
    live = data["policies"]["live"]
    results = {}
    for policy, rows in data["policies"].items():
        same_profiles = [(a["family"], a["profile"]) for a in rows] == [
            (a["family"], a["profile"]) for a in live]
        same_opener = sum(bool(a["turns"] and b["turns"] and
                               a["turns"][0]["question"] == b["turns"][0]["question"])
                           for a, b in zip(rows, live, strict=True))
        classified = classify(rows)
        official = data["summary"][policy]
        assert sum(classified["stages"].values()) == official["questions"]
        assert classified["novelty"].get("new scoped transition evidence", 0) == official["observations"]
        results[policy] = {"same_profile_order": same_profiles, "opener_equal": same_opener,
                           "reported": official, **classified}
    live_novelty = results["live"]["novelty"]
    fixed_novelty = results["fixed-opener"]["novelty"]
    return {"runtime": data["revision"], "profiles": len(live), "budget": data["budget"], "policies": results,
            "question_delta": {key: live_novelty.get(key, 0) - fixed_novelty.get(key, 0)
                               for key in sorted(set(live_novelty) | set(fixed_novelty))},
            "limitations": ["Reconstructed independence identity uses repo and primary source span in these fixtures.",
                            "Stages outside the transition metric are not inherently unproductive.",
                            "Counterfactual and contribution answers are absent from this synthetic respondent.",
                            "The artifact does not time experiment generation comparably across both policies."]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifact", type=Path,
                        default=Path("doc/validation/directive04/release-live.json.gz"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.artifact)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for name, values in result["policies"].items():
        print(name, values["stages"], values["novelty"])


if __name__ == "__main__":
    main()
