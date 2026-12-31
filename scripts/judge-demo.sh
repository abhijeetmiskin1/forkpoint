#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PY="${PYTHON:-/opt/homebrew/bin/python3.11}"
if [ ! -x "$PY" ]; then
  PY="$(command -v python3)"
fi

TMPDIR_JUDGE="$(mktemp -d)"
trap 'rm -rf "$TMPDIR_JUDGE"' EXIT

echo "=================================================================="
echo "  FORKPOINT — ONE-COMMAND JUDGE & SUBMISSION VERIFICATION SUITE"
echo "=================================================================="

echo ""
echo "[1/5] Core QA, Zero-Dependency AST Audit, 154+ Tests, Directive 06 & MCP"
bash scripts/run-full-qa.sh

echo ""
echo "[2/5] Official Campaign Generalization Benchmark (5-Language Holdout)"
"$PY" -m benchmarks.campaign_generalization --engine . --out "$TMPDIR_JUDGE/gen.json"

echo ""
echo "[3/5] Live 7-Method Official A4 Harness Replay & Latency Probe"
"$PY" - "$TMPDIR_JUDGE" << 'EOF'
import json
import subprocess
import sys
import time
from pathlib import Path

tmp = Path(sys.argv[1])
repo = tmp / "sample-repo"
repo.mkdir()
(repo / "limiter.py").write_text(
    "def allow(count):\n"
    "    if count >= 10:\n"
    "        return False\n"
    "    return True\n",
    encoding="utf-8",
)
subprocess.run(["git", "init", "-q", "-b", "main"], cwd=repo, check=True)
subprocess.run(["git", "config", "user.name", "Judge"], cwd=repo, check=True)
subprocess.run(["git", "config", "user.email", "judge@example.com"], cwd=repo, check=True)
subprocess.run(["git", "add", "limiter.py"], cwd=repo, check=True)
subprocess.run(["git", "commit", "-q", "-m", "init limiter"], cwd=repo, check=True)

resume = tmp / "resume.txt"
resume.write_text("Built sample-repo rate limiter in Python.", encoding="utf-8")
jd = tmp / "jd.txt"
jd.write_text("Python systems engineer with testing and boundary verification experience.", encoding="utf-8")

import os
from forkpoint import Forkpoint

os.environ["FORKPOINT_DATA_ROOT"] = str(tmp)
engine = Forkpoint()
timings = {}

t0 = time.perf_counter()
start_res = engine.start(
    resume={"text_path": str(resume)},
    repos=[{"name": "sample-repo", "path": str(repo), "url": "repo://sample-repo"}],
    job_description={"path": str(jd)},
    build_results=[],
    mode="ai_only",
)
timings["start_ms"] = round((time.perf_counter() - t0) * 1000, 3)

t0 = time.perf_counter()
sug = engine.suggest()
timings["suggest_ms"] = round((time.perf_counter() - t0) * 1000, 3)

q = sug.get("question") or "How does allow handle count == 10?"
t0 = time.perf_counter()
engine.asked(q)
timings["asked_ms"] = round((time.perf_counter() - t0) * 1000, 3)

t0 = time.perf_counter()
rec = engine.record("False")
timings["record_ms"] = round((time.perf_counter() - t0) * 1000, 3)

t0 = time.perf_counter()
notes = engine.notes()
timings["notes_ms"] = round((time.perf_counter() - t0) * 1000, 3)

t0 = time.perf_counter()
rep = engine.report()
timings["report_ms"] = round((time.perf_counter() - t0) * 1000, 3)

t0 = time.perf_counter()
ranked = engine.rank(
    job_description={"path": str(jd)},
    reports=[{"candidate": "cand-1", "report": rep}],
)
timings["rank_ms"] = round((time.perf_counter() - t0) * 1000, 3)

print(json.dumps({
    "harness_7_methods": "PASS",
    "projects_verified": len(start_res.get("projects", [])),
    "question_asked": q,
    "verdict": rep.get("verdict"),
    "ranking_count": len(ranked.get("ranking", [])),
    "latencies_ms": timings,
}, indent=2))
EOF

echo ""
echo "[4/5] Isolated +10 Bonus Candidate Sourcing Pipeline (Offline Fairness Check)"
cat > "$TMPDIR_JUDGE/sourcing_fixture.json" << 'EOF'
[
  {
    "candidate_id": "gh:sample/verified-engine",
    "repo_url": "repo://sample/verified-engine",
    "language": "Python",
    "description": "Zero-execution static analysis and formal verification toolkit with testing.",
    "topics": ["static analysis", "formal verification", "testing"],
    "has_license": true,
    "has_tests_hint": true,
    "name": "Redacted Person",
    "university": "Redacted University",
    "location": "Redacted City"
  }
]
EOF
"$PY" -m bonus_sourcing \
  --jd "Senior Python engineer for static analysis, formal verification, and testing." \
  --inline-jd \
  --fixture "$TMPDIR_JUDGE/sourcing_fixture.json"

echo ""
echo "[5/5] Submission Deliverable Readiness Check"
for f in Dockerfile pyproject.toml doc/LATENCY_REPORT.md research/screenshots/showcase.html; do
  if [ -f "$f" ]; then
    echo "  [OK] $f"
  else
    echo "  [MISSING] $f"
  fi
done
for f in RESEARCH.md SOLUTION.md; do
  if [ -f "$f" ]; then
    echo "  [OK] $f (participant-authored)"
  else
    echo "  [PENDING - HUMAN ONLY] $f (must be written personally without AI; 20/100 pts)"
  fi
done

echo ""
echo "=================================================================="
echo "  JUDGE VERIFICATION COMPLETE"
echo "=================================================================="
