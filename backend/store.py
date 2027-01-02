import hashlib
import json
import os
import sqlite3
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4
from zoneinfo import ZoneInfo

from .models import Preferences, Record

RECORD_DEFAULTS = Record(kind="task", title="Item").model_dump()

SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
  id TEXT PRIMARY KEY, source TEXT NOT NULL, external_id TEXT,
  payload TEXT NOT NULL, modified INTEGER NOT NULL,
  UNIQUE(source, external_id)
);
CREATE TABLE IF NOT EXISTS preferences (id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS dismissed (
  id TEXT PRIMARY KEY, mate TEXT NOT NULL, expected TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS connections (
  provider TEXT PRIMARY KEY, token TEXT NOT NULL, synced TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS sessions (digest TEXT PRIMARY KEY, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS oauth_states (
  state TEXT PRIMARY KEY, provider TEXT NOT NULL, session TEXT NOT NULL,
  verifier TEXT NOT NULL, expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sync_state (
  provider TEXT PRIMARY KEY, state TEXT NOT NULL, error TEXT,
  last_started TEXT, last_finished TEXT, last_success TEXT,
  imported INTEGER NOT NULL DEFAULT 0, updated INTEGER NOT NULL DEFAULT 0,
  attempt_id TEXT, error_kind TEXT
);
"""


class Store:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def workspace_lock(self):
        """Only one running Daymark server may own a workspace."""
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        resolved = self.path.resolve()
        lock_path = resolved.with_name(resolved.name + ".lock")
        with lock_path.open("a+b") as handle:
            if os.name == "nt":
                import msvcrt
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"0")
                    handle.flush()
                handle.seek(0)
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError as error:
                    raise RuntimeError("Another Daymark server already owns this workspace.") from error
                try:
                    yield
                finally:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError as error:
                    raise RuntimeError("Another Daymark server already owns this workspace.") from error
                try:
                    yield
                finally:
                    fcntl.flock(handle, fcntl.LOCK_UN)

    @contextmanager
    def tx(self):
        conn = sqlite3.connect(self.path, timeout=15)
        try:
            conn.row_factory = sqlite3.Row
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init(self):
        self.path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        conn = sqlite3.connect(self.path)
        try:
            self.path.chmod(0o600)
            conn.execute("PRAGMA journal_mode = WAL")
            conn.executescript(SCHEMA)
            self.migrate(conn)
        finally:
            conn.close()

    @staticmethod
    def migrate(conn):
        """Idempotently add columns that older databases may be missing."""
        columns = {row[1] for row in conn.execute("PRAGMA table_info(sync_state)")}
        for name in ("imported", "updated"):
            if name not in columns:
                conn.execute(f"ALTER TABLE sync_state ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0")
        if "attempt_id" not in columns:
            conn.execute("ALTER TABLE sync_state ADD COLUMN attempt_id TEXT")
        if "error_kind" not in columns:
            conn.execute("ALTER TABLE sync_state ADD COLUMN error_kind TEXT")
        conn.commit()

    @staticmethod
    def _restore_ready(conn):
        return not (
            conn.execute("SELECT 1 FROM records LIMIT 1").fetchone()
            or conn.execute("SELECT 1 FROM connections LIMIT 1").fetchone()
            or conn.execute("SELECT 1 FROM sync_state WHERE state='running' LIMIT 1").fetchone()
        )

    def snapshot(self, with_connections=False):
        with self.tx() as conn:
            conn.execute("BEGIN")
            snapshot = self.read_snapshot(conn)
            if with_connections:
                rows = conn.execute("SELECT provider, token, synced, error FROM connections").fetchall()
                snapshot["connections"] = {row["provider"]: dict(row) for row in rows}
                snapshot["can_restore"] = self._restore_ready(conn)
            return snapshot

    def revision(self):
        """Cheap change token for polling: no record payload deserialization.

        Hashes record identity/modification stamps plus connection and sync
        metadata so the client can skip a full workspace fetch when nothing
        changed. Mirrors ``read_snapshot``'s revision inputs exactly.
        """
        with self.tx() as conn:
            conn.execute("BEGIN")
            preferences = conn.execute("SELECT payload FROM preferences WHERE id = 1").fetchone()
            records = conn.execute("SELECT id, modified FROM records ORDER BY modified, id").fetchall()
            dismissed = conn.execute("SELECT * FROM dismissed").fetchall()
            connections = conn.execute("SELECT provider, token, synced, error FROM connections").fetchall()
            states = conn.execute("SELECT provider, state, error, error_kind, last_finished, imported, updated FROM sync_state").fetchall()
            return digest(json.dumps([
                preferences["payload"] if preferences else "",
                [(row["id"], row["modified"]) for row in records],
                [tuple(row) for row in dismissed],
                [(row["provider"], row["token"], row["synced"], row["error"]) for row in connections],
                [tuple(row) for row in states],
            ]))

    def read_snapshot(self, conn):
        preferences = conn.execute("SELECT payload FROM preferences WHERE id = 1").fetchone()
        records = conn.execute("SELECT * FROM records ORDER BY modified, id").fetchall()
        dismissed = conn.execute("SELECT * FROM dismissed").fetchall()
        revision = digest(json.dumps([
            preferences["payload"] if preferences else "",
            [(row["id"], row["modified"]) for row in records],
            [tuple(row) for row in dismissed],
        ]))
        return {
            "preferences": json.loads(preferences["payload"]) if preferences else Preferences().model_dump(),
            "records": [self.unpack(row) for row in records],
            "dismissed": [dict(row) for row in dismissed],
            "revision": revision,
        }

    def backup(self):
        """Export workspace data and record identities, excluding access credentials."""
        with self.tx() as conn:
            conn.execute("BEGIN")
            snapshot = self.read_snapshot(conn)
            rows = conn.execute("SELECT * FROM records ORDER BY modified, id").fetchall()
            return {
                "version": 1, "preferences": snapshot["preferences"], "dismissed": snapshot["dismissed"],
                "records": [{**self.unpack(row), "external_id": row["external_id"], "modified": row["modified"]}
                            for row in rows],
            }

    def restore_backup(self, backup, *, session):
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self.session_active(conn, session) or not self._restore_ready(conn):
                return False
            conn.execute("DELETE FROM dismissed")
            conn.execute("DELETE FROM sync_state")
            conn.execute("INSERT OR REPLACE INTO preferences VALUES (1, ?)", (backup.preferences.model_dump_json(),))
            conn.executemany("INSERT INTO records VALUES (?, ?, ?, ?, ?)", [
                (row.id, row.source, row.external_id,
                 Record.model_validate(row.model_dump(exclude={"id", "source", "external_id", "modified"})).model_dump_json(),
                 row.modified) for row in backup.records
            ])
            conn.executemany("INSERT INTO dismissed VALUES (?, ?, ?)",
                             [(row.id, row.mate, row.expected) for row in backup.dismissed])
        return True

    def add_plan(self, revision, blocks):
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if self.read_snapshot(conn)["revision"] != revision:
                return False
            for block in blocks:
                conn.execute("INSERT INTO records VALUES (?, 'manual', NULL, ?, ?)",
                             (uuid4().hex, block.model_dump_json(), time.time_ns()))
        return True

    def dismiss(self, revision, record_id, mate, expected):
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            snapshot = self.read_snapshot(conn)
            ids = {record["id"]: record["source"] for record in snapshot["records"]}
            if (snapshot["revision"] != revision or ids.get(record_id) != "google-calendar"
                    or ids.get(mate) not in ("camu", "camu-feed", "camu-week")):
                return False
            conn.execute("INSERT OR REPLACE INTO dismissed VALUES (?, ?, ?)", (record_id, mate, expected))
        return True

    def restore(self, record_id):
        with self.tx() as conn:
            conn.execute("DELETE FROM dismissed WHERE id=?", (record_id,))

    @staticmethod
    def unpack(row):
        return {**RECORD_DEFAULTS, "id": row["id"], "source": row["source"], **json.loads(row["payload"])}

    def save(self, record: Record, record_id=None):
        with self.tx() as conn:
            if record_id is None:
                record_id = uuid4().hex
                conn.execute("INSERT INTO records VALUES (?, 'manual', NULL, ?, ?)",
                             (record_id, record.model_dump_json(), time.time_ns()))
            else:
                result = conn.execute("UPDATE records SET payload=?, modified=? WHERE id=? AND source='manual'",
                                      (record.model_dump_json(), time.time_ns(), record_id))
                if result.rowcount != 1:
                    return None
        return {"id": record_id, "source": "manual", **record.model_dump()}

    def delete(self, record_id):
        with self.tx() as conn:
            return conn.execute("DELETE FROM records WHERE id=? AND source='manual'", (record_id,)).rowcount == 1

    def read_preferences(self):
        with self.tx() as conn:
            saved = conn.execute("SELECT payload FROM preferences WHERE id=1").fetchone()
        return json.loads(saved["payload"]) if saved else Preferences().model_dump()

    def preferences(self, preferences):
        with self.tx() as conn:
            conn.execute("INSERT OR REPLACE INTO preferences VALUES (1, ?)", (preferences.model_dump_json(),))
        return preferences

    @staticmethod
    def upsert(conn, source, entries):
        for external_id, record in entries.items():
            conn.execute("""
              INSERT INTO records VALUES (?, ?, ?, ?, ?)
              ON CONFLICT(source, external_id) DO UPDATE SET payload=excluded.payload, modified=excluded.modified
              WHERE records.payload != excluded.payload
            """, (uuid4().hex, source, external_id, record.model_dump_json(), time.time_ns()))

    def clear_import(self, source):
        with self.tx() as conn:
            conn.execute("DELETE FROM records WHERE source=?", (source,))

    def import_records(self, source, entries):
        """Upsert records, then delete any existing record from this source not in entries.

        This implements reconciliation: if an external feed stops providing a
        record (e.g., a cancelled class), the local copy is removed. The upsert
        and delete happen in one transaction so the result is atomic.
        """
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            self.upsert(conn, source, entries)
            if entries:
                placeholders = ",".join("?" * len(entries))
                conn.execute(f"DELETE FROM records WHERE source=? AND external_id NOT IN ({placeholders})",
                             (source, *entries.keys()))
            else:
                # Empty entries means the feed provided nothing; clear all.
                conn.execute("DELETE FROM records WHERE source=?", (source,))

    @staticmethod
    def import_changes(conn, source, entries, mode):
        existing = {row["external_id"]: row["payload"] for row in conn.execute(
            "SELECT external_id, payload FROM records WHERE source=?", (source,))}
        changed = {key: record for key, record in entries.items()
                   if existing.get(key) != record.model_dump_json()}
        removed = [key for key in existing if key not in entries] if mode == "replace" else []
        counts = {"imported": sum(key not in existing for key in changed),
                  "updated": sum(key in existing for key in changed),
                  "removed": len(removed), "unchanged": len(entries) - len(changed)}
        preferences = conn.execute("SELECT payload FROM preferences WHERE id=1").fetchone()
        revision = digest(json.dumps([source, mode, sorted(existing.items()),
                                      sorted((key, record.model_dump_json()) for key, record in entries.items()),
                                      preferences[0] if preferences else ""]))
        return revision, changed, removed, counts

    def import_file(self, source, entries, mode, *, preview=False, revision=None, session=None):
        """Preview or commit a user import. Replacement must be explicitly confirmed."""
        with self.tx() as conn:
            conn.execute("BEGIN" if preview else "BEGIN IMMEDIATE")
            if session is not None and not self.session_active(conn, session):
                return None
            current, changed, removed, counts = self.import_changes(conn, source, entries, mode)
            if preview:
                return {**counts, "revision": current}
            if (revision is not None and revision != current) or (mode == "replace" and revision is None):
                return None
            conn.executemany("DELETE FROM records WHERE source=? AND external_id=?",
                             [(source, key) for key in removed])
            self.upsert(conn, source, changed)
            return {**counts, "revision": current}

    def import_week(self, week, entries, *, attempt=None, previous_token=None, new_token=None, session=None):
        """Reconcile by local start date, retaining IDs across shifted portal views."""
        if previous_token is not None and new_token is None:
            raise ValueError("A refreshed connection token is required.")
        if new_token is not None and attempt is None:
            raise ValueError("A connection attempt is required to install a MyCamu session.")
        weeks = week if isinstance(week, dict) else {week: entries}
        days = {date.fromisoformat(key) + timedelta(days=i) for key in weeks for i in range(7)}
        incoming = {}
        for week_key, lessons in weeks.items():
            for key, lesson in lessons.items():
                incoming[key] = (week_key + ":" + key, lesson)
        zone = ZoneInfo("Asia/Kolkata")
        imported = updated = unchanged = 0
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if session is not None and not self.session_active(conn, session):
                return None
            if attempt is not None and not self.active_attempt(conn, "camu", attempt):
                return None
            if new_token is not None:
                synced = datetime.now(timezone.utc).isoformat()
                if previous_token is None:
                    if conn.execute("SELECT 1 FROM connections WHERE provider='camu'").fetchone():
                        return None
                    conn.execute(
                        "INSERT INTO connections (provider, token, synced, error) VALUES ('camu', ?, ?, NULL)",
                        (new_token, synced),
                    )
                else:
                    updated_connection = conn.execute("""
                        UPDATE connections SET token=?, synced=?, error=NULL
                        WHERE provider='camu' AND token=?
                    """, (new_token, synced, previous_token))
                    if updated_connection.rowcount != 1:
                        return None
                conn.execute("DELETE FROM records WHERE source='camu-feed'")
            existing = {}
            stale = []
            rows = conn.execute("""
                SELECT external_id, payload FROM records WHERE source='camu-week' ORDER BY modified DESC
            """)
            for row in rows:
                external_id, payload = row["external_id"], row["payload"]
                prefix, _, key = external_id.partition(":")
                start = json.loads(payload).get("start")
                if start:
                    if datetime.fromisoformat(start).astimezone(zone).date() not in days:
                        continue
                elif prefix not in weeks:
                    continue
                # Legacy keys use the view's start date followed by a stable lesson hash.
                if key in incoming and key not in existing:
                    existing[key] = (external_id, payload)
                else:
                    stale.append((external_id,))
            conn.executemany("DELETE FROM records WHERE source='camu-week' AND external_id=?", stale)
            changes = {}
            for key, (external_id, lesson) in incoming.items():
                if key in existing:
                    external_id, payload = existing[key]
                    if lesson.model_dump_json() == payload:
                        unchanged += 1
                        continue
                    updated += 1
                else:
                    imported += 1
                changes[external_id] = lesson
            self.upsert(conn, "camu-week", changes)
            if attempt is not None:
                self.write_sync(conn, "camu", "success", imported=imported, updated=updated)
        return {"imported": imported, "updated": updated, "unchanged": unchanged}

    def connection(self, provider):
        with self.tx() as conn:
            row = conn.execute("SELECT * FROM connections WHERE provider=?", (provider,)).fetchone()
            return dict(row) if row else None

    def connect(self, provider, token, keep_records=False, *, session=None):
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if session is not None and not self.session_active(conn, session):
                return False
            conn.execute("INSERT OR REPLACE INTO connections VALUES (?, ?, NULL, NULL)", (provider, token))
            conn.execute("DELETE FROM sync_state WHERE provider=?", (provider,))
            if not keep_records:
                for source in provider_sources(provider):
                    conn.execute("DELETE FROM records WHERE source=?", (source,))
        return True

    def install_bennett(self, previous, token, events, synced, *, attempt=None, session=None):
        return self.install_provider_snapshot("bennett", previous, token, {"bennett-feed": events}, synced,
                                              attempt=attempt, session=session)

    def install_provider_snapshot(self, provider, previous, token, feeds, synced, *, attempt=None, session=None):
        imported = updated = 0
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if session is not None and not self.session_active(conn, session):
                return None
            if attempt is not None and not self.active_attempt(conn, provider, attempt):
                return None
            row = conn.execute("SELECT token FROM connections WHERE provider=?", (provider,)).fetchone()
            if (row[0] if row else None) != previous:
                return None
            for source, events in feeds.items():
                existing = {row["external_id"]: row["payload"] for row in conn.execute(
                    "SELECT external_id, payload FROM records WHERE source=?", (source,))}
                for key, record in events.items():
                    if key not in existing:
                        imported += 1
                    elif existing[key] != record.model_dump_json():
                        updated += 1
                conn.executemany("DELETE FROM records WHERE source=? AND external_id=?",
                                 [(source, key) for key in existing if key not in events])
                self.upsert(conn, source, events)
            conn.execute("INSERT OR REPLACE INTO connections VALUES (?, ?, ?, NULL)", (provider, token, synced))
            self.write_sync(conn, provider, "success", imported=imported, updated=updated)
        return {"imported": imported, "updated": updated}

    def disconnect(self, provider):
        with self.tx() as conn:
            conn.execute("DELETE FROM connections WHERE provider=?", (provider,))
            conn.execute("DELETE FROM sync_state WHERE provider=?", (provider,))
            for source in provider_sources(provider):
                conn.execute("DELETE FROM records WHERE source=?", (source,))

    def purge_workspace(self):
        """Delete all workspace records and provider connections.

        This is the backend for a 'clear all local data' option. It removes
        every record and every connection (tokens, sync state), leaving the
        database file and encryption key intact for a fresh start.
        """
        with self.tx() as conn:
            conn.execute("DELETE FROM records")
            conn.execute("DELETE FROM connections")
            conn.execute("DELETE FROM sync_state")
            conn.execute("DELETE FROM dismissed")
            conn.execute("DELETE FROM preferences")
            conn.execute("DELETE FROM oauth_states")
            conn.execute("DELETE FROM sessions")

    def finish_sync(self, provider, old_token, token, feeds, synced, error=None, state=None, *, attempt=None, error_kind=None):
        """Commit refreshed data, counts and final status in one transaction.

        The whole result is published only if the connection is still the one the sync
        started with. When ``state`` is given the sync_state row is written in the same
        transaction, so a disconnect or reconnect cannot be followed by a stale status.
        """
        imported = updated = 0
        if state is not None and attempt is None:
            raise ValueError("A sync attempt is required to publish refresh status.")
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if attempt is not None and not self.active_attempt(conn, provider, attempt):
                return None
            result = conn.execute("""
              UPDATE connections SET token=?, synced=COALESCE(?, synced), error=?
              WHERE provider=? AND token=?
            """, (token, synced, error, provider, old_token))
            if not result.rowcount:
                return None
            for source, entries in feeds.items():
                existing = conn.execute("SELECT external_id, payload FROM records WHERE source=?", (source,)).fetchall()
                existing_payloads = {row["external_id"]: row["payload"] for row in existing}
                removed = [(source, row["external_id"]) for row in existing if row["external_id"] not in entries]
                conn.executemany("DELETE FROM records WHERE source=? AND external_id=?", removed)
                for key, record in entries.items():
                    payload = record.model_dump_json()
                    if key not in existing_payloads:
                        imported += 1
                    elif existing_payloads[key] != payload:
                        updated += 1
                self.upsert(conn, source, entries)
            if state is not None:
                self.write_sync(conn, provider, state, error, imported, updated, error_kind=error_kind)
        return {"imported": imported, "updated": updated}

    def issue_session(self, token):
        with self.tx() as conn:
            conn.execute("DELETE FROM sessions WHERE expires <= ?", (int(time.time()),))
            conn.execute("INSERT INTO sessions VALUES (?, ?)", (digest(token), int(time.time()) + 604800))

    def valid_session(self, token):
        with self.tx() as conn:
            return self.session_active(conn, token)

    @staticmethod
    def session_active(conn, token):
        return bool(conn.execute("SELECT 1 FROM sessions WHERE digest=? AND expires>?",
                                 (digest(token), int(time.time()))).fetchone())

    def revoke_session(self, token):
        with self.tx() as conn:
            session = digest(token)
            conn.execute("DELETE FROM sessions WHERE digest=?", (session,))
            conn.execute("DELETE FROM oauth_states WHERE session=?", (session,))

    def oauth_state(self, state, provider, session, verifier):
        with self.tx() as conn:
            conn.execute("DELETE FROM oauth_states WHERE expires<=?", (int(time.time()),))
            conn.execute("INSERT INTO oauth_states VALUES (?, ?, ?, ?, ?)",
                         (digest(state), provider, digest(session), verifier, int(time.time()) + 600))

    def consume_state(self, state, provider, session):
        with self.tx() as conn:
            return conn.execute("""
              DELETE FROM oauth_states WHERE state=? AND provider=? AND session=? AND expires>?
              RETURNING verifier
            """, (digest(state), provider, digest(session), int(time.time()))).fetchone()

    def recover_interrupted_syncs(self):
        """Mark any run left in 'running' by a previous process as interrupted."""
        with self.tx() as conn:
            conn.execute("""
              UPDATE sync_state SET state='error', error=?, error_kind='unavailable', last_finished=?, attempt_id=NULL
              WHERE state='running'
            """, ("The previous refresh was interrupted; it will retry.", datetime.now(timezone.utc).isoformat()))

    def sync_states(self):
        with self.tx() as conn:
            rows = conn.execute("SELECT * FROM sync_state").fetchall()
            return {row["provider"]: dict(row) for row in rows}

    def sync_summary(self):
        """Lightweight provider status for polling: no records/workspace deserialization."""
        with self.tx() as conn:
            connected = {row["provider"]: row["token"] for row in conn.execute("SELECT provider, token FROM connections")}
            states = {row["provider"]: dict(row) for row in conn.execute("SELECT * FROM sync_state")}
        return connected, states

    def begin_sync(self, provider, *, expected_token=None, session=None):
        """Claim a provider before starting browser, batch or scheduled work."""
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if session is not None and not self.session_active(conn, session):
                return None
            if expected_token is not None and not conn.execute(
                "SELECT 1 FROM connections WHERE provider=? AND token=?", (provider, expected_token)
            ).fetchone():
                return None
            if conn.execute("SELECT 1 FROM sync_state WHERE provider=? AND state='running'", (provider,)).fetchone():
                return None
            attempt = uuid4().hex
            self.write_sync(conn, provider, "running")
            conn.execute("UPDATE sync_state SET attempt_id=? WHERE provider=?", (attempt, provider))
            return attempt

    @staticmethod
    def active_attempt(conn, provider, attempt):
        return conn.execute("SELECT 1 FROM sync_state WHERE provider=? AND state='running' AND attempt_id=?",
                            (provider, attempt)).fetchone() is not None

    def sync_attempt_active(self, provider, attempt, expected_token):
        with self.tx() as conn:
            if not self.active_attempt(conn, provider, attempt):
                return False
            row = conn.execute("SELECT token FROM connections WHERE provider=?", (provider,)).fetchone()
            return bool(row and row["token"] == expected_token)

    def mark_sync(self, provider, state, error=None, imported=None, updated=None, *, attempt=None, error_kind=None):
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if attempt is None or self.active_attempt(conn, provider, attempt):
                self.write_sync(conn, provider, state, error, imported, updated, error_kind=error_kind)

    def restore_sync_state(self, provider, prior, *, attempt):
        """Restore a provider's exact prior sync_state row (or delete it if absent).

        Lets auxiliary read-only calls (such as inbox header fetches) share the
        attempt lock without mutating last_started, last_finished, last_success,
        or counts. No-op if the attempt is no longer active.
        """
        with self.tx() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if not self.active_attempt(conn, provider, attempt):
                return False
            if prior is None:
                conn.execute("DELETE FROM sync_state WHERE provider=?", (provider,))
            else:
                conn.execute("""
                    UPDATE sync_state
                    SET state=?, error=?, error_kind=?, last_started=?, last_finished=?,
                        last_success=?, imported=?, updated=?, attempt_id=NULL
                    WHERE provider=?
                """, (
                    prior["state"], prior["error"], prior.get("error_kind"), prior["last_started"], prior["last_finished"],
                    prior["last_success"], prior["imported"], prior["updated"], provider,
                ))
            return True

    @staticmethod
    def write_sync(conn, provider, state, error=None, imported=None, updated=None, *, error_kind=None):
        now = datetime.now(timezone.utc).isoformat()
        row = conn.execute("SELECT * FROM sync_state WHERE provider=?", (provider,)).fetchone()
        started = row["last_started"] if row else None
        finished = row["last_finished"] if row else None
        success = row["last_success"] if row else None
        count_imported = row["imported"] if row else 0
        count_updated = row["updated"] if row else 0
        stored_kind = error_kind if state in ("error", "needs_sign_in") else None
        if state == "running":
            started = now
        if state in ("success", "error", "needs_sign_in"):
            finished = now
        if state == "success":
            success = now
            if imported is not None:
                count_imported = max(0, int(imported))
            if updated is not None:
                count_updated = max(0, int(updated))
        conn.execute("""
          INSERT INTO sync_state (provider, state, error, error_kind, last_started, last_finished, last_success, imported, updated)
          VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
          ON CONFLICT(provider) DO UPDATE SET state=excluded.state, error=excluded.error,
            error_kind=excluded.error_kind, last_started=excluded.last_started, last_finished=excluded.last_finished,
            last_success=excluded.last_success, imported=excluded.imported, updated=excluded.updated,
            attempt_id=NULL
        """, (provider, state, error, stored_kind, started, finished, success, count_imported, count_updated))
        return now


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def provider_sources(provider):
    return {"google": ("google-calendar", "google-tasks"), "microsoft": ("outlook", "outlook-tasks"),
            "bennett": ("bennett-feed",), "camu": ("camu-feed", "camu-week")}[provider]
