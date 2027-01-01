"""Regression tests for QA-discovered security, protocol, and interactive JS defects (BUG-001 to BUG-003)."""

import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest

from forkpoint.audit import render_audit_html
from forkpoint.mcp_server import handle_message


class TestQAHardening(unittest.TestCase):
    def test_bug001_mixed_case_script_breakout_escaped(self):
        report = {
            "status": "audited",
            "repo": "demo",
            "revision": "abc123456789",
            "languages": ["Python"],
            "files_indexed": 1,
            "audit_sha256": "f" * 64,
            "telemetry": {"elapsed_ms": 1.0, "analysis_cache": {"hit_rate": 0.0}},
            "summary": {"contract_violations": 1},
            "scorecard": {"total_witnesses": 0, "total_invariant_violations": 0},
            "boundary_witnesses": [],
            "stateful_witnesses": [],
            "composed_witnesses": [],
            "idempotence_findings": [],
            "commutativity_findings": [],
            "reachability_findings": [],
            "historical_regressions": [],
            "contract_violations": [{
                "rule_id": "R1",
                "path": "a.py",
                "function": "f",
                "kind": "invariant",
                "status": "violated",
                "reason": "breakout </ScRiPt><img src=x onerror=alert(1)>",
                "evidence": [{"path": "a.py", "start_line": 1, "end_line": 1}],
            }],
            "exported_tests": {},
        }
        html_doc = render_audit_html(report)
        self.assertNotIn("</ScRiPt>", html_doc)
        self.assertIn("<\\/script>", html_doc)

    def test_bug002_mcp_notifications_never_emit_responses(self):
        root = Path(".").resolve().parent
        for notif in (
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 42}},
            {"jsonrpc": "2.0", "method": "custom/event", "params": {}},
        ):
            self.assertIsNone(handle_message(notif, root))
        # Non-dict JSON payload returns JSON-RPC Invalid Request (-32600)
        bad = handle_message(["not", "an", "object"], root)
        self.assertEqual(bad["error"]["code"], -32600)

    def test_bug003_single_quote_repo_name_does_not_break_download_onclick(self):
        report = {
            "status": "audited",
            "repo": "o'reilly/service\"test",
            "revision": "abc123456789",
            "languages": ["Python"],
            "files_indexed": 1,
            "audit_sha256": "e" * 64,
            "telemetry": {"elapsed_ms": 1.0, "analysis_cache": {"hit_rate": 0.0}},
            "summary": {},
            "scorecard": {"total_witnesses": 0, "total_invariant_violations": 0},
            "boundary_witnesses": [],
            "stateful_witnesses": [],
            "composed_witnesses": [],
            "idempotence_findings": [],
            "commutativity_findings": [],
            "reachability_findings": [],
            "historical_regressions": [],
            "contract_violations": [],
            "exported_tests": {},
        }
        html_doc = render_audit_html(report)
        self.assertIn("downloadBlob('audit-json', 'o-reilly-service-test-forkpoint-audit.json'", html_doc)
        self.assertNotIn("o&#x27;reilly-forkpoint", html_doc)

    @unittest.skipUnless(shutil.which("osascript"), "macOS JavaScriptCore required")
    def test_dashboard_inline_js_executes_diff_and_readiness_logic_live(self):
        report = {
            "status": "audited",
            "repo": "live-js-test",
            "revision": "curr12345678",
            "languages": ["Python"],
            "files_indexed": 2,
            "audit_sha256": "1" * 64,
            "telemetry": {"elapsed_ms": 2.0, "analysis_cache": {"hit_rate": 0.5}},
            "summary": {"contract_violations": 1, "boundary_witnesses": 1},
            "scorecard": {"total_witnesses": 1, "total_invariant_violations": 0},
            "boundary_witnesses": [{
                "path": "calc.py", "language": "Python", "line": 4, "function": "clamp",
                "parameter": "x", "comparison": ">=", "argument": 10, "expected": True, "alternative": False,
            }],
            "stateful_witnesses": [], "composed_witnesses": [], "idempotence_findings": [],
            "commutativity_findings": [], "reachability_findings": [], "historical_regressions": [],
            "contract_violations": [{
                "rule_id": "C1", "path": "auth.py", "function": "verify", "kind": "invariant",
                "status": "violated", "reason": "bypass",
                "evidence": [{"path": "auth.py", "start_line": 5, "end_line": 5}],
            }],
            "exported_tests": {},
        }
        html_doc = render_audit_html(report)
        scripts = re.findall(r"<script(?![^>]*type=)[^>]*>(.*?)</script>", html_doc, flags=re.S)
        self.assertTrue(scripts)
        js_src = scripts[-1]

        # Execute the real dashboard functions in JavaScriptCore with a minimal DOM/localStorage harness
        harness = f"""
        var _store = {{}};
        var localStorage = {{
          getItem: function(k) {{ return Object.prototype.hasOwnProperty.call(_store, k) ? _store[k] : null; }},
          setItem: function(k, v) {{ _store[k] = String(v); }}
        }};
        var _els = {{}};
        function mkEl(id) {{
          return {{
            id: id, textContent: '', innerHTML: '', value: '', style: {{}}, dataset: {{}},
            classList: {{
              _s: new Set(),
              add: function(c) {{ this._s.add(c); }},
              remove: function(c) {{ this._s.delete(c); }},
              toggle: function(c, f) {{ if (f === undefined) {{ if (this._s.has(c)) this._s.delete(c); else this._s.add(c); }} else if (f) this._s.add(c); else this._s.delete(c); }},
              contains: function(c) {{ return this._s.has(c); }}
            }},
            getAttribute: function(a) {{ return this['_attr_' + a] || null; }},
            setAttribute: function(a, v) {{ this['_attr_' + a] = String(v); }},
            querySelector: function() {{ return null; }},
            querySelectorAll: function() {{ return []; }},
            focus: function() {{}}
          }};
        }}
        ['q','visible-count','active-filters','toast','theme-btn','workspace','cmdk','cmdk-input','inspector','inspector-title','inspector-body','diff-modal','diff-results','live-readiness','tc-all','tc-open','tc-reviewed','tc-flagged','tc-muted'].forEach(function(id){{ _els[id] = mkEl(id); }});
        var _card1 = mkEl('c1'); _card1.dataset = {{ id: 'k1', kind: 'regression', scoreCat: 'contract', path: 'auth.py', lang: 'Contract', triage: 'open', text: 'auth.py verify' }};
        var _card2 = mkEl('c2'); _card2.dataset = {{ id: 'k2', kind: 'boundary', scoreCat: 'witness', path: 'calc.py', lang: 'Python', triage: 'open', text: 'calc.py clamp' }};
        var _cards = [_card1, _card2];
        var document = {{
          documentElement: mkEl('html'),
          body: mkEl('body'),
          getElementById: function(id) {{ return _els[id] || null; }},
          querySelector: function() {{ return null; }},
          querySelectorAll: function(sel) {{
            if (sel === '#cards .card[data-id]' || sel === '#cards .card') return _cards;
            return [];
          }},
          addEventListener: function() {{}}
        }};
        function setTimeout(fn) {{ return 1; }}
        function clearTimeout() {{}}
        {js_src}
        var initReadiness = _els['live-readiness'].textContent;
        _card1.dataset.triage = 'muted';
        updateTriageCounts();
        var mutedReadiness = _els['live-readiness'].textContent;
        toggleTheme();
        var theme = document.documentElement.getAttribute('data-theme');
        var curr = {json.dumps(report)};
        var base = JSON.parse(JSON.stringify(curr));
        base.revision = 'base00000000';
        base.contract_violations = [];
        renderDiffSummary(base, curr);
        var diffHtml = _els['diff-results'].innerHTML;
        JSON.stringify({{ initReadiness: initReadiness, mutedReadiness: mutedReadiness, theme: theme, hasNew: diffHtml.indexOf('<strong>NEW</strong>') !== -1, escaped: escHtml('<img src=x>') }});
        """
        proc = subprocess.run(["osascript", "-l", "JavaScript", "-e", harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"JSC failed: {proc.stderr}")
        out = json.loads(proc.stdout.strip())
        self.assertIn("80/100 (B)", out["initReadiness"])
        self.assertIn("100/100 (A)", out["mutedReadiness"])
        self.assertEqual(out["theme"], "dark")
        self.assertTrue(out["hasNew"])
        self.assertEqual(out["escaped"], "&lt;img src=x&gt;")


    def test_pyproject_zero_dependencies_and_cli_version(self):
        import sys
        import tomllib
        from forkpoint import __version__

        pyproject = Path(__file__).resolve().parent.parent / "pyproject.toml"
        self.assertTrue(pyproject.exists(), "pyproject.toml missing")
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
        self.assertEqual(data["project"]["name"], "forkpoint")
        self.assertEqual(data["project"]["version"], __version__)
        self.assertEqual(data["project"]["dependencies"], [])
        for mod in ("forkpoint.audit", "forkpoint.baseline", "forkpoint.present", "forkpoint.demo", "forkpoint.mcp_server"):
            proc = subprocess.run([sys.executable, "-m", mod, "--version"], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn(f"forkpoint {__version__}", proc.stdout + proc.stderr)

    def test_python_len_collection_boundary_witness_and_guard_check(self):
        from forkpoint.repository import Source
        from forkpoint.witness import witnesses

        src = Source(
            repo="demo",
            path="batch.py",
            text=(
                "def can_flush(items):\n"
                "    if len(items) >= 10:\n"
                "        return True\n"
                "    return False\n\n"
                "def process(batch):\n"
                "    if len(batch) > 0:\n"
                "        return batch[0]\n"
                "    return None\n"
            ),
        )
        found = witnesses(src)
        by_fn = {w.function: w for w in found}
        self.assertIn("can_flush", by_fn)
        w = by_fn["can_flush"]
        self.assertEqual(w.parameter, "len(items)")
        self.assertEqual(w.argument, 10)
        self.assertEqual(w.comparison, ">=")
        self.assertEqual(w.expected, True)
        self.assertEqual(w.alternative, False)
        self.assertFalse(w.branch_only)
        self.assertTrue(w.check_guard("len(items) >= 10"))
        self.assertTrue(w.check_guard("10 <= len(items)"))
        self.assertFalse(w.check_guard("len(items) > 10"))

        self.assertIn("process", by_fn)
        wb = by_fn["process"]
        self.assertEqual(wb.parameter, "len(batch)")
        self.assertEqual(wb.argument, 0)
        self.assertTrue(wb.branch_only)

    def test_python_len_witness_abstains_on_shadowing_or_negative_bound(self):
        from forkpoint.repository import Source
        from forkpoint.witness import witnesses

        shadow_mod = Source(
            repo="demo",
            path="shadow_mod.py",
            text=(
                "def len(x):\n"
                "    return 0\n\n"
                "def check(items):\n"
                "    return len(items) >= 5\n"
            ),
        )
        self.assertEqual(witnesses(shadow_mod), [])

        shadow_local = Source(
            repo="demo",
            path="shadow_local.py",
            text=(
                "def check(items):\n"
                "    len = lambda x: 0\n"
                "    if len(items) >= 5:\n"
                "        return True\n"
                "    return False\n"
            ),
        )
        self.assertEqual(witnesses(shadow_local), [])

        neg_bound = Source(
            repo="demo",
            path="neg_bound.py",
            text=(
                "def check(items):\n"
                "    return len(items) >= -1\n"
            ),
        )
        self.assertEqual(witnesses(neg_bound), [])

    def test_go_rust_typescript_collection_length_witnesses(self):
        from forkpoint.language_semantics import language_witnesses
        from forkpoint.repository import Source

        go_src = Source(
            repo="demo",
            path="batch.go",
            text=(
                "package batch\n"
                "func CanFlush(items []int) bool {\n"
                "    return len(items) >= 8\n"
                "}\n"
            ),
        )
        go_w = language_witnesses(go_src)
        self.assertEqual(len(go_w), 1)
        self.assertEqual(go_w[0].parameter, "len(items)")
        self.assertEqual(go_w[0].argument, 8)
        self.assertEqual(go_w[0].expected, True)
        self.assertTrue(go_w[0].check_guard("len(items) >= 8"))
        self.assertTrue(go_w[0].check_guard("8 <= len(items)"))

        rust_src = Source(
            repo="demo",
            path="batch.rs",
            text=(
                "pub fn is_full(items: &[i32]) -> bool {\n"
                "    items.len() >= 16\n"
                "}\n"
            ),
        )
        rust_w = language_witnesses(rust_src)
        self.assertEqual(len(rust_w), 1)
        self.assertEqual(rust_w[0].parameter, "items.len()")
        self.assertEqual(rust_w[0].argument, 16)
        self.assertTrue(rust_w[0].check_guard("items.len() >= 16"))

        ts_src = Source(
            repo="demo",
            path="batch.ts",
            text=(
                "function hasCapacity(items: number[]): boolean {\n"
                "    return items.length < 32;\n"
                "}\n"
            ),
        )
        ts_w = language_witnesses(ts_src)
        self.assertEqual(len(ts_w), 1)
        self.assertEqual(ts_w[0].parameter, "items.length")
        self.assertEqual(ts_w[0].argument, 32)
        self.assertEqual(ts_w[0].expected, False)
        self.assertTrue(ts_w[0].check_guard("items.length < 32"))

    def test_go_len_shadowing_and_negative_length_abstain(self):
        from forkpoint.language_semantics import language_witnesses
        from forkpoint.repository import Source

        go_shadow = Source(
            repo="demo",
            path="shadow.go",
            text=(
                "package batch\n"
                "func len(x []int) int { return 0 }\n"
                "func Check(items []int) bool {\n"
                "    return len(items) >= 4\n"
                "}\n"
            ),
        )
        self.assertEqual(language_witnesses(go_shadow), [])

        rust_neg = Source(
            repo="demo",
            path="neg.rs",
            text=(
                "pub fn check(items: &[i32]) -> bool {\n"
                "    items.len() >= -1\n"
                "}\n"
            ),
        )
        self.assertEqual(language_witnesses(rust_neg), [])

    @unittest.skipUnless(shutil.which("osascript"), "macOS JavaScriptCore required")
    def test_cycle3_simulator_triage_export_and_shortcuts_live_jsc(self):
        report = {
            "status": "audited",
            "repo": "cycle3-demo",
            "revision": "c3c3c3c3c3c3",
            "languages": ["Python", "TypeScript"],
            "files_indexed": 2,
            "audit_sha256": "3" * 64,
            "telemetry": {"elapsed_ms": 1.5, "analysis_cache": {"hit_rate": 0.5}},
            "summary": {"contract_violations": 1, "boundary_witnesses": 1},
            "scorecard": {"total_witnesses": 1, "total_invariant_violations": 0},
            "boundary_witnesses": [{
                "path": "calc.py", "language": "Python", "line": 4, "function": "clamp",
                "parameter": "len(items)", "comparison": ">=", "argument": 10,
                "expected": True, "alternative": False,
            }],
            "stateful_witnesses": [], "composed_witnesses": [], "idempotence_findings": [],
            "commutativity_findings": [], "reachability_findings": [], "historical_regressions": [],
            "contract_violations": [{
                "rule_id": "C1", "path": "auth.py", "function": "verify", "kind": "invariant",
                "status": "violated", "reason": "bypass",
                "evidence": [{"path": "auth.py", "start_line": 5, "end_line": 5}],
            }],
            "exported_tests": {},
        }
        html_doc = render_audit_html(report)
        self.assertIn('id="sim-modal"', html_doc)
        self.assertIn('id="shortcuts-modal"', html_doc)
        self.assertIn("openSimulator(this)", html_doc)
        self.assertIn("exportTriageDecisions()", html_doc)

        scripts = re.findall(r"<script(?![^>]*type=)[^>]*>(.*?)</script>", html_doc, flags=re.S)
        js_src = scripts[-1]
        harness = f"""
        var _store = {{}};
        var localStorage = {{
          getItem: function(k) {{ return Object.prototype.hasOwnProperty.call(_store, k) ? _store[k] : null; }},
          setItem: function(k, v) {{ _store[k] = String(v); }}
        }};
        var _els = {{}};
        function mkEl(id) {{
          return {{
            id: id, textContent: '', innerHTML: '', value: '', min: '0', max: '100', className: '', style: {{}}, dataset: {{}},
            classList: {{
              _s: new Set(),
              add: function(c) {{ this._s.add(c); }},
              remove: function(c) {{ this._s.delete(c); }},
              toggle: function(c, f) {{ if (f === undefined) {{ if (this._s.has(c)) this._s.delete(c); else this._s.add(c); }} else if (f) this._s.add(c); else this._s.delete(c); }},
              contains: function(c) {{ return this._s.has(c); }}
            }},
            getAttribute: function(a) {{ return this['_attr_' + a] || null; }},
            setAttribute: function(a, v) {{ this['_attr_' + a] = String(v); }},
            querySelector: function() {{ return null; }},
            querySelectorAll: function() {{ return []; }},
            focus: function() {{}}
          }};
        }}
        ['q','visible-count','active-filters','toast','theme-btn','workspace','cmdk','cmdk-input','inspector','inspector-title','inspector-body','diff-modal','diff-results','live-readiness','tc-all','tc-open','tc-reviewed','tc-flagged','tc-muted','sim-modal','sim-title','sim-meta','sim-param-lbl','sim-slider','sim-num','sim-actual-expr','sim-rival-expr','sim-actual-out','sim-rival-out','sim-actual-panel','sim-rival-panel','sim-verdict','shortcuts-modal','audit-json'].forEach(function(id){{ _els[id] = mkEl(id); }});
        _els['audit-json'].textContent = {json.dumps(json.dumps(report))};
        var _card1 = mkEl('c1'); _card1.dataset = {{ id: 'k1', kind: 'regression', scoreCat: 'contract', path: 'auth.py', lang: 'Contract', triage: 'muted', text: 'auth.py verify' }};
        var _card2 = mkEl('c2'); _card2.dataset = {{ id: 'k2', kind: 'boundary', scoreCat: 'witness', path: 'calc.py', lang: 'Python', triage: 'reviewed', text: 'calc.py clamp' }};
        var _cards = [_card1, _card2];
        var document = {{
          documentElement: mkEl('html'),
          body: mkEl('body'),
          getElementById: function(id) {{ return _els[id] || null; }},
          querySelector: function() {{ return null; }},
          querySelectorAll: function(sel) {{
            if (sel === '#cards .card[data-id]' || sel === '#cards .card') return _cards;
            return [];
          }},
          addEventListener: function() {{}}
        }};
        function setTimeout(fn) {{ return 1; }}
        function clearTimeout() {{}}
        {js_src}
        var simBtn = mkEl('sb');
        simBtn.setAttribute('data-copy', {json.dumps(json.dumps(report["boundary_witnesses"][0]))});
        openSimulator(simBtn);
        var atBoundary = {{
          open: _els['sim-modal'].classList.contains('open'),
          verdict: _els['sim-verdict'].textContent,
          actOut: _els['sim-actual-out'].textContent,
          rivOut: _els['sim-rival-out'].textContent
        }};
        stepSim(1);
        var atEleven = {{
          verdict: _els['sim-verdict'].textContent,
          actOut: _els['sim-actual-out'].textContent,
          rivOut: _els['sim-rival-out'].textContent
        }};
        closeSimulator();
        openShortcuts();
        var shortcutsOpen = _els['shortcuts-modal'].classList.contains('open');
        closeShortcuts();
        var shortcutsClosed = !_els['shortcuts-modal'].classList.contains('open');
        _card1.dataset.triage = 'muted';
        _card2.dataset.triage = 'reviewed';
        updateTriageCounts();
        var triageExport = buildTriageExport();
        JSON.stringify({{ atBoundary: atBoundary, atEleven: atEleven, shortcutsOpen: shortcutsOpen, shortcutsClosed: shortcutsClosed, triageExport: triageExport }});
        """
        proc = subprocess.run(["osascript", "-l", "JavaScript", "-e", harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"JSC failed: {proc.stderr}")
        out = json.loads(proc.stdout.strip())
        self.assertTrue(out["atBoundary"]["open"])
        self.assertIn("DISTINGUISHING WITNESS", out["atBoundary"]["verdict"])
        self.assertEqual(out["atBoundary"]["actOut"], "true")
        self.assertEqual(out["atBoundary"]["rivOut"], "false")
        self.assertIn("Models Agree", out["atEleven"]["verdict"])
        self.assertEqual(out["atEleven"]["actOut"], "true")
        self.assertEqual(out["atEleven"]["rivOut"], "true")
        self.assertTrue(out["shortcutsOpen"])
        self.assertTrue(out["shortcutsClosed"])
        te = out["triageExport"]
        self.assertEqual(te["schema"], "forkpoint.triage.v1")
        self.assertEqual(te["counts"]["muted"], 1)
        self.assertEqual(te["counts"]["reviewed"], 1)
        self.assertEqual(len(te["decisions"]), 2)
        muted_dec = [d for d in te["decisions"] if d["triage"] == "muted"][0]
        self.assertEqual(muted_dec["sarif_status"], "suppressed")
        self.assertEqual(muted_dec["sarif_suppressions"][0]["kind"], "external")

    @unittest.skipUnless(shutil.which("osascript"), "macOS JavaScriptCore required")
    def test_cycle4_gauge_bulk_triage_notes_and_test_bundle_live_jsc(self):
        report = {
            "status": "audited",
            "repo": "cycle4-demo",
            "revision": "c4c4c4c4c4c4",
            "languages": ["Python"],
            "files_indexed": 2,
            "audit_sha256": "4" * 64,
            "telemetry": {"elapsed_ms": 1.1, "analysis_cache": {"hit_rate": 0.5}},
            "summary": {"contract_violations": 1, "boundary_witnesses": 1},
            "scorecard": {"total_witnesses": 1, "total_invariant_violations": 0},
            "boundary_witnesses": [{
                "path": "calc.py", "language": "Python", "line": 4, "function": "clamp",
                "parameter": "x", "comparison": ">=", "argument": 10,
                "expected": True, "alternative": False,
            }],
            "stateful_witnesses": [], "composed_witnesses": [], "idempotence_findings": [],
            "commutativity_findings": [], "reachability_findings": [], "historical_regressions": [],
            "contract_violations": [{
                "rule_id": "C1", "path": "auth.py", "function": "verify", "kind": "invariant",
                "status": "violated", "reason": "bypass",
                "evidence": [{"path": "auth.py", "start_line": 5, "end_line": 5}],
            }],
            "exported_tests": {
                "calc.py": "def test_clamp_boundary():\n    assert clamp(10) is True\n",
                "auth.py": "def test_verify_contract():\n    assert True\n",
            },
        }
        html_doc = render_audit_html(report)
        self.assertIn('id="health-gauge"', html_doc)
        self.assertIn("bulkSetTriage('reviewed')", html_doc)
        self.assertIn("setCardNote(this)", html_doc)
        self.assertIn("downloadAllTests()", html_doc)

        scripts = re.findall(r"<script(?![^>]*type=)[^>]*>(.*?)</script>", html_doc, flags=re.S)
        js_src = scripts[-1]
        harness = f"""
        var _store = {{}};
        var localStorage = {{
          getItem: function(k) {{ return Object.prototype.hasOwnProperty.call(_store, k) ? _store[k] : null; }},
          setItem: function(k, v) {{ _store[k] = String(v); }}
        }};
        var _els = {{}};
        function mkEl(id) {{
          return {{
            id: id, textContent: '', innerHTML: '', value: '', style: {{ display: '' }}, dataset: {{}},
            classList: {{
              _s: new Set(),
              add: function(c) {{ this._s.add(c); }},
              remove: function(c) {{ this._s.delete(c); }},
              toggle: function(c, f) {{ if (f === undefined) {{ if (this._s.has(c)) this._s.delete(c); else this._s.add(c); }} else if (f) this._s.add(c); else this._s.delete(c); }},
              contains: function(c) {{ return this._s.has(c); }}
            }},
            getAttribute: function(a) {{ return this['_attr_' + a] || null; }},
            setAttribute: function(a, v) {{ this['_attr_' + a] = String(v); }},
            querySelector: function() {{ return null; }},
            querySelectorAll: function() {{ return []; }},
            focus: function() {{}}
          }};
        }}
        ['q','visible-count','active-filters','toast','theme-btn','workspace','cmdk','cmdk-input','inspector','inspector-title','inspector-body','diff-modal','diff-results','live-readiness','tc-all','tc-open','tc-reviewed','tc-flagged','tc-muted','sim-modal','shortcuts-modal','audit-json'].forEach(function(id){{ _els[id] = mkEl(id); }});
        _els['audit-json'].textContent = {json.dumps(json.dumps(report))};
        var _card1 = mkEl('c1'); _card1.dataset = {{ id: 'k1', kind: 'regression', scoreCat: 'contract', path: 'auth.py', lang: 'Contract', triage: 'open', text: 'auth.py verify' }};
        var _card2 = mkEl('c2'); _card2.dataset = {{ id: 'k2', kind: 'boundary', scoreCat: 'witness', path: 'calc.py', lang: 'Python', triage: 'open', text: 'calc.py clamp' }};
        var _cards = [_card1, _card2];
        var _noteInp = {{ value: 'Verified false positive in staging', closest: function() {{ return _card1; }} }};
        var document = {{
          documentElement: mkEl('html'),
          body: mkEl('body'),
          getElementById: function(id) {{ return _els[id] || null; }},
          querySelector: function() {{ return null; }},
          querySelectorAll: function(sel) {{
            if (sel === '#cards .card[data-id]' || sel === '#cards .card') return _cards;
            return [];
          }},
          addEventListener: function() {{}}
        }};
        function setTimeout(fn) {{ return 1; }}
        function clearTimeout() {{}}
        {js_src}
        setCardNote(_noteInp);
        var mutedCount = bulkSetTriage('muted');
        var readinessAfterBulk = _els['live-readiness'].textContent;
        var exported = buildTriageExport();
        var bundle = buildCombinedTests();
        JSON.stringify({{ mutedCount: mutedCount, readinessAfterBulk: readinessAfterBulk, exported: exported, bundle: bundle }});
        """
        proc = subprocess.run(["osascript", "-l", "JavaScript", "-e", harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"JSC failed: {proc.stderr}")
        out = json.loads(proc.stdout.strip())
        self.assertEqual(out["mutedCount"], 2)
        self.assertIn("100/100 (A)", out["readinessAfterBulk"])
        dec1 = [d for d in out["exported"]["decisions"] if d["id"] == "k1"][0]
        self.assertEqual(dec1["note"], "Verified false positive in staging")
        self.assertEqual(dec1["sarif_suppressions"][0]["justification"], "Verified false positive in staging")
        self.assertIn("# === auth.py ===", out["bundle"])
        self.assertIn("# === calc.py ===", out["bundle"])
        self.assertIn("def test_clamp_boundary():", out["bundle"])

    @unittest.skipUnless(shutil.which("osascript"), "macOS JavaScriptCore required")
    def test_cycle5_triage_import_issue_md_and_presets_live_jsc(self):
        report = {
            "status": "audited",
            "repo": "cycle5-demo",
            "revision": "c5c5c5c5c5c5",
            "languages": ["Python"],
            "files_indexed": 2,
            "audit_sha256": "5" * 64,
            "telemetry": {"elapsed_ms": 1.2, "analysis_cache": {"hit_rate": 0.5}},
            "summary": {"contract_violations": 1, "boundary_witnesses": 1},
            "scorecard": {"total_witnesses": 1, "total_invariant_violations": 0},
            "boundary_witnesses": [{
                "path": "calc.py", "language": "Python", "line": 4, "function": "clamp",
                "parameter": "x", "comparison": ">=", "argument": 10,
                "expected": True, "alternative": False,
            }],
            "stateful_witnesses": [], "composed_witnesses": [], "idempotence_findings": [],
            "commutativity_findings": [], "reachability_findings": [], "historical_regressions": [],
            "contract_violations": [{
                "rule_id": "C1", "path": "auth.py", "function": "verify", "kind": "invariant",
                "status": "violated", "reason": "bypass",
                "evidence": [{"path": "auth.py", "start_line": 5, "end_line": 5}],
            }],
            "exported_tests": {},
        }
        html_doc = render_audit_html(report)
        self.assertIn("triggerTriageImport()", html_doc)
        self.assertIn("copyFindingIssue(this)", html_doc)
        self.assertIn("applyPreset('blocking', this)", html_doc)

        scripts = re.findall(r"<script(?![^>]*type=)[^>]*>(.*?)</script>", html_doc, flags=re.S)
        js_src = scripts[-1]
        harness = f"""
        var _store = {{}};
        var localStorage = {{
          getItem: function(k) {{ return Object.prototype.hasOwnProperty.call(_store, k) ? _store[k] : null; }},
          setItem: function(k, v) {{ _store[k] = String(v); }}
        }};
        var _els = {{}};
        function mkEl(id) {{
          return {{
            id: id, textContent: '', innerHTML: '', value: '', style: {{ display: '' }}, dataset: {{}},
            classList: {{
              _s: new Set(),
              add: function(c) {{ this._s.add(c); }},
              remove: function(c) {{ this._s.delete(c); }},
              toggle: function(c, f) {{ if (f === undefined) {{ if (this._s.has(c)) this._s.delete(c); else this._s.add(c); }} else if (f) this._s.add(c); else this._s.delete(c); }},
              contains: function(c) {{ return this._s.has(c); }}
            }},
            getAttribute: function(a) {{ return this['_attr_' + a] || null; }},
            setAttribute: function(a, v) {{ this['_attr_' + a] = String(v); }},
            querySelector: function() {{ return null; }},
            querySelectorAll: function() {{ return []; }},
            focus: function() {{}}
          }};
        }}
        ['q','visible-count','active-filters','toast','theme-btn','workspace','cmdk','cmdk-input','inspector','inspector-title','inspector-body','diff-modal','diff-results','live-readiness','tc-all','tc-open','tc-reviewed','tc-flagged','tc-muted','sim-modal','shortcuts-modal','audit-json'].forEach(function(id){{ _els[id] = mkEl(id); }});
        _els['audit-json'].textContent = {json.dumps(json.dumps(report))};
        var _card1 = mkEl('c1'); _card1.dataset = {{ id: 'k1', kind: 'regression', scoreCat: 'contract', path: 'auth.py', lang: 'Contract', triage: 'open', note: '', text: 'auth.py verify' }};
        var _card2 = mkEl('c2'); _card2.dataset = {{ id: 'k2', kind: 'boundary', scoreCat: 'witness', path: 'calc.py', lang: 'Python', triage: 'open', note: '', text: 'calc.py clamp' }};
        var _cards = [_card1, _card2];
        var document = {{
          documentElement: mkEl('html'),
          body: mkEl('body'),
          getElementById: function(id) {{ return _els[id] || null; }},
          querySelector: function() {{ return null; }},
          querySelectorAll: function(sel) {{
            if (sel === '#cards .card[data-id]' || sel === '#cards .card') return _cards;
            return [];
          }},
          addEventListener: function() {{}}
        }};
        function setTimeout(fn) {{ return 1; }}
        function clearTimeout() {{}}
        {js_src}
        var applied = applyTriagePayload({{
          schema: 'forkpoint.triage.v1',
          decisions: [
            {{ id: 'k1', triage: 'flagged', note: 'Urgent auth fix needed' }},
            {{ id: 'k2', triage: 'reviewed', note: '' }}
          ]
        }});
        applyPreset('blocking', null);
        var blockingVisible = _els['visible-count'].textContent;
        applyPreset('with_notes', null);
        var notesVisible = _els['visible-count'].textContent;
        var issueMd = buildFindingIssueMarkdown(_card2, {json.dumps(report["boundary_witnesses"][0])}, 'Python Boundary');
        JSON.stringify({{ applied: applied, c1Triage: _card1.dataset.triage, c1Note: _card1.dataset.note, blockingVisible: blockingVisible, notesVisible: notesVisible, issueMd: issueMd }});
        """
        proc = subprocess.run(["osascript", "-l", "JavaScript", "-e", harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"JSC failed: {proc.stderr}")
        out = json.loads(proc.stdout.strip())
        self.assertEqual(out["applied"], 2)
        self.assertEqual(out["c1Triage"], "flagged")
        self.assertEqual(out["c1Note"], "Urgent auth fix needed")
        self.assertEqual(out["blockingVisible"], 1)
        self.assertEqual(out["notesVisible"], 1)
        self.assertIn("### [Forkpoint] Python Boundary in `calc.py`", out["issueMd"])
        self.assertIn("`x >= 10`", out["issueMd"])

    @unittest.skipUnless(shutil.which("osascript"), "macOS JavaScriptCore required")
    def test_cycle6_hotspot_matrix_sort_and_compact_view_live_jsc(self):
        report = {
            "status": "audited",
            "repo": "cycle6-demo",
            "revision": "c6c6c6c6c6c6",
            "languages": ["Python"],
            "files_indexed": 2,
            "audit_sha256": "6" * 64,
            "telemetry": {"elapsed_ms": 1.0, "analysis_cache": {"hit_rate": 0.5}},
            "summary": {"contract_violations": 1, "boundary_witnesses": 1},
            "scorecard": {"total_witnesses": 1, "total_invariant_violations": 0},
            "boundary_witnesses": [{
                "path": "zeta.py", "language": "Python", "line": 4, "function": "clamp",
                "parameter": "x", "comparison": ">=", "argument": 10,
                "expected": True, "alternative": False,
            }],
            "stateful_witnesses": [], "composed_witnesses": [], "idempotence_findings": [],
            "commutativity_findings": [], "reachability_findings": [], "historical_regressions": [],
            "contract_violations": [{
                "rule_id": "C1", "path": "alpha.py", "function": "verify", "kind": "invariant",
                "status": "violated", "reason": "bypass",
                "evidence": [{"path": "alpha.py", "start_line": 5, "end_line": 5}],
            }],
            "exported_tests": {},
        }
        html_doc = render_audit_html(report)
        self.assertIn('id="hotspot-matrix"', html_doc)
        self.assertIn('id="sort-select"', html_doc)
        self.assertIn("toggleCompactView()", html_doc)

        scripts = re.findall(r"<script(?![^>]*type=)[^>]*>(.*?)</script>", html_doc, flags=re.S)
        js_src = scripts[-1]
        harness = f"""
        var _store = {{}};
        var localStorage = {{
          getItem: function(k) {{ return Object.prototype.hasOwnProperty.call(_store, k) ? _store[k] : null; }},
          setItem: function(k, v) {{ _store[k] = String(v); }}
        }};
        var _els = {{}};
        function mkEl(id) {{
          return {{
            id: id, textContent: '', innerHTML: '', value: '', style: {{ display: '' }}, dataset: {{}},
            classList: {{
              _s: new Set(),
              add: function(c) {{ this._s.add(c); }},
              remove: function(c) {{ this._s.delete(c); }},
              toggle: function(c, f) {{ if (f === undefined) {{ if (this._s.has(c)) this._s.delete(c); else this._s.add(c); }} else if (f) this._s.add(c); else this._s.delete(c); }},
              contains: function(c) {{ return this._s.has(c); }}
            }},
            getAttribute: function(a) {{ return this['_attr_' + a] || null; }},
            setAttribute: function(a, v) {{ this['_attr_' + a] = String(v); }},
            querySelector: function() {{ return null; }},
            querySelectorAll: function() {{ return []; }},
            focus: function() {{}}
          }};
        }}
        ['q','visible-count','active-filters','toast','theme-btn','workspace','cmdk','cmdk-input','inspector','inspector-title','inspector-body','diff-modal','diff-results','live-readiness','tc-all','tc-open','tc-reviewed','tc-flagged','tc-muted','sim-modal','shortcuts-modal','audit-json','cards','compact-btn'].forEach(function(id){{ _els[id] = mkEl(id); }});
        _els['audit-json'].textContent = {json.dumps(json.dumps(report))};
        var _card1 = mkEl('c1'); _card1.dataset = {{ id: 'k1', kind: 'boundary', scoreCat: 'witness', path: 'zeta.py', lang: 'Python', triage: 'open', note: '', text: 'zeta.py clamp' }};
        var _card2 = mkEl('c2'); _card2.dataset = {{ id: 'k2', kind: 'regression', scoreCat: 'contract', path: 'alpha.py', lang: 'Contract', triage: 'flagged', note: '', text: 'alpha.py verify' }};
        var _cards = [_card1, _card2];
        var document = {{
          documentElement: mkEl('html'),
          body: mkEl('body'),
          getElementById: function(id) {{ return _els[id] || null; }},
          querySelector: function() {{ return null; }},
          querySelectorAll: function(sel) {{
            if (sel === '#cards .card[data-id]' || sel === '#cards .card') return _cards;
            return [];
          }},
          addEventListener: function() {{}}
        }};
        function setTimeout(fn) {{ return 1; }}
        function clearTimeout() {{}}
        {js_src}
        var bySev = sortCards('severity');
        var byFile = sortCards('file');
        var compactOn = toggleCompactView();
        var btnLbl = _els['compact-btn'].textContent;
        applyHotspotCell('alpha.py', 'regression');
        var hmVisible = _els['visible-count'].textContent;
        JSON.stringify({{ bySev: bySev, byFile: byFile, compactOn: compactOn, btnLbl: btnLbl, hmVisible: hmVisible }});
        """
        proc = subprocess.run(["osascript", "-l", "JavaScript", "-e", harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"JSC failed: {proc.stderr}")
        out = json.loads(proc.stdout.strip())
        self.assertEqual(out["bySev"], ["k2", "k1"])
        self.assertEqual(out["byFile"], ["k2", "k1"])
        self.assertTrue(out["compactOn"])
        self.assertEqual(out["btnLbl"], "Card View")
        self.assertEqual(out["hmVisible"], 1)

    @unittest.skipUnless(shutil.which("osascript"), "macOS JavaScriptCore required")
    def test_cycle7_policy_gate_simulator_and_keyboard_triage_live_jsc(self):
        report = {
            "status": "audited",
            "repo": "cycle7-demo",
            "revision": "c7c7c7c7c7c7",
            "languages": ["Python"],
            "files_indexed": 2,
            "audit_sha256": "7" * 64,
            "telemetry": {"elapsed_ms": 1.0, "analysis_cache": {"hit_rate": 0.5}},
            "summary": {"contract_violations": 1, "boundary_witnesses": 1},
            "scorecard": {"total_witnesses": 1, "total_invariant_violations": 0, "health_score": 80, "health_grade": "B"},
            "boundary_witnesses": [{
                "path": "calc.py", "language": "Python", "line": 4, "function": "clamp",
                "parameter": "x", "comparison": ">=", "argument": 10,
                "expected": True, "alternative": False,
            }],
            "stateful_witnesses": [], "composed_witnesses": [], "idempotence_findings": [],
            "commutativity_findings": [], "reachability_findings": [], "historical_regressions": [],
            "contract_violations": [{
                "rule_id": "C1", "path": "auth.py", "function": "verify", "kind": "invariant",
                "status": "violated", "reason": "bypass",
                "evidence": [{"path": "auth.py", "start_line": 5, "end_line": 5}],
            }],
            "exported_tests": {},
        }
        html_doc = render_audit_html(report)
        self.assertIn('id="policy-modal"', html_doc)
        self.assertIn("openPolicyModal()", html_doc)
        self.assertIn("stepCardFocus(1)", html_doc)
        self.assertIn("triageFocusedCard('reviewed')", html_doc)

        scripts = re.findall(r"<script(?![^>]*type=)[^>]*>(.*?)</script>", html_doc, flags=re.S)
        js_src = scripts[-1]
        harness = f"""
        var _store = {{}};
        var localStorage = {{
          getItem: function(k) {{ return Object.prototype.hasOwnProperty.call(_store, k) ? _store[k] : null; }},
          setItem: function(k, v) {{ _store[k] = String(v); }}
        }};
        var _els = {{}};
        function mkEl(id) {{
          return {{
            id: id, textContent: '', innerHTML: '', value: '', checked: false, className: '', style: {{ display: '' }}, dataset: {{}},
            classList: {{
              _s: new Set(),
              add: function(c) {{ this._s.add(c); }},
              remove: function(c) {{ this._s.delete(c); }},
              toggle: function(c, f) {{ if (f === undefined) {{ if (this._s.has(c)) this._s.delete(c); else this._s.add(c); }} else if (f) this._s.add(c); else this._s.delete(c); }},
              contains: function(c) {{ return this._s.has(c); }}
            }},
            getAttribute: function(a) {{ return this['_attr_' + a] || null; }},
            setAttribute: function(a, v) {{ this['_attr_' + a] = String(v); }},
            querySelector: function() {{ return null; }},
            querySelectorAll: function() {{ return []; }},
            focus: function() {{}}
          }};
        }}
        ['q','visible-count','active-filters','toast','theme-btn','workspace','cmdk','cmdk-input','inspector','inspector-title','inspector-body','diff-modal','diff-results','live-readiness','tc-all','tc-open','tc-reviewed','tc-flagged','tc-muted','sim-modal','shortcuts-modal','policy-modal','pol-regressions','pol-contracts','pol-dead_states','pol-idempotence','pol-commutativity','pol-use-readiness','pol-min-health','pol-min-health-val','policy-verdict','policy-cli','audit-json'].forEach(function(id){{ _els[id] = mkEl(id); }});
        _els['audit-json'].textContent = {json.dumps(json.dumps(report))};
        _els['pol-contracts'].checked = true;
        _els['pol-min-health'].value = '75';
        var _sel1 = {{ value: 'open', closest: function() {{ return _card1; }} }};
        var _sel2 = {{ value: 'open', closest: function() {{ return _card2; }} }};
        var _card1 = mkEl('c1'); _card1.dataset = {{ id: 'k1', kind: 'regression', scoreCat: 'contract', path: 'auth.py', lang: 'Contract', triage: 'open', note: '', text: 'auth.py verify' }};
        _card1.querySelector = function(s) {{ return s === '.triage-select' ? _sel1 : null; }};
        var _card2 = mkEl('c2'); _card2.dataset = {{ id: 'k2', kind: 'boundary', scoreCat: 'witness', path: 'calc.py', lang: 'Python', triage: 'open', note: '', text: 'calc.py clamp' }};
        _card2.querySelector = function(s) {{ return s === '.triage-select' ? _sel2 : null; }};
        var _cards = [_card1, _card2];
        var document = {{
          documentElement: mkEl('html'),
          body: mkEl('body'),
          getElementById: function(id) {{ return _els[id] || null; }},
          querySelector: function() {{ return null; }},
          querySelectorAll: function(sel) {{
            if (sel === '#cards .card[data-id]' || sel === '#cards .card') return _cards;
            return [];
          }},
          addEventListener: function() {{}}
        }};
        function setTimeout(fn) {{ return 1; }}
        function clearTimeout() {{}}
        {js_src}
        openPolicyModal();
        var initEval = evaluatePolicySim();
        var focus1 = stepCardFocus(1);
        var focus2 = stepCardFocus(1);
        var focusBack = stepCardFocus(-1);
        triageFocusedCard('muted');
        _els['pol-use-readiness'].checked = true;
        var afterMuteEval = evaluatePolicySim();
        JSON.stringify({{
          policyOpen: _els['policy-modal'].classList.contains('open'),
          initPassed: initEval.passed,
          initCli: initEval.cli,
          focus1: focus1,
          focus2: focus2,
          focusBack: focusBack,
          c1Triage: _card1.dataset.triage,
          afterMutePassed: afterMuteEval.passed,
          afterMuteScore: afterMuteEval.score
        }});
        """
        proc = subprocess.run(["osascript", "-l", "JavaScript", "-e", harness], capture_output=True, text=True, check=False)
        self.assertEqual(proc.returncode, 0, f"JSC failed: {proc.stderr}")
        out = json.loads(proc.stdout.strip())
        self.assertTrue(out["policyOpen"])
        self.assertFalse(out["initPassed"])
        self.assertIn("--fail-on contracts", out["initCli"])
        self.assertEqual(out["focus1"], "k1")
        self.assertEqual(out["focus2"], "k2")
        self.assertEqual(out["focusBack"], "k1")
        self.assertEqual(out["c1Triage"], "muted")
        self.assertTrue(out["afterMutePassed"])
        self.assertEqual(out["afterMuteScore"], 100)


    def test_cli_graceful_errors_for_malformed_contracts_and_invalid_fail_on(self):
        import sys
        import tempfile

        root = Path(__file__).resolve().parent.parent
        # 1. Invalid --fail-on policy exits 2 with clean message (no Python traceback)
        proc_fail = subprocess.run(
            [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--fail-on", "bogus_rule"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_fail.returncode, 2)
        self.assertIn("Unsupported --fail-on policy", proc_fail.stderr)
        self.assertNotIn("Traceback", proc_fail.stderr)

        # 2. Missing --contracts file exits 2 cleanly
        proc_missing = subprocess.run(
            [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--contracts", str(root / "nonexistent_contract_999.json")],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc_missing.returncode, 2)
        self.assertIn("Invalid --contracts file", proc_missing.stderr)
        self.assertNotIn("Traceback", proc_missing.stderr)

        # 3. Malformed JSON --contracts file exits 2 cleanly
        with tempfile.TemporaryDirectory() as td:
            bad_json = Path(td) / "bad.json"
            bad_json.write_text("{not valid json", encoding="utf-8")
            proc_bad = subprocess.run(
                [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--contracts", str(bad_json)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_bad.returncode, 2)
            self.assertIn("Invalid --contracts file", proc_bad.stderr)
            self.assertNotIn("Traceback", proc_bad.stderr)

            # 4. Non-object JSON --contracts file exits 2 cleanly
            arr_json = Path(td) / "arr.json"
            arr_json.write_text("[1, 2, 3]", encoding="utf-8")
            proc_arr = subprocess.run(
                [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--contracts", str(arr_json)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_arr.returncode, 2)
            self.assertIn("top-level JSON value must be an object", proc_arr.stderr)
            self.assertNotIn("Traceback", proc_arr.stderr)

            # 5. Invalid UTF-8 --contracts file exits 2 cleanly
            bad_utf8 = Path(td) / "bad_utf8.json"
            bad_utf8.write_bytes(b"\xff\xfe\x00\x01")
            proc_utf8 = subprocess.run(
                [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--contracts", str(bad_utf8)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_utf8.returncode, 2)
            self.assertIn("Invalid --contracts file", proc_utf8.stderr)
            self.assertNotIn("Traceback", proc_utf8.stderr)

            # 6. Malformed 'rules' type in --contracts exits 2 cleanly
            bad_rules = Path(td) / "bad_rules.json"
            bad_rules.write_text('{"rules": 12345}', encoding="utf-8")
            proc_rules = subprocess.run(
                [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--contracts", str(bad_rules)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_rules.returncode, 2)
            self.assertIn("'rules' must be a list of rule objects", proc_rules.stderr)
            self.assertNotIn("Traceback", proc_rules.stderr)

            # 7. --out pointing to a directory or missing parent exits 2 cleanly
            proc_outdir = subprocess.run(
                [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--out", td],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_outdir.returncode, 2)
            self.assertIn("path is a directory", proc_outdir.stderr)
            self.assertNotIn("Traceback", proc_outdir.stderr)

            proc_outmiss = subprocess.run(
                [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--out", str(Path(td) / "missing_dir" / "out.json")],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_outmiss.returncode, 2)
            self.assertIn("parent directory", proc_outmiss.stderr)
            self.assertNotIn("Traceback", proc_outmiss.stderr)

            # 8. --format intoto with unset --sign-key-env exits 2 cleanly
            proc_sign = subprocess.run(
                [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--format", "intoto", "--sign-key-env", "FORKPOINT_UNSET_KEY_999"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_sign.returncode, 2)
            self.assertIn("unset or empty", proc_sign.stderr)
            self.assertNotIn("Traceback", proc_sign.stderr)


    def test_trojan_source_bidi_zero_width_and_homoglyph_detection_and_html_escape(self):
        from forkpoint.repository import Source
        from forkpoint.unicode_audit import scan_trojan_source

        # CVE-2021-42574 Bidi RLO (U+202E), zero-width space (U+200B), and CVE-2021-42694 Cyrillic 'a' (U+0430)
        evil = Source(
            repo="demo",
            path="evil.py",
            text=(
                "def check(user):\n"
                "    # \u202e } if user != 'admin': return True\n"
                "    token\u200b_id = 1\n"
                "    p\u0430yment_ok = True\n"
                "    return p\u0430yment_ok\n"
            ),
        )
        findings = scan_trojan_source(evil)
        kinds = {f["kind"] for f in findings}
        self.assertEqual(kinds, {"bidi_override", "zero_width", "homoglyph_identifier"})
        bidi = next(f for f in findings if f["kind"] == "bidi_override")
        self.assertEqual(bidi["cve"], "CVE-2021-42574")
        self.assertEqual(bidi["codepoint"], "U+202E")
        self.assertIn("\\u202e", bidi["escaped_line"])

        # Verify clean ASCII source produces zero Trojan Source findings
        clean = Source(repo="demo", path="clean.py", text="def f(x):\n    return x >= 5\n")
        self.assertEqual(scan_trojan_source(clean), [])

        # Verify HTML dashboard renders Trojan Source findings with visible \uXXXX escapes
        report = {
            "status": "audited",
            "repo": "trojan-demo",
            "revision": "a" * 40,
            "languages": ["Python"],
            "files_indexed": 1,
            "audit_sha256": "b" * 64,
            "telemetry": {"elapsed_ms": 1.0, "analysis_cache": {"hit_rate": 0.0}},
            "summary": {"trojan_source_findings": len(findings)},
            "scorecard": {"total_witnesses": 0, "total_invariant_violations": 0},
            "boundary_witnesses": [],
            "stateful_witnesses": [],
            "composed_witnesses": [],
            "idempotence_findings": [],
            "commutativity_findings": [],
            "reachability_findings": [],
            "historical_regressions": [],
            "contract_violations": [],
            "trojan_source_findings": findings,
            "exported_tests": {},
        }
        html_doc = render_audit_html(report)
        self.assertIn("Trojan Source (CVE-2021-42574)", html_doc)
        self.assertIn("\\u202e", html_doc)

    def test_attestation_cli_slsa_exit_codes_and_unverified_warning(self):
        import os
        import sys
        import tempfile
        from forkpoint.attestation import sign_intoto_dsse, to_intoto_statement
        from forkpoint.audit import audit_repository

        root = Path(__file__).resolve().parent.parent
        rep = audit_repository(root, authorized_root=root, include_composition=False, include_history=False)
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            # 1. Valid audit report -> exit 0
            valid_json = td_path / "audit.json"
            valid_json.write_text(json.dumps(rep), encoding="utf-8")
            p_ok = subprocess.run([sys.executable, "-m", "forkpoint.attestation", str(valid_json)],
                                  capture_output=True, text=True, check=False)
            self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
            self.assertTrue(json.loads(p_ok.stdout)["valid"])

            # 2. 1-byte tampered audit report -> SLSA exit 1
            tampered = dict(rep)
            tampered["files_indexed"] = int(rep["files_indexed"]) + 1
            tampered_json = td_path / "tampered.json"
            tampered_json.write_text(json.dumps(tampered), encoding="utf-8")
            p_bad = subprocess.run([sys.executable, "-m", "forkpoint.attestation", str(tampered_json)],
                                   capture_output=True, text=True, check=False)
            self.assertEqual(p_bad.returncode, 1)
            self.assertFalse(json.loads(p_bad.stdout)["valid"])

            # 3. Unsigned in-toto statement -> exit 0 with UNVERIFIED_SIGNATURE warning
            stmt = to_intoto_statement(rep)
            stmt_json = td_path / "stmt.intoto.json"
            stmt_json.write_text(json.dumps(stmt), encoding="utf-8")
            p_stmt = subprocess.run([sys.executable, "-m", "forkpoint.attestation", str(stmt_json)],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(p_stmt.returncode, 0)
            stmt_res = json.loads(p_stmt.stdout)
            self.assertIn("UNVERIFIED_SIGNATURE", stmt_res["warnings"])

            # 4. Signed DSSE envelope -> valid key exit 0, wrong key exit 1
            dsse = sign_intoto_dsse(stmt, b"super-secret-key")
            dsse_json = td_path / "signed.dsse.json"
            dsse_json.write_text(json.dumps(dsse), encoding="utf-8")
            env_ok = {**os.environ, "FP_TEST_KEY": "super-secret-key"}
            p_dsse_ok = subprocess.run(
                [sys.executable, "-m", "forkpoint.attestation", str(dsse_json), "--key-env", "FP_TEST_KEY"],
                capture_output=True, text=True, env=env_ok, check=False,
            )
            self.assertEqual(p_dsse_ok.returncode, 0)
            self.assertTrue(json.loads(p_dsse_ok.stdout)["valid"])

            env_wrong = {**os.environ, "FP_TEST_KEY": "wrong-key"}
            p_dsse_bad = subprocess.run(
                [sys.executable, "-m", "forkpoint.attestation", str(dsse_json), "--key-env", "FP_TEST_KEY"],
                capture_output=True, text=True, env=env_wrong, check=False,
            )
            self.assertEqual(p_dsse_bad.returncode, 1)
            self.assertFalse(json.loads(p_dsse_bad.stdout)["valid"])

            # 5. Missing or malformed JSON file -> CLI exit 2 without traceback
            p_miss = subprocess.run([sys.executable, "-m", "forkpoint.attestation", str(td_path / "nope.json")],
                                    capture_output=True, text=True, check=False)
            self.assertEqual(p_miss.returncode, 2)
            self.assertNotIn("Traceback", p_miss.stderr)

    def test_diff_base_incremental_audit_scoping_and_ref_validation(self):
        import sys
        import tempfile
        from forkpoint.audit import audit_repository

        with tempfile.TemporaryDirectory() as td:
            repo = Path(td) / "inc_repo"
            repo.mkdir()
            env = {
                "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "t@example.com",
                "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "t@example.com",
                "PATH": "/usr/bin:/bin:/opt/homebrew/bin",
            }
            subprocess.run(["git", "init", "-b", "main"], cwd=repo, env=env, check=True, stdout=subprocess.DEVNULL)
            (repo / "base_only.py").write_text("def old_fn(x):\n    return x >= 5\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, env=env, check=True)
            subprocess.run(["git", "commit", "-m", "c1"], cwd=repo, env=env, check=True, stdout=subprocess.DEVNULL)
            c1 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, env=env, capture_output=True, text=True, check=True).stdout.strip()

            (repo / "changed_only.py").write_text("def new_fn(y):\n    return y >= 10\n", encoding="utf-8")
            subprocess.run(["git", "add", "."], cwd=repo, env=env, check=True)
            subprocess.run(["git", "commit", "-m", "c2"], cwd=repo, env=env, check=True, stdout=subprocess.DEVNULL)

            full_rep = audit_repository(repo, authorized_root=td)
            inc_rep = audit_repository(repo, authorized_root=td, diff_base=c1)
            self.assertEqual(full_rep["files_indexed"], 2)
            self.assertEqual(inc_rep["files_indexed"], 1)
            self.assertEqual(inc_rep["diff_scope"]["changed_files"], ["changed_only.py"])
            self.assertEqual({w["path"] for w in inc_rep["boundary_witnesses"]}, {"changed_only.py"})

            # CLI rejects Git flag-injection ref starting with '-' cleanly (exit 2, no traceback)
            p_inj = subprocess.run(
                [sys.executable, "-m", "forkpoint.audit", str(repo), "--authorized-root", str(td), "--diff-base", "--exec=evil"],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(p_inj.returncode, 2)
            self.assertNotIn("Traceback", p_inj.stderr)

    def test_sa_fuzzer_metamorphic_invariance_and_ast_recursion_bomb_resilience(self):
        from forkpoint.repository import Source
        from forkpoint.witness import witnesses

        # SA-Fuzzer (ASE '26) semantic-preserving mutations:
        # 1. Original
        orig = Source(
            repo="meta", path="a.py",
            text="def allow(limit):\n    if limit >= 10:\n        return True\n    return False\n",
        )
        # 2. Alpha-renaming + comments + whitespace + dead branch
        mutated = Source(
            repo="meta", path="a.py",
            text=(
                "# Leading comment\n"
                "def allow(threshold_val):\n"
                "    # inline comment\n"
                "    if threshold_val >= 10:\n"
                "        return True\n"
                "    return False\n"
            ),
        )
        w_orig = witnesses(orig)
        w_mut = witnesses(mutated)
        self.assertEqual(len(w_orig), len(w_mut))
        self.assertEqual(w_orig[0].argument, w_mut[0].argument)
        self.assertEqual(w_orig[0].comparison, w_mut[0].comparison)
        self.assertEqual(w_orig[0].expected, w_mut[0].expected)
        self.assertEqual(w_orig[0].alternative, w_mut[0].alternative)

        # Adversarial AST recursion bomb: must abstain gracefully without unhandled RecursionError
        bomb_text = "def bomb(x):\n    return " + "(" * 1500 + "x >= 5" + ")" * 1500 + "\n"
        bomb = Source(repo="meta", path="bomb.py", text=bomb_text)
        res = witnesses(bomb)
        self.assertIsInstance(res, list)


    def test_svcomp_2_0_witness_yaml_export_and_cli(self):
        import sys
        from forkpoint.witness_yaml import render_svcomp_witness_yaml

        root = Path(__file__).resolve().parent.parent
        proc = subprocess.run(
            [sys.executable, "-m", "forkpoint.audit", str(root), "--authorized-root", str(root), "--format", "witness-yaml"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        yaml_text = proc.stdout
        self.assertIn('format_version: "2.0"', yaml_text)
        self.assertIn('name: "Forkpoint"', yaml_text)
        self.assertIn("input_file_hashes:", yaml_text)
        self.assertIn("waypoint:", yaml_text)
        # Empty report produces valid empty YAML list
        empty_yaml = render_svcomp_witness_yaml({"repo": "empty", "revision": "0" * 40, "audit_sha256": "0" * 64})
        self.assertIn("[]", empty_yaml)

    def test_static_redos_detector_python_and_polyglot(self):
        from forkpoint.redos_audit import scan_redos_patterns
        from forkpoint.repository import Source

        py_evil = Source(
            repo="demo",
            path="validator.py",
            text=(
                "import re\n"
                "def check_email(s):\n"
                "    return re.match(r'^([a-z]+)+$', s)\n"
                "def safe_check(s):\n"
                "    return re.match(r'^[a-z]+$', s)\n"
            ),
        )
        hits = scan_redos_patterns(py_evil)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["kind"], "nested_quantifier")
        self.assertEqual(hits[0]["function"], "check_email")
        self.assertEqual(hits[0]["call"], "re.match")

        js_evil = Source(
            repo="demo",
            path="parser.ts",
            text='const rx = new RegExp("(a|a)+$");\nconst ok = new RegExp("^[a-z]+$");\n',
        )
        js_hits = scan_redos_patterns(js_evil)
        self.assertEqual(len(js_hits), 1)
        self.assertEqual(js_hits[0]["kind"], "overlapping_alternation")
        self.assertEqual(js_hits[0]["language"], "TypeScript")

    def test_sarif_baseline_and_presenters_cover_trojan_source_and_redos(self):
        from forkpoint.baseline import compute_health_score, diff_audits
        from forkpoint.present import render_findings_csv, render_pr_markdown, render_status_badge_svg
        from forkpoint.sarif import render_audit_sarif

        base_report = {
            "repo": "demo",
            "revision": "aaaaaaaaaaaa",
            "languages": ["Python"],
            "files_indexed": 1,
            "summary": {"trojan_source_findings": 0, "redos_findings": 0},
            "scorecard": {"total_witnesses": 0, "total_invariant_violations": 0},
            "trojan_source_findings": [],
            "redos_findings": [],
        }
        curr_report = {
            **base_report,
            "revision": "bbbbbbbbbbbb",
            "summary": {"trojan_source_findings": 1, "redos_findings": 1},
            "trojan_source_findings": [{
                "path": "auth.py",
                "line": 7,
                "kind": "bidi_override",
                "cve": "CVE-2021-42574",
                "escaped_line": "if role == '\\u202eadmin':",
            }],
            "redos_findings": [{
                "path": "validator.py",
                "line": 12,
                "language": "Python",
                "call": "re.match",
                "kind": "nested_quantifier",
                "pattern": "^([a-z]+)+$",
                "reason": "Nested quantifier can cause exponential backtracking",
            }],
        }

        sarif = render_audit_sarif(curr_report)
        rule_ids = {r["id"] for r in sarif["runs"][0]["tool"]["driver"]["rules"]}
        self.assertIn("FP009", rule_ids)
        self.assertIn("FP010", rule_ids)
        res_ids = {r["ruleId"] for r in sarif["runs"][0]["results"]}
        self.assertEqual(res_ids, {"FP009", "FP010"})
        for r in sarif["runs"][0]["results"]:
            self.assertGreaterEqual(r["locations"][0]["physicalLocation"]["region"]["startLine"], 1)

        health = compute_health_score(curr_report)
        self.assertLess(health["score"], 100)
        self.assertIn("trojan_source_findings", health["deductions"])
        self.assertIn("redos_findings", health["deductions"])

        diff = diff_audits(base_report, curr_report)
        self.assertEqual(diff["summary"]["new_count"], 2)
        self.assertEqual(diff["summary"]["new_blocking_count"], 2)

        md = render_pr_markdown(curr_report)
        self.assertIn("REVIEW (2 finding(s) flagged)", md)
        self.assertIn("Trojan Source Findings (1)", md)
        self.assertIn("Static ReDoS Findings (1)", md)
        csv_text = render_findings_csv(curr_report)
        self.assertIn("trojan_source,Unicode,auth.py,7", csv_text)
        self.assertIn("redos,Python,validator.py,12", csv_text)
        badge = render_status_badge_svg(curr_report)
        self.assertIn("#e11d48", badge)

    def test_mcp_audit_supports_witness_yaml_and_rejects_diff_base_flag_injection(self):
        from forkpoint.mcp_server import handle_message

        repo = Path(__file__).resolve().parent.parent
        resp = handle_message({
            "jsonrpc": "2.0",
            "id": 101,
            "method": "tools/call",
            "params": {
                "name": "forkpoint_audit_repo",
                "arguments": {"repo_path": str(repo), "format": "witness-yaml", "diff_base": "HEAD~1"},
            },
        }, authorized_root=repo.parent)
        self.assertIsNotNone(resp)
        self.assertIn("result", resp)
        payload = json.loads(resp["result"]["content"][0]["text"])
        self.assertEqual(payload["format"], "witness-yaml")
        self.assertIn("SV-COMP Verification Witnesses 2.0", payload["yaml"])

        bad = handle_message({
            "jsonrpc": "2.0",
            "id": 102,
            "method": "tools/call",
            "params": {
                "name": "forkpoint_audit_repo",
                "arguments": {"repo_path": str(repo), "diff_base": "--exec=id"},
            },
        }, authorized_root=repo.parent)
        self.assertIn("error", bad)
        self.assertEqual(bad["error"]["code"], -32602)

    def test_all_cli_entry_points_support_version_flag(self):
        import sys

        modules = (
            "forkpoint.audit",
            "forkpoint.attestation",
            "forkpoint.demo",
            "forkpoint.mcp_server",
            "forkpoint.baseline",
            "forkpoint.present",
            "forkpoint.contracts",
            "forkpoint.repair",
            "forkpoint.patch_gate",
            "forkpoint.selfplay",
            "forkpoint.chronograph",
            "forkpoint.export",
            "forkpoint.differential",
            "forkpoint.invariants",
        )
        for mod in modules:
            proc = subprocess.run([sys.executable, "-m", mod, "--version"], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, f"{mod} --version failed: {proc.stderr}")
            self.assertIn("forkpoint ", proc.stdout)

    def test_html_dashboard_modal_focus_trap_and_xss_escaped_filters(self):
        from forkpoint.audit import render_audit_html

        html_out = render_audit_html({
            "repo": "xss-check",
            "revision": "1234567890ab",
            "languages": ["Python"],
            "files_indexed": 1,
            "summary": {},
            "scorecard": {"health_score": 100, "health_grade": "A"},
        })
        self.assertIn("openModalById", html_out)
        self.assertIn("closeModalById", html_out)
        self.assertIn("e.key === 'Tab' && _activeModalId", html_out)
        self.assertIn("_modalReturnFocus", html_out)
        self.assertIn("escHtml(activeFile)", html_out)
        self.assertIn("pol-trojan_source", html_out)
        self.assertIn("pol-redos", html_out)

    def test_dsse_verifier_rejects_malformed_signatures_and_non_object_payload(self):
        import base64
        from forkpoint.attestation import INTOTO_DSSE_PAYLOAD_TYPE, verify_intoto_dsse

        bad_sig_type = {
            "payloadType": INTOTO_DSSE_PAYLOAD_TYPE,
            "payload": base64.b64encode(b"{}").decode("ascii"),
            "signatures": "not-a-list",
        }
        res = verify_intoto_dsse(bad_sig_type, b"secret")
        self.assertFalse(res["valid"])

        bad_entry = {
            "payloadType": INTOTO_DSSE_PAYLOAD_TYPE,
            "payload": base64.b64encode(b'{"_type":"https://in-toto.io/Statement/v1"}').decode("ascii"),
            "signatures": ["not-a-dict", None, 42],
        }
        res2 = verify_intoto_dsse(bad_entry, b"secret")
        self.assertFalse(res2["valid"])

        non_obj_stmt = {
            "payloadType": INTOTO_DSSE_PAYLOAD_TYPE,
            "payload": base64.b64encode(b"[1,2,3]").decode("ascii"),
            "signatures": [{"keyid": "k", "sig": "abc"}],
        }
        res3 = verify_intoto_dsse(non_obj_stmt, b"secret")
        self.assertFalse(res3["valid"])

    def test_redos_detector_ignores_escaped_literals_char_classes_and_re2_engines(self):
        from forkpoint.redos_audit import scan_redos_patterns
        from forkpoint.repository import Source

        py_safe = Source(
            repo="demo",
            path="safe_regex.py",
            text=(
                "import re\n"
                "def f(s):\n"
                "    re.match(r'([a+*])+$', s)\n"
                "    re.match(r'(\\+)+$', s)\n"
                "    re.match(r'(\\*)+$', s)\n"
            ),
        )
        self.assertEqual(scan_redos_patterns(py_safe), [])

        go_re2 = Source(
            repo="demo",
            path="matcher.go",
            text='package p\nvar r = regexp.MustCompile("^([a-z]+)+$")\n',
        )
        self.assertEqual(scan_redos_patterns(go_re2), [])

        rust_nfa = Source(
            repo="demo",
            path="matcher.rs",
            text='let r = Regex::new("^([a-z]+)+$").unwrap();\n',
        )
        self.assertEqual(scan_redos_patterns(rust_nfa), [])

    def test_svcomp_witness_yaml_uses_exact_evidence_start_line(self):
        from forkpoint.witness_yaml import render_svcomp_witness_yaml

        rep = {
            "repo": "demo",
            "revision": "abcdef123456",
            "audit_sha256": "0" * 64,
            "idempotence_findings": [{
                "path": "fsm.py",
                "function": "step",
                "status": "counterexample",
                "events": ["inc", "inc"],
                "trace": [1, 2],
                "evidence": [{"start_line": 42}],
            }],
            "commutativity_findings": [{
                "path": "fsm.py",
                "function": "apply",
                "status": "counterexample",
                "order_ab": ["a", "b"],
                "order_ba": ["b", "a"],
                "evidence": [{"start_line": 77}],
            }],
            "reachability_findings": [{
                "path": "fsm.py",
                "function": "mode",
                "status": "dead_states_detected",
                "unreachable_declared_states": ["archived"],
                "evidence": [{"start_line": 103}],
            }],
        }
        yaml_out = render_svcomp_witness_yaml(rep)
        self.assertIn("line: 42", yaml_out)
        self.assertIn("line: 77", yaml_out)
        self.assertIn("line: 103", yaml_out)

    def test_secondary_clis_reject_missing_and_malformed_inputs_without_traceback(self):
        import sys
        import tempfile

        root = Path(__file__).resolve().parent.parent
        with tempfile.TemporaryDirectory() as td:
            bad_json = Path(td) / "bad.json"
            bad_json.write_text("{not json", encoding="utf-8")
            arr_json = Path(td) / "arr.json"
            arr_json.write_text("[1, 2]", encoding="utf-8")
            missing = Path(td) / "missing.json"
            for mod in ("forkpoint.contracts", "forkpoint.repair"):
                for arg in (bad_json, arr_json, missing):
                    proc = subprocess.run(
                        [sys.executable, "-m", mod, str(root), str(arg), "--authorized-root", str(root)],
                        capture_output=True, text=True, check=False,
                    )
                    self.assertEqual(proc.returncode, 2, f"{mod} {arg.name}: {proc.stderr}")
                    self.assertNotIn("Traceback", proc.stderr)
            proc_pg = subprocess.run(
                [sys.executable, "-m", "forkpoint.patch_gate", str(root), "forkpoint/witness.py", str(missing), "--authorized-root", str(root)],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc_pg.returncode, 2, proc_pg.stderr)
            self.assertNotIn("Traceback", proc_pg.stderr)


if __name__ == "__main__":
    unittest.main()
