# Installation & First-Run Guide

## Prerequisites
- **Python**: `3.11+` (locally verified on macOS arm64 with Python `3.11.18` and Python `3.13.18`).
- **Git**: Any modern `git` CLI on `PATH`.
- **Runtime Dependencies**: **None** (`dependencies = []`; Python standard library only).

## Option 1: Direct Source Usage (Zero Install)
```zsh
git clone https://github.com/abhijeetmiskin1/forkpoint.git
cd forkpoint
python3.11 -m forkpoint.audit . --authorized-root . --format html --out /tmp/forkpoint-audit.html
```

## Option 2: Isolated Virtual Environment Install
Install into a clean virtual environment (works offline with `--no-build-isolation` if `setuptools` is present, or standard `pip install .`):
```zsh
python3.11 -m venv .venv
source .venv/bin/activate
pip install --no-deps --no-build-isolation .
```
Verify installed CLI entry points:
```zsh
forkpoint-audit --version
forkpoint-attest --version
forkpoint-demo --version
forkpoint-mcp --version
```

## First-Run Walkthrough (60 Seconds)
1. **Generate an offline demo dashboard**:
   ```zsh
   python3.11 -m forkpoint.demo --out /tmp/forkpoint-demo.html
   ```
   Open `/tmp/forkpoint-demo.html` in any browser (zero internet required).
2. **Run a JSON audit and verify its cryptographic SHA-256 seal**:
   ```zsh
   python3.11 -m forkpoint.audit . --authorized-root . --format json --out /tmp/audit.json
   python3.11 -m forkpoint.attestation /tmp/audit.json
   ```
   `forkpoint.attestation` exits `0` for valid artifacts, `1` for tampered artifacts or wrong DSSE keys, and `2` for CLI/malformed-input errors.
3. **Run an incremental PR diff audit**:
   ```zsh
   python3.11 -m forkpoint.audit . --authorized-root . --diff-base HEAD~1 --format json
   ```
4. **Export SV-COMP 2.0 YAML witnesses**:
   ```zsh
   python3.11 -m forkpoint.audit . --authorized-root . --format witness-yaml --out /tmp/witnesses.yml
   ```

## Docker (Not Locally Built)
A `Dockerfile` is included for container workflows, pinned to `python:3.11.18-slim-trixie` and running as UID `65534:65534`. Note: local Docker builds were **not** executed during release verification because no container runtime was installed on the test host.

## Uninstallation
```zsh
pip uninstall -y forkpoint
rm -rf .venv
```

## Troubleshooting
- **`Authorized committed Git main branch is unavailable`**: Ensure the target directory is a Git repository with a committed `main` branch and is located inside `--authorized-root`.
- **`Unsupported --fail-on policy`**: Valid keys are `regressions`, `idempotence`, `commutativity`, `dead_states`, `contracts`, `trojan_source`, `redos`, `invariants`, and `all`.
- **Browser clipboard buttons**: Local `file://` pages may restrict `navigator.clipboard` in some browsers; use the `Download` buttons to save JSON, SARIF, in-toto, Markdown, Mermaid, CSV, or `.py` tests directly.
