# Windows local-data ACL hardening proposal

## Decision

Do not treat `Path.chmod(0o600)` as Windows confidentiality enforcement. Keep
the current behavior unchanged until this proposal is reviewed. The smallest
safe implementation batch should secure the default Windows data directory and
new key creation, while leaving custom database paths explicit and failing
closed before writing a new key when their ACL cannot be made safe.

## Evidence

- `backend/store.py` creates the parent directory with mode `0o700` and then
  calls `chmod(0o600)` on the SQLite database. On Windows, the prior isolated
  disposable-directory experiment showed that this did not remove inherited
  DACL entries.
- `backend/providers.py::local_token_key` writes a generated Fernet key into a
  temporary directory under the key's parent and hard-links it into the final
  path. That means the parent directory's inherited ACL is part of the key's
  protection boundary.
- `backend/providers.py::Providers.__init__` places the token key beside the
  database. `backend/config.py` may select `%LOCALAPPDATA%\\Daymark` for a
  desktop OAuth configuration, but otherwise defaults to the repository data
  directory. A custom `DAYMARK_DB` may be outside either location.
- In the earlier isolated ACL experiment, a protected explicit DACL on a
  disposable directory worked and was inherited by a child. No real Daymark
  database, token key, or user profile was inspected.

## Proposed Windows behavior

1. For a new default installation, use a per-user `%LOCALAPPDATA%\\Daymark`
   directory with a protected DACL granting access only to the current user,
   `SYSTEM`, and local Administrators. The directory should be the inheritance
   boundary for the database, token key, and temporary key-creation files.
2. For a custom `DAYMARK_DB`, resolve the exact parent and inspect/apply ACLs
   before creating the token key. Do not silently relocate user-selected data.
   If ACL application fails, report the path and actionable error and do not
   write or replace the key.
3. Create the key atomically with an exclusive file handle inside the already
   protected parent. Apply/verify the file DACL before writing key bytes; do
   not rely on POSIX mode bits or a permissive temporary file.
4. Preserve the existing key on restart and race with another process safely.
   Never rotate an existing key as part of ACL hardening.
5. Keep non-Windows behavior unchanged. Do not inspect or rewrite existing
   personal data during this proposal; any migration or repair tool requires a
   separately reviewed, user-authorized operation.

## Implementation direction

Use Windows security APIs through a small, isolated helper or a vetted
dependency only if the existing project already permits it. Avoid invoking
`icacls` through a shell. The helper should accept only resolved exact paths,
use the current process SID, preserve the expected `SYSTEM` and Administrators
principals, and raise a typed error on any failed ACL operation. The review
should decide whether an explicit custom path can be repaired automatically or
must instead require the user to repair it; no implicit success-shaped
fallback is acceptable.

## Acceptance tests for a future implementation

- On a disposable Windows directory, verify the protected DACL has the current
  user, `SYSTEM`, and Administrators and excludes broad inherited principals
  such as `Everyone`, `Users`, and `Authenticated Users`.
- Verify a child database, token key, and temporary key file inherit the
  intended DACL, and that a second process under the same user can still use
  the store.
- Verify key creation is race-safe, bytes are not written before ACL setup,
  existing key bytes remain unchanged on restart, and an ACL failure leaves no
  replacement key or partial sensitive file.
- Verify the explicit custom-path policy, non-Windows no-op, readable
  diagnostics, and unchanged SQLite/backup behavior.
- Do not use actual user data, account credentials, or the real application
  database in these tests.

## Limits and risks

ACLs protect against other local principals, not malware already running as
the same user, a compromised administrator, or offline disk theft. Encryption
still protects provider tokens in database backups when the key is not included,
but a key and database copied together remain usable by anyone who can read
both. Backup/export protection is a separate policy and is not changed here.
