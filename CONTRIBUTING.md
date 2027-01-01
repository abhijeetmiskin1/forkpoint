# Contributing to Forkpoint

Thank you for your interest in contributing to Forkpoint.

## Core Engineering Invariants (Required for All PRs)
1. **Zero Runtime Dependencies**: Code under `forkpoint/` must use Python 3.11+ standard library modules and `git` only. `pyproject.toml` `dependencies` must remain `[]`.
2. **Zero Candidate Execution**: Never `import`, `eval`, `exec`, or execute candidate repository code.
3. **Offline-First & Strict CSP**: No network calls in core analysis; HTML dashboards must preserve `default-src 'none'`.
4. **Deterministic Sealing**: Changes to audit payloads must preserve canonical JSON SHA-256 reproducibility.
5. **Backward Compatibility**: Existing CLI flags, exit codes, and MCP tool schemas must remain backward compatible unless explicitly documented.

## Local Development Setup
```zsh
git clone https://github.com/abhijeetmiskin1/forkpoint.git
cd forkpoint
bash scripts/judge-demo.sh
```

## Running Targeted Checks
```zsh
python3.11 -m unittest discover -s tests -q
python3.11 -m compileall -q forkpoint tests benchmarks
```

## Pull Request Checklist
- [ ] All existing tests pass and new behavior includes regression + malformed-input tests.
- [ ] `bash scripts/judge-demo.sh` exits `0` with `NON_STDLIB_IMPORTS: []`.
- [ ] No personal paths, secrets, temporary files, or build artifacts are committed.
- [ ] Documentation (`README.md`, `CHANGELOG.md`, `INSTALLATION.md`) reflects any user-visible changes.
