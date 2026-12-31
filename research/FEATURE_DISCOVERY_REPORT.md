# Forkpoint Feature Discovery Report

- **Project**: Forkpoint (`/Users/abhijeetmiskin/AppData/IICPC`)
- **Research Date**: 2026-12-31
- **Hard Constraints**: Python 3.11 stdlib + Git only, zero external runtime dependencies, zero network calls during analysis, zero execution of candidate code, preserve all 133 existing unit tests and Directive 06 invariants.

## 1. Project Baseline Inventory

| Capability | Status | Location | Notes |
| :--- | :--- | :--- | :--- |
| Zero-execution behavioral audit (`json`, `html`, `sarif`, `intoto`) | Fully functional | `forkpoint/audit.py` | HTML dashboard had flat card grid, no file tree, no dark mode, no command palette, no triage persistence, no charts |
| 7-language boundary witnesses | Fully functional | `forkpoint/witness.py`, `language_semantics.py` | Python, JS, TS, Java, C, Go, Rust |
| Unbounded temporal contract checking (`FP008`) | Fully functional | `forkpoint/contracts.py` | Fixed-point closure proven in `512970d` |
| Multi-violation CEGIS repair | Fully functional | `forkpoint/repair.py` | Synthesizes minimal verified unified diffs |
| Pre-commit patch firewall | Fully functional | `forkpoint/patch_gate.py` | Exact boundary evaluation across unequal thresholds |
| 9-tool MCP server | Fully functional | `forkpoint/mcp_server.py` | Stdio JSON-RPC for Claude Desktop / Cursor / Windsurf |
| PR Comment / Job Summary Markdown | Missing | — | No reviewer-friendly Markdown digest |
| Mermaid `stateDiagram-v2` export | Missing | — | No copy/pasteable state diagrams for PRs/docs |
| README status badge & `1200×630` SVG share card | Missing | — | No embeddable visual proof cards |
| Interactive file tree & distribution charts | Missing | `forkpoint/audit.py` | Hard to navigate multi-file repositories |
| Keyboard Command Palette (`⌘K` / `Ctrl+K`) | Missing | `forkpoint/audit.py` | No fast keyboard workflow |
| Persistent finding triage (`localStorage`) | Missing | `forkpoint/audit.py` | Reviewers cannot mark findings Reviewed/Flagged/Muted |
| Dark/light theme + `prefers-reduced-motion` | Missing | `forkpoint/audit.py` | Light-only theme |

## 2. Live Ecosystem Research (Verified Sources)

| Source / Project | URL | Verified Capability | License / Deps | Integration Strategy |
| :--- | :--- | :--- | :--- | :--- |
| **naveen-ithappu/sarif-explorer** | https://github.com/naveen-ithappu/sarif-explorer | Zero-dep HTML SARIF viewer with collapsible file tree, per-file violation counts, stats dashboard | Open source (Node CLI pattern) | Adapt file-tree & per-file density UX directly in `render_audit_html()` (zero deps) |
| **SiteQ8/Naqsha** | https://github.com/SiteQ8/Naqsha | Self-contained HTML SVG diagrams with click-to-focus node highlight, `/` search, `T` dark/light toggle, `Esc` clear, `prefers-reduced-motion`, clean SVG + `1200×630` share card | Open source (zero dep pattern) | Adapt interactive SVG focus, keyboard shortcuts, reduced-motion, and `1200×630` share card SVG |
| **noviciusss/AgentGuard** | https://github.com/noviciusss/AgentGuard | Offline AST-only analyzer with Mermaid graph visualizer (`graph` command) for PRs/docs | Open source | Implement deterministic Mermaid `stateDiagram-v2` exporter in `forkpoint/present.py` |
| **AAH20/ast-cadence** | https://github.com/AAH20/ast-cadence | Python AST to `stateDiagram-v2` workflow visualization | Open source | Pattern confirmation for stdlib-only Mermaid export |
| **b-zurg/sarif-to-markdown** | https://github.com/marketplace/actions/sarif-markdown-report | CI-ready Markdown summary with severity tables, collapsible `<details>` blocks, GitHub Job Summary support | GitHub Action (Node) | Implement native `render_pr_markdown()` directly in `forkpoint/present.py` |
| **SafeAI Static Analysis** | https://github.com/marketplace/actions/safeai-static-analysis | `--pr-comment` reviewer-facing Markdown with explicit assurance boundary section | GitHub Action | Include explicit zero-execution assurance boundary in Forkpoint PR Markdown |
| **microsoft/sarif-web-component** | https://github.com/microsoft/sarif-web-component | Standard SARIF viewer grouping & severity facets | MIT (React) | Reference only — React bundle violates zero-dependency constraint |
| **cmdk / Raycast pattern (Product Hunt)** | https://www.producthunt.com/products/cmdk/alternatives | Universal `⌘K` / `Ctrl+K` fuzzy command palette for developer tools | Pattern reference | Build zero-dep native JS command palette inside `render_audit_html()` |

