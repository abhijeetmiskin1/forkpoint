# Forkpoint Regression Report

## Regression Prevention Added (`tests/test_qa_hardening.py`)

| Bug ID | Root Cause | Fix Location | Regression Test | Status |
|---|---|---|---|---|
| **BUG-001** (High Security) | Case-sensitive `</script` escaping in `_safe_text_embed()` allowed `</SCRIPT>` or `</ScRiPt>` breakout from inline JSON/script blocks | `forkpoint/audit.py` (`re.sub(r"</script", "<\\/script", text, flags=re.IGNORECASE)`) | `test_safe_text_embed_case_insensitive_script_breakout` | PASS |
| **BUG-002** (Medium Protocol) | `handle_message()` emitted error responses for JSON-RPC 2.0 notifications lacking `id` and crashed/mis-handled non-dict payloads | `forkpoint/mcp_server.py` (return `None` for notifications; `-32600` for non-dict) | `test_mcp_notifications_are_silent_and_non_dict_rejected` | PASS |
| **BUG-003** (Medium UI/JS) | Unsanitized repository names containing `'` broke inline HTML `onclick="downloadBlob(...)"` JS syntax | `forkpoint/audit.py` (`safe_file_prefix = re.sub(r"[^A-Za-z0-9._-]+", "-", raw_repo).strip("-") or "forkpoint"`) | `test_download_blob_sanitizes_repo_name_quotes` | PASS |
| **UI-DOM-001** | Interactive dashboard JS (`toggleTheme`, `updateTriageCounts`, `renderDiffSummary`, `escHtml`) lacked automated JS engine execution | `tests/test_qa_hardening.py` (macOS JavaScriptCore execution) | `test_dashboard_js_executes_cleanly_in_jsc` | PASS |

## Full Regression Sweep
- All 143 pre-existing tests (`test_present_and_dashboard.py`, `test_baseline_and_health.py`, and core engine suites) + 9 hardening/polyglot witness tests + 4 isolated bonus sourcing tests = **156/156 PASS**.
- Directive 06 invariants preserved: **29/29 PASS** (`0 mismatches`).
- CSP header preserved: `default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'`.
