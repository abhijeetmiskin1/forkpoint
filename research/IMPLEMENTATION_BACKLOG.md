# Forkpoint Implementation Backlog

## Cycle 1 (`F1–F9` — Committed at `4c39043`)
- [x] **F1 — PR Comment / GitHub Job Summary Markdown** (`forkpoint/present.py`, `--format markdown`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F2 — Mermaid `stateDiagram-v2` Exporter** (`forkpoint/present.py`, `--format mermaid`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F3 — Shields-Style Status Badge SVG & `1200×630` README Share Card SVG** (`forkpoint/present.py`, `--format badge|card`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F4 — Interactive File Tree Sidebar with per-file counts** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F5 — Clickable SVG Language & Category Distribution Chart** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F6 — Keyboard Command Palette (`⌘K` / `Ctrl+K`, `/`, `T`, `Esc`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F7 — Dark / Light Theme Toggle (`localStorage`) + `prefers-reduced-motion`** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F8 — Persistent Finding Triage (`Open` / `Reviewed` / `Flagged` / `Muted`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F9 — Click-to-Focus SVG State Trace Nodes + In-Dashboard Markdown/Mermaid/CSV Export** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified

## Cycle 2 (`F10–F13` — Complete)
- [x] **F10 — Deterministic 0–100 Health Score (A–F Grades) + Live Triage-Adjusted Readiness Pill** (`forkpoint/baseline.py`, `forkpoint/audit.py`, `forkpoint/present.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F11 — Baseline Audit Diffing CLI (`NEW` / `RESOLVED` / `PERSISTENT`, `--fail-on-new` exit 2)** (`forkpoint/baseline.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F12 — Zero-Dependency GitHub Actions Workflow Generator (`init-ci`)** (`forkpoint/baseline.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F13 — In-Browser Offline Baseline Diff Modal (`FileReader`, zero network, CSP-safe)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified

## Cycle 3 (`F14–F16` — Complete)
- [x] **F14 — Interactive Witness What-If Boundary Simulator (`#sim-modal`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F15 — One-Click Triage & SARIF Suppression Audit Exporter (`forkpoint.triage.v1`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F16 — Interactive Keyboard Shortcuts Cheatsheet Overlay (`#shortcuts-modal`, `B`/`D`/`?` hotkeys)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified

## Cycle 4 (`F17–F19` — Complete)
- [x] **F17 — Interactive SVG Behavioral Health Speedometer Gauge (`#health-gauge`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F18 — Bulk Triage Actions & Persistent Per-Finding Reviewer Notes (`bulkSetTriage`, `setCardNote`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F19 — One-Click Combined Regression Test Suite Exporter (`downloadAllTests`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified

## Cycle 5 (`F20–F22` — Complete)
- [x] **F20 — Round-Trip Offline Triage Import (`applyTriagePayload`, `triggerTriageImport`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F21 — One-Click Copy-as-GitHub-Issue Markdown per Finding Card (`buildFindingIssueMarkdown`, `copyFindingIssue`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F22 — One-Click Quick Filter Presets (`Blocking Only`, `Needs Review`, `With Notes`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified

## Cycle 6 (`F23–F24` — Complete)
- [x] **F23 — Interactive File × Category Risk Hotspot Matrix (`#hotspot-matrix`, `applyHotspotCell`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F24 — Finding Sort Selector & Compact/Card View Mode (`#sort-select`, `#compact-btn`, `sortCards`, `toggleCompactView`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified

## Cycle 7 (`F25–F26` — Complete)
- [x] **F25 — Interactive CI Policy Gate Simulator & CLI Generator (`#policy-modal`, `openPolicyModal`, `evaluatePolicySim`, `copyPolicyCli`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
- [x] **F26 — Keyboard-First Rapid Triage Navigation (`J`/`K` + `R`/`F`/`M`/`O` + `Enter`, `stepCardFocus`, `triageFocusedCard`)** (`forkpoint/audit.py`)
  - [x] Discovered [x] Researched [x] Approved [x] Designed [x] Implemented [x] Tested [x] Verified