## 3. Feature Evaluation & Scoring

| Feature | Score / 100 | Tier | Decision |
| :--- | :---: | :---: | :--- |
| Interactive File Tree Sidebar with per-file counts | 95 | **S-TIER** | Implement in `forkpoint/audit.py` |
| Keyboard Command Palette (`⌘K` / `Ctrl+K`, `/`, `T`, `Esc`) | 94 | **S-TIER** | Implement in `forkpoint/audit.py` |
| PR Comment / Job Summary Markdown (`--format markdown`) | 93 | **S-TIER** | Implement in `forkpoint/present.py` + `audit.py` |
| Mermaid `stateDiagram-v2` Exporter (`--format mermaid`) | 92 | **S-TIER** | Implement in `forkpoint/present.py` + `audit.py` |
| Dark/Light Theme Toggle + `prefers-reduced-motion` | 91 | **S-TIER** | Implement in `forkpoint/audit.py` |
| Persistent Finding Triage (`localStorage` Open/Reviewed/Flagged/Muted) | 90 | **S-TIER** | Implement in `forkpoint/audit.py` |
| Visual SVG Distribution Chart (languages & categories, clickable) | 89 | **A-TIER** | Implement in `forkpoint/audit.py` |
| README Status Badge SVG & `1200×630` Share Card SVG | 88 | **A-TIER** | Implement in `forkpoint/present.py` + `audit.py` |
| Click-to-Focus SVG State Trace Nodes | 86 | **A-TIER** | Implement in `forkpoint/audit.py` |
| In-Dashboard CSV + PR Markdown + Mermaid Downloads | 85 | **A-TIER** | Implement in `forkpoint/audit.py` |
| Hosted Next.js / FastAPI SaaS Dashboard (like AgentGuard) | 35 | **REJECT** | Violates Forkpoint's offline zero-dependency architecture |
| React `@microsoft/sarif-web-component` embedding | 30 | **REJECT** | Adds heavy npm/React runtime incompatible with stdlib-only design |
| External LLM API button inside HTML report | 20 | **REJECT** | Violates zero-network / offline CSP guarantee |

## 4. Final Implementation Shortlist

1. Create `forkpoint/present.py` with `render_pr_markdown`, `render_mermaid_diagrams`, `render_status_badge_svg`, `render_share_card_svg`, and CLI entrypoint.
2. Wire `--format markdown|mermaid|badge|card` into `forkpoint/audit.py` CLI and extend `forkpoint/demo.py` with `--markdown`, `--mermaid`, `--badge`, `--card`.
3. Upgrade `render_audit_html()` in `forkpoint/audit.py` with:
   - Collapsible File Tree Sidebar with per-file counts
   - Clickable SVG Language & Category Distribution Chart
   - Command Palette (`⌘K` / `Ctrl+K`) + keyboard shortcuts (`/`, `T`, `Esc`)
   - Dark / Light Theme toggle persisted in `localStorage` + `prefers-reduced-motion`
   - Persistent Finding Triage (`Open`, `Reviewed`, `Flagged`, `Muted`)
   - Click-to-focus SVG trace node inspector
   - Direct downloads for PR Markdown, Mermaid `stateDiagram-v2`, and CSV
4. Add unit & integration tests in `tests/test_present_and_dashboard.py`.
5. Generate real showcase artifacts & capture screenshots into `research/screenshots/`.
