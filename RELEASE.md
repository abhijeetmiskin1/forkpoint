# Release Procedure & Public Launch Package

## Repeatable Release Checklist
1. Ensure working tree is clean on `main` and **license selection** (`LICENSE`) has been completed by the repository owner.
2. Run full verification:
   ```zsh
   bash scripts/judge-demo.sh
   ```
3. Build release source archive and generate SHA-256 checksums:
   ```zsh
   mkdir -p dist
   git archive --format=tar.gz --prefix=forkpoint-2.4.0-rc.1/ -o dist/forkpoint-2.4.0-rc.1.tar.gz HEAD
   shasum -a 256 dist/forkpoint-2.4.0-rc.1.tar.gz > dist/SHA256SUMS.txt
   ```
4. Test clean-environment installation outside the source tree before tagging.
5. Push `main` and create an annotated tag (`v2.4.0-rc.1`) on GitHub.

---

## Public Launch Communication Package

### Short Project Description (1–2 Sentences)
Forkpoint is an offline, zero-execution behavioral verification engine for Git repositories built purely on Python 3.11 stdlib + Git. It proves boundary witnesses, stateful invariants, commit regressions, Trojan Source Unicode attacks, and static ReDoS risks—delivering SARIF 2.1.0, SV-COMP 2.0 YAML, SLSA-verified `in-toto`/DSSE attestations, a 9-tool MCP server, and a self-contained HTML audit dashboard.

### Recommended GitHub Topics
`static-analysis`, `formal-verification`, `zero-execution`, `sarif`, `in-toto`, `slsa`, `mcp`, `trojan-source`, `python-stdlib`, `offline-first`

### Draft GitHub Release Notes (`v2.4.0-rc.1`)
- **Zero-Execution & Zero-Dependency Core**: Pure Python 3.11+ stdlib + Git (`dependencies = []`), never executes candidate code.
- **Behavioral & Security Verification**: Boundary witnesses (Python, Go, Rust, TypeScript, JavaScript, Java, C), stateful FSM/CEGIS/Chronograph invariants, Trojan Source (`CVE-2021-42574`/`42694`), and static ReDoS detection.
- **Incremental & Interoperable**: `--diff-base <rev>` PR scoping, 10 export formats (`json`, `html`, `sarif`, `intoto`, `witness-yaml`, `markdown`, `mermaid`, `badge`, `card`, `csv`), SLSA `0/1/2` offline verifier (`forkpoint-attest`), and 9-tool MCP stdio server.
- **Known Limitations**: Verified locally on macOS arm64 (Python 3.11.18 & 3.13.18); Linux/Windows CI and Docker builds have not yet been executed remotely; formal open-source `LICENSE` selection is pending maintainer confirmation.
