# Forkpoint Feature & UI Inventory

| ID | Module | Surface / Tab | Feature | Expected Behavior | Test Status |
| :--- | :--- | :--- | :--- | :--- | :--- |
| F001 | `forkpoint/audit.py` | CLI `--format` (9 formats) | `json`, `html`, `sarif`, `intoto`, `markdown`, `mermaid`, `badge`, `card`, `csv` | Deterministic offline output with SHA-256 seal | PASS (live CLI smoke) |
| F002 | `forkpoint/audit.py` | Dashboard Hero | Health Score Badge (`#verified-health`) + SHA-256 seal | Displays deterministic 0–100 score & A–F grade; immutable on triage mute | PASS (unit + JSC live DOM) |
| F003 | `forkpoint/audit.py` | Dashboard Toolbar | 14 actions (6 downloads, Copy SHA-256, Compare Baseline, ⌘K, Dark Mode, File Tree, RGB Aura, Tests, Print) | All triggers valid; single-quote repo names sanitized in filenames | PASS (BUG-003 fixed + unit + JSC) |
| F004 | `forkpoint/audit.py` | Dashboard Tabs & Filters | 6 category tabs (`All`, `Stateful`, `Boundary`, `Composed`, `Invariants`, `Regressions`), Search (`#q`), File Tree (`#file-tree`), SVG Charts (`#dist-chart`) | Filters cards cleanly and updates `#visible-count` | PASS (unit + JSC) |
| F005 | `forkpoint/audit.py` | Triage & Readiness | Per-card `Open`/`Reviewed`/`Flagged`/`Muted` in `localStorage` + Live Readiness pill (`#live-readiness`) | Recalculates live readiness on mute without mutating `#verified-health` | PASS (JSC live DOM) |
| F006 | `forkpoint/audit.py` | Modals (`#inspector`, `#cmdk`, `#diff-modal`) | Witness JSON Inspector, Command Palette (`⌘K`), Offline Baseline Diff (`FileReader`) | Opens/closes on click/`Esc`; classifies `NEW`/`RESOLVED`/`PERSISTENT` locally | PASS (JSC live DOM + unit) |
| F007 | `forkpoint/baseline.py` | CLI `diff` & `init-ci` | SHA-256 finding fingerprints, diff JSON/Markdown, `--fail-on-new` exit 2, GitHub Actions YAML | Exits 2 on new blocking findings, 0 when clean; emits valid workflow YAML | PASS (live CLI + unit) |
| F008 | `forkpoint/mcp_server.py` | MCP JSON-RPC 2.0 stdio | 9 verification tools (`audit`, `verify_claim`, `export_tests`, `diff_history`, `selfplay`, `verify_integrity`, `verify_patch`, `check_contract`, `synthesize_repair`) | Responds to requests; notifications silent; blocks traversal outside `--authorized-root` | PASS (BUG-002 fixed + live stdio) |
| F009 | `forkpoint/__main__.py` | Official Interview Protocol | `start`, `suggest`, `asked`, `record`, `notes`, `report`, `rank` over stdin/stdout | Rejects invalid types, NaN, and oversized >16MB requests | PASS (live stdio + unit) |
| F010 | `forkpoint/demo.py` | Polyglot Showcase CLI | Generates 5-language demo repo + HTML/SARIF/in-toto/Markdown/Mermaid/Badge/Card/CSV | `integrity_valid: true`, zero execution | PASS (live CLI) |
| F011 | `forkpoint/audit.py` | Visual Browser Rendering | Full Chromium pixel layout & responsive viewport check | Zero horizontal overflow across desktop/tablet/mobile | NOT TESTED (macOS sandbox SEGV on headless Chrome binary) |
