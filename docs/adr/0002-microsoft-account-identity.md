# ADR 0002: Microsoft account identity and safe reconnection

- **Status:** Proposed — **design only; no implementation until security review is approved**
- **Date:** 2026-12-31
- **Relates to:** Issue #1, `backend/providers.py` (`oauth_config`, `complete`, `access_token`, `sync`, `microsoft_mail`)

## Context

In `backend/providers.py`, Google OAuth binds each stored connection to the immutable OpenID Connect subject (`google_sub`) from `openidconnect.googleapis.com/v1/userinfo`, preserving it across refreshes and allowing `keep_records=True` only when the reconnected account matches.

Microsoft Graph OAuth currently passes `keep_records=False` unconditionally in `Providers.complete()`. That safely prevents cross-account leakage, but wipes all local Outlook Calendar and Microsoft To Do records immediately on reconnect — even if the user simply re-consented to the same account and the subsequent sync fails transiently.

## Threat Model & Requirements

1. **No cross-account leakage:** Reconnecting a *different* Microsoft account (same tenant or different tenant) must **never** retain prior calendar/task records.
2. **No mutable identifiers:** `mail`, `userPrincipalName`, and `preferred_username` can be renamed or reassigned and must **not** be used as identity keys.
3. **Fail closed on uncertainty:** Missing, unreadable, legacy (keyless), or malformed identity claims must always fall back to `keep_records=False`.
4. **No cross-mode equivalence:** Switching between Classic Outlook (`desktop:`) and Microsoft Graph OAuth must always use `keep_records=False`, because Classic Outlook identifies records using `bennett_address` and `identity("classic", account, id)`.
5. **Minimal data retention:** Do not store the full `id_token` JWT or extra PII claims inside SQLite.

## Proposed Design

1. **Request `openid` scope** in `Providers.oauth_config("microsoft")` alongside existing scopes (no `User.Read` or extra Graph `/me` call required). `microsoft_access()` ignores `openid`.
2. **Extract immutable `(tid, oid)` key** from the `id_token` returned directly over TLS from the Entra token endpoint (`https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token`):
   - Validate the JWT has 3 dot-separated segments, base64url-decode the payload with padding, and parse as JSON dict.
   - Require both `tid` and `oid` to be non-empty strings (validate UUID format as defense-in-depth, or opaque non-empty string if personal MSA `consumers` edge cases differ — confirm during review/live check).
   - Format as `f"{tid}:{oid}"` (or SHA-256 digest of `json.dumps([tid, oid])` so no raw tenant/object UUIDs sit in the encrypted blob if preferred during security review).
   - Verify `aud == client_id`, `iss` matches the configured tenant authority (exact match for single-tenant; documented Entra v2.0 pattern for `common`/`organizations`), and `exp` is not expired. *(Decide in review whether direct TLS token-endpoint response suffices per OIDC Core §3.1.3.7 or whether JWKS signature validation is required.)*
3. **Strip `id_token` before persistence:** Pop `id_token` from the token dict before `self.seal(token)` and store only `microsoft_account_key`.
4. **Comparison in `Providers.complete()`:**
   - Only read `previous["token"]` when it exists and does **not** start with `"desktop:"`.
   - Set `keep_records = isinstance(old_key, str) and bool(old_key) and old_key == new_key`.
   - On any decrypt failure, missing `old_key`, missing `new_key`, or mismatch: `keep_records = False`.
5. **Preserve across every refresh site:** Copy `microsoft_account_key` forward in:
   - `Providers.access_token()`
   - `Providers.sync()` early-revocation `401` retry
   - `Providers.microsoft_mail()` early-revocation `401` retry
6. **Personal Microsoft Account (`consumers` / `common`) check:** Confirm whether personal accounts return consistent `tid` (`9188040d-6c67-4c5b-b112-36a304b66dad`) + `oid` across consent and re-consent before enabling `keep_records=True` for `common`.

## Required Acceptance Tests (Before Approval)

- Same `(tid, oid)` reconnect keeps records when follow-up sync fails transiently.
- Different `oid` (same `tid`) clears old records immediately.
- Different `tid` (same `oid`) clears old records immediately.
- Legacy Graph token lacking `microsoft_account_key` clears records on first reconnect.
- `desktop:` → Graph and Graph → `desktop:` switches clear records.
- Missing, truncated, wrong-`aud`, expired, or non-dict `id_token` fails closed (`keep_records=False`).
- `id_token` is absent from the sealed token stored in SQLite.
- `microsoft_account_key` survives `access_token()`, `sync()` `401` retry, and `microsoft_mail()` `401` retry.

## Open Review Questions

1. Is OIDC Core §3.1.3.7 (TLS direct response from token endpoint + `iss`/`aud`/`exp` checks) accepted, or should Daymark verify RS256 signatures via Entra JWKS?
2. Store raw `f"{tid}:{oid}"` or SHA-256 hash inside the Fernet-encrypted token?
3. What is the real `tid`/`oid` shape returned for consenting Bennett organizational and personal test accounts?
