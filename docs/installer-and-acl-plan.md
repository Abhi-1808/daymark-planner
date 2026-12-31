# Windows ACL hardening and installer plan (P2 / Issue #4)

**Roadmap phase:** [Phase 04 — Beta distribution](roadmap.md#04--beta-distribution) (depends on [Phase 03 — Integration recovery](roadmap.md#03--integration-recovery) live-provider verification for any provider advertised in the beta).

Builds directly on [`research/windows-acl-hardening-proposal.md`](research/windows-acl-hardening-proposal.md). **Planning only — no production ACL or packaging changes in this document.**

## Goal

Ship a clean, secret-free, single-click Windows beta installer whose local data boundary (`%LOCALAPPDATA%\Daymark`) is protected by real Windows DACLs rather than POSIX `chmod(0o600)`.

## Phased Delivery

### Phase 1 — Windows DACL Helper (small isolated PR)
- Create a small Windows-only helper using Windows security APIs (no shell `icacls` calls).
- Target only resolved exact paths; grant access strictly to current user SID, `SYSTEM`, and local Administrators (remove inherited `Everyone`, `Users`, `Authenticated Users`).
- Order of operations on new default install:
  1. Create `%LOCALAPPDATA%\Daymark` and apply protected DACL.
  2. Create `daymark.sqlite3.token-key` inside that protected parent with an exclusive handle; verify/apply file DACL before writing key bytes.
  3. Never rotate an existing key and never inspect/rewrite personal data without explicit user authorization.
- **Non-modification guarantee for existing/shared/custom directories:** Windows ACL hardening **must NOT automatically modify permissions** on any existing shared directory, pre-existing data directory, or user-selected custom `DAYMARK_DB` directory.
  - For a **new** default `%LOCALAPPDATA%\Daymark` directory created by Daymark, apply the protected DACL at creation time.
  - For an **existing**, **shared**, or **custom `DAYMARK_DB`** directory, inspect permissions **read-only**. If broad principals (`Everyone`, `Users`, `Authenticated Users`) have access, emit an actionable path-specific diagnostic (fail closed before writing a **new** token key) and leave existing ACLs completely untouched. Any remediation requires an explicit, separate, user-authorized opt-in action.
- Non-Windows platforms remain a no-op.

### Phase 2 — Packaging Selection & Build Pipeline
| Option | Tradeoff | Decision Needed |
| --- | --- | --- |
| **Inno Setup / WiX + bundled Python runtime** | Mature Windows UX, clean uninstall, no browser runtime bloat if using Edge/system WebView2 | Confirm code-signing requirement vs SmartScreen warning for beta |
| **PyInstaller / Briefcase bundle** | Simpler single artifact, larger download, occasional AV false positives | Test clean-VM startup time and Playwright/Edge compatibility |

- Bundle **only** publisher-owned public client metadata (`microsoft-desktop-client.json` without secret; never `DAYMARK_TOKEN_KEY` or confidential secrets).
- Add CI job building the unsigned/signed beta artifact on `windows-latest` with hash-locked `requirements-desktop.lock`.

### Phase 3 — Clean-Profile Verification Gate (before any public beta link)
- Install, launch, load sample data, restart, upgrade in place, and uninstall on a clean Windows user profile.
- Verify `%LOCALAPPDATA%\Daymark` DACL excludes broad principals on a disposable test user.
- Document logical deletion vs full data-folder removal for shared/returning devices.
- Verify no confidential secrets or personal paths exist inside the built archive.
