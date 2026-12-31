# Forkpoint Known Issues & Environmental Notes

## Active Application Defects
- **None** (0 Critical, 0 High, 0 Medium, 0 Low open defects after resolving BUG-001, BUG-002, and BUG-003).

## Environmental & Testing Notes (Non-Application)
1. **Headless Chromium inside macOS Seatbelt Sandbox**: `chrome-headless-shell` crashes with `SIGSEGV` (`SEGV_ACCERR`) when launched inside a restricted Seatbelt subshell. **Mitigation**: Verified the dashboard live in native Apple Safari via macOS Computer Use and executed inline JS programmatically via macOS JavaScriptCore (`osascript -l JavaScript`).
2. **Contract Schema Matching**: `forkpoint_check_contract` returns `status=abstained` when a contract JSON uses unrecognized keys rather than crashing; this is intentional fail-closed abstention behavior.
3. **Unpushed Local Commits**: Commits on `main` since `3487a2a` remain local pending user authorization to push to `origin` (`https://github.com/abhijeetmiskin1/forkpoint.git`).
