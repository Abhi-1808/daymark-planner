# ADR 0002: Microsoft account identity and safe reconnection

- **Status:** Proposed (**deferred**) — **design only; deferred pending connector qualification per `CON-04` (#19, 2027-01-01); no implementation until security review is approved**
- **Date:** 2026-12-31
- **Roadmap phase:** [Phase 03 — Integration recovery](../roadmap.md#03--integration-recovery) (feeds the live-provider verification exit criterion alongside [`live-provider-verification.md`](../live-provider-verification.md))
- **Relates to:** Issue #1, `CON-01` (#16), `CON-02` (#17), `CON-03` (#18), `CON-04` (#19), `backend/providers.py` (`oauth_config`, `complete`, `access_token`, `sync`, `microsoft_mail`)

## Context

In `backend/providers.py`, Google OAuth binds each stored connection to the immutable OpenID Connect subject (`google_sub`) from `openidconnect.googleapis.com/v1/userinfo`, preserving it across refreshes and allowing `keep_records=True` only when the reconnected account matches.

Microsoft Graph OAuth currently passes `keep_records=False` unconditionally in `Providers.complete()`. That safely prevents cross-account leakage, but wipes all local Outlook Calendar and Microsoft To Do records immediately on reconnect — even when the user re-consents to the same account and the follow-up sync fails transiently.

> **Product priority note (2027-01-01, [`CON-04` / #19](https://github.com/Abhi-1808/daymark-planner/issues/19)):** Classic Outlook is prioritized as the preferred default Microsoft connection on compatible Windows installations. Microsoft Graph (`CON-01`–`CON-03`) and its regression tests remain **preserved** as an optional advanced connection method (and primary option on non-Windows or New Outlook-only hosts). Implementation of this account-identity redesign (`SEC-01`) is **deferred** until connector qualification establishes whether it is necessary.

## Threat Model & Account-Isolation Guarantees

1. **Zero cross-account leakage:** Reconnecting a *different* Microsoft account (same tenant or different tenant) must **never** retain prior calendar or task records.
2. **Immutable identity only:** `mail`, `userPrincipalName`, `preferred_username`, and display names are mutable/reassignable and must **never** be used as identity keys.
3. **Fail closed on uncertainty:** Missing, expired, invalid, unreadable, legacy (keyless), or unverified identity claims must always fall back to `keep_records=False`.
4. **No cross-mode equivalence:** Switching between Classic Outlook (`desktop:`) and Microsoft Graph OAuth must always pass `keep_records=False`, because Classic Outlook identifies records via `bennett_address` and `identity("classic", account, id)`.
5. **Atomic transition:** Comparison and connection replacement execute inside `self.locks["microsoft"]` and SQLite `BEGIN IMMEDIATE` (`Store.connect()`), preventing concurrent syncs or stale mail refreshes from mixing accounts.

## Proposed Design

### 1. Reduced-Permission Scope Requirements (Least Privilege)

Request **`openid profile`** in `Providers.oauth_config("microsoft")` alongside the existing resource scopes (`offline_access`, `Calendars.ReadBasic` or `Calendars.Read.Shared`, `Tasks.Read`, and optional `Mail.ReadBasic`):

- `openid` requests an `id_token`; **`profile`** is included where required by Entra ID v2.0 tenant policies to ensure the full standard identity claims are emitted without requesting broader Graph directory scopes.
- **Explicitly excluded (not requested):** `User.Read`, `User.ReadBasic.All`, `Directory.Read.All`, `email`, and any write scopes.
- `microsoft_access()` ignores `openid` and `profile` when computing resource access flags.
- **Data minimization:** Immediately after deriving `microsoft_account_key`, **pop `id_token` and discard all profile claims** (`name`, `preferred_username`, etc.) before calling `self.seal(token)`. Only the opaque key is stored inside the Fernet-encrypted blob in SQLite.

### 2. Token-Validation Requirements

When processing `id_token` returned from `https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token`:

- **Transport & binding:** Accept `id_token` only from the direct HTTPS token-endpoint exchange bound to the one-time `state` and PKCE `code_verifier` (`S256`) (no `id_token` in URL fragments/query strings).
- **Structural & algorithm validation:** Require exactly 3 base64url segments and a JSON object header/payload. Restrict `alg` to an explicit allowlist (`RS256` if verifying signatures; reject `none` and symmetric `HS*` algorithms to prevent algorithm-confusion attacks).
- **Signature verification decision (open for security review):**
  - *Option A (OIDC Core §3.1.3.7):* Rely on direct TLS connection to Entra's token endpoint with certificate verification enabled (`httpx` default; `follow_redirects=False`).
  - *Option B (Defense-in-depth):* Verify `RS256` signature against Entra's JWKS endpoint (`discovery/v2.0/keys`) matched by `kid`, with bounded TTL cache and safe rotation handling on unknown `kid`.
- **Mandatory claim validation:**
  - `aud` matches `self.config.microsoft_id` exactly.
  - `iss` matches the configured Entra v2.0 issuer (`https://login.microsoftonline.com/{tid}/v2.0`), and for single-tenant configs `tid` equals the configured tenant UUID.
  - `exp` is in the future (small clock-skew tolerance, e.g. ≤ 60 s) and `iat`/`nbf` (when present) are not in the future beyond tolerance.
  - If `nonce` is added during authorization, verify exact constant-time match.
- **Immutable key derivation:** Require both `tid` and `oid` to be non-empty strings (confirm UUID format / MSA `consumers` `tid` `9188040d-6c67-4c5b-b112-36a304b66dad` during Phase 03 live verification). Derive `microsoft_account_key` as `sha256(json.dumps([tid, oid], separators=(",", ":")))` so raw tenant/object UUIDs are not persisted.

### 3. Reconnection & Refresh Lifecycle

- **In `Providers.complete()`:** Only inspect `previous["token"]` when it exists and does **not** start with `"desktop:"`. Set:
  ```python
  keep_records = isinstance(old_key, str) and bool(old_key) and old_key == new_key
  ```
  Any decrypt failure, missing `old_key`, missing `new_key`, failed validation, or mismatch forces `keep_records=False`.
- **Carry forward across all 3 refresh sites:** Copy `microsoft_account_key` in:
  1. `Providers.access_token()`
  2. `Providers.sync()` early-revocation `401` retry
  3. `Providers.microsoft_mail()` early-revocation `401` retry

### 4. Reduced-Permission Reconnection Behavior

When a user reconnects the **same** `(tid, oid)` account with fewer granted scopes:

- **Neither Calendar nor Tasks granted:** Reject the callback **before** replacing the stored connection (existing `Providers.complete()` behavior; prior token and records stay untouched).
- **Calendar dropped, Tasks retained (or vice versa):** Accept the connection (`keep_records=True` only when `(tid, oid)` matches); the next sync atomically publishes only the still-authorized feed and clears rows belonging to the ungranted feed (preventing stale data from an unconsented scope). UI displays the existing `microsoft_notice()` reconnect prompt.
- **`Calendars.Read.Shared` or `Mail.ReadBasic` dropped:** Keep Calendar/To Do syncing normally; hide the **Outlook inbox reminders** button when `access.mail` is `false`; show reconnect hint without triggering `needs_sign_in`.
- **Identity claims (`openid profile`) withheld or missing on reconnect:** Fail closed (`keep_records=False`) because same-account continuity cannot be proven.
- **Different `(tid, oid)` with reduced or full scopes:** Always `keep_records=False` (wipes old account rows immediately before the new account syncs).

## Required Acceptance Tests (Before Implementation Approval)

- Same `(tid, oid)` reconnect retains records when the subsequent sync fails transiently.
- Different `oid` (same `tid`) clears prior records immediately.
- Different `tid` (same `oid`) clears prior records immediately.
- Legacy Graph token lacking `microsoft_account_key` clears records on first reconnect.
- `desktop:` → Graph and Graph → `desktop:` switches clear records.
- Wrong `aud`, invalid `iss`, mismatched single-tenant `tid`, expired `exp`, future `nbf`, disallowed `alg` (e.g., `none`/`HS256`), missing `tid`/`oid`, and malformed/missing `id_token` all fail closed (`keep_records=False`).
- `id_token` and profile claims (`name`, `preferred_username`, etc.) are absent from the sealed token in SQLite.
- `microsoft_account_key` survives `access_token()`, `sync()` `401` retry, and `microsoft_mail()` `401` retry.
- Reduced-permission check: OAuth authorization URL includes `openid profile` and excludes `User.Read`, `email`, and directory scopes.

## Open Security Review Questions

1. Accept OIDC Core §3.1.3.7 direct-TLS token validation (Option A) or require JWKS RS256 signature verification (Option B) before implementation?
2. Include `nonce` alongside PKCE + `state`, or rely on PKCE `code_verifier` binding for the confidential/public-client code exchange?
3. Confirm real `tid`/`oid` claim presence and `profile` behavior on consenting Bennett organizational and personal Microsoft test accounts in Phase 03.
