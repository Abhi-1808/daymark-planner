import asyncio
import logging
import secrets
import threading
import time
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import httpx
from cryptography.fernet import InvalidToken
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import campus
from .backup import WorkspaceBackup
from .config import ROOT, Settings
from .demo import demo_records
from .models import Input, Preferences, Record
from .providers import ProviderError, Providers
from .store import Store, digest, provider_sources
from .transfer import parse_csv, parse_ics, write_csv

Provider = Literal["google", "microsoft", "bennett", "camu"]
CampusSource = Literal["bennett-lms", "camu", "csv", "ics", "demo"]
COOKIE = "daymark_session"
DIST = ROOT / "frontend" / "dist"
MAX_UPLOAD = 2_000_000
MAX_BACKUP = 50_000_000
CAMU_DISABLED_MESSAGE = (
    "Automatic MyCamu sign-in and session refresh are disabled pending a supported integration. "
    "Saved sessions are not used and existing timetable data is retained. "
    "Import an authorized ICS or CSV timetable, or configure DAYMARK_CAMU_FILE."
)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=1024)


class StudyPlan(Input):
    revision: str = Field(min_length=64, max_length=64)
    created: int = Field(gt=0)
    blocks: list[Record] = Field(min_length=1, max_length=150)


class Duplicate(Input):
    revision: str = Field(min_length=64, max_length=64)
    mate: str = Field(min_length=1, max_length=64)
    expected: str = Field(min_length=1, max_length=4096)


class ConnectionStart(Input):
    subscription_url: str = Field(min_length=1, max_length=4096)


class DesktopOutlookStart(Input):
    account: str = Field(default="", max_length=320)


def create_app(config=None, transport=None):
    cfg = config or Settings()
    store = Store(cfg.db)
    providers = Providers(cfg, store, transport)
    hostname = urlsplit(cfg.origin).hostname
    attempts = deque()
    auth_lock = threading.Lock()
    school_lock = asyncio.Lock()
    desktop = not cfg.secure and hostname in ("localhost", "127.0.0.1", "::1") and campus.browser_available()

    def local_desktop(request):
        return bool(desktop and request.client and request.client.host in ("127.0.0.1", "::1"))

    @asynccontextmanager
    async def lifespan(_app):
        with store.workspace_lock():
            store.init()
            store.recover_interrupted_syncs()
            providers.initialize()
            for name, locator in (("bennett", cfg.bennett_url), ("camu", cfg.camu_file)):
                if locator and not store.connection(name):
                    store.connect(name, digest(str(locator)), keep_records=name == "camu")

            async def periodic():
                while True:
                    for provider in providers.locks:
                        try:
                            if await asyncio.to_thread(providers.should_skip_automatic, provider):
                                continue
                            await asyncio.to_thread(providers.sync, provider)
                        except Exception:
                            # One provider failing must not stop the others or the loop.
                            # The sync attempt owns its status. It may already have been disconnected.
                            logging.getLogger(__name__).warning("Automatic refresh failed for %s", provider)
                    await asyncio.sleep(cfg.sync_seconds)

            task = asyncio.create_task(periodic()) if cfg.sync_seconds else None
            try:
                yield
            finally:
                if task:
                    task.cancel()
                    with suppress(asyncio.CancelledError):
                        await task

    app = FastAPI(title="Daymark", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[hostname])

    @app.middleware("http")
    async def headers(request, call_next):
        if request.url.path.startswith("/api/") and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            if request.headers.get("origin") != cfg.origin:
                return JSONResponse({"detail": "Request origin does not match DAYMARK_ORIGIN"}, status_code=403)
        response = await call_next(request)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if request.headers.get("host") == urlsplit(cfg.origin).netloc and DIST.is_dir():
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
            )
        return response

    @app.exception_handler(RequestValidationError)
    async def validation(_request, error):
        issue = error.errors()[0]
        fields = ".".join(str(part) for part in issue["loc"][1:])
        return JSONResponse({"detail": f"{fields + ': ' if fields else ''}{issue['msg']}"}, status_code=422)

    def session_key(token):
        return digest(cfg.password + "\0" + token)

    def issue(response):
        token = secrets.token_urlsafe(32)
        store.issue_session(session_key(token))
        response.set_cookie(COOKIE, token, max_age=604800, httponly=True, secure=cfg.secure, samesite="lax")
        return token

    def require(request: Request, response: Response):
        token = request.cookies.get(COOKIE, "")
        if token and store.valid_session(session_key(token)):
            return session_key(token)
        if not cfg.password:
            return session_key(issue(response))
        raise HTTPException(401, "Sign in to Daymark")

    secure = [Depends(require)]

    @app.post("/api/login")
    def login(body: Login, response: Response):
        with auth_lock:
            now = time.monotonic()
            while attempts and now - attempts[0] > 60:
                attempts.popleft()
            if len(attempts) >= 8:
                raise HTTPException(429, "Too many attempts. Try again in a minute.")
            if cfg.password and not secrets.compare_digest(digest(body.password), digest(cfg.password)):
                attempts.append(now)
                raise HTTPException(401, "Incorrect password")
            attempts.clear()
        issue(response)
        return {"ok": True}

    @app.post("/api/logout", dependencies=secure)
    def logout(request: Request, response: Response, purge: bool = False):
        """Log out and optionally purge all local data.

        When purge=true, deletes all workspace records and provider connections
        (but not the database file itself or the encryption key). This is for
        users who want a clean slate without manually clearing each source.
        """
        store.revoke_session(session_key(request.cookies.get(COOKIE, "")))
        if purge:
            store.purge_workspace()
        response.delete_cookie(COOKIE)
        return {"ok": True, "purged": purge}

    def status(snapshot):
        states = snapshot["connections"]
        connected_tokens = {name: state.get("token") for name, state in states.items() if state.get("token")}
        sync_states = store.sync_states()
        by_source = defaultdict(Counter)
        for record in snapshot["records"]:
            by_source[record["source"]][record["kind"]] += 1

        result = {}
        for name in providers.locks:
            sources = provider_sources(name)
            available = providers.available(name)
            configured = providers.has_bennett_feed(store.connection(name)) if name == "bennett" else available
            connected = providers.is_connected(name, connected_tokens)
            state = states.get(name) if connected else None
            synced = state.get("synced") if connected else None
            error = state.get("error") if connected else None
            sync = sync_states.get(name, {})
            if sync.get("state"):
                error = (sync.get("error") or error) if connected else error
            result[name] = {
                "available": available, "configured": configured, "connected": connected, "synced": synced, "error": error,
                "state": "failed" if error else "ready" if synced else "importing" if connected else "disconnected",
                "sync_state": sync.get("state", "idle"), "sync_error": sync.get("error"),
                "error_kind": sync.get("error_kind"),
                "last_started": sync.get("last_started"), "last_finished": sync.get("last_finished"),
                "last_success": sync.get("last_success"),
                "imported": sync.get("imported", 0), "updated": sync.get("updated", 0),
                "counts": {source: sum(by_source[source].values()) for source in sources},
                "totals": {kind: sum(by_source[source][kind] for source in sources)
                           for kind in ("event", "task", "course", "attendance")},
            }
        camu = states.get("camu")
        if camu and str(camu.get("token") or "").startswith("camu:") and not cfg.camu_file:
            result["camu"]["notice"] = CAMU_DISABLED_MESSAGE
        return result

    @app.get("/api/workspace/revision", dependencies=secure)
    def workspace_revision():
        """Lightweight poll: a change token without record payloads.

        The client compares this against its cached token and only requests the
        full `/api/workspace` when it changed. Keeps the 30-second poll cheap on
        large workspaces (records, connections, sync state all folded in).
        """
        return {"revision": store.revision()}

    @app.get("/api/workspace", dependencies=secure)
    def workspace(request: Request):
        snapshot = store.snapshot(with_connections=True)
        connections = status(snapshot)
        connections["bennett"]["browser"] = local_desktop(request)
        if connections["google"]["state"] == "ready":
            connections["google"]["notice"] = providers.google_notice()
        if connections["microsoft"]["connected"]:
            access = providers.microsoft_connection_access()
            connections["microsoft"]["access"] = access
            connections["microsoft"]["notice"] = providers.microsoft_notice(access)
        connections["microsoft"]["shared_calendars"] = cfg.microsoft_shared_calendars
        connections["microsoft"]["mode"] = providers.microsoft_mode()
        local = not cfg.secure and request.client and request.client.host in ("127.0.0.1", "::1")
        connections["microsoft"]["desktop"] = providers.desktop_outlook_status() if local else {
            "supported": False, "installed": False,
        }
        connections["microsoft"]["graph_available"] = providers.oauth_available("microsoft")
        return {**snapshot, "connections": connections, "protected": bool(cfg.password), "outlook_mail": cfg.microsoft_mail,
                "revision_token": store.revision()}

    @app.post("/api/records", status_code=201, dependencies=secure)
    def create(body: Record):
        return store.save(body)

    @app.put("/api/records/{record_id}", dependencies=secure)
    def update(record_id: str, body: Record):
        if record := store.save(body, record_id):
            return record
        raise HTTPException(404, "Editable record not found")

    @app.delete("/api/records/{record_id}", dependencies=secure)
    def delete(record_id: str):
        if not store.delete(record_id):
            raise HTTPException(404, "Editable record not found")
        return {"ok": True}

    @app.put("/api/preferences", dependencies=secure)
    def preferences(body: Preferences):
        return store.preferences(body)

    @app.post("/api/plan", dependencies=secure)
    def plan(body: StudyPlan):
        if not 0 <= time.time() - body.created / 1000 <= 305:
            raise HTTPException(409, "The preview expired. Generate a fresh plan.")
        previous = ""
        for block in sorted(body.blocks, key=lambda item: item.start or ""):
            if block.kind != "event" or block.category != "study" or block.repeat != "none":
                raise HTTPException(422, "A plan can only add one-time study blocks")
            if len(block.start) == 10 or datetime.fromisoformat(block.start) < datetime.now(timezone.utc):
                raise HTTPException(409, "A proposed block has already started. Generate a fresh preview.")
            if block.start < previous:
                raise HTTPException(422, "Study blocks must not overlap")
            previous = block.end
        if not store.add_plan(body.revision, body.blocks):
            raise HTTPException(409, "Your workspace changed. Generate a fresh preview.")
        return {"count": len(body.blocks)}

    @app.put("/api/duplicates/{record_id}", dependencies=secure)
    def dismiss(record_id: str, body: Duplicate):
        if not store.dismiss(body.revision, record_id, body.mate, body.expected):
            raise HTTPException(409, "The suggested match changed. Refresh and review it again.")
        return {"ok": True}

    @app.delete("/api/duplicates/{record_id}", dependencies=secure)
    def restore(record_id: str):
        store.restore(record_id)
        return {"ok": True}

    @app.post("/api/import/camu-weeks")
    def import_camu_weeks(weeks: list[dict], session: str = Depends(require)):
        """Import one or more validated MyCamu week views (same shape as the browser capture)."""
        if not 1 <= len(weeks) <= 12:
            raise HTTPException(422, "Provide between 1 and 12 timetable weeks")
        try:
            parsed = campus.validated_weeks(campus.parse_week(view) for view in weeks)
        except ProviderError as error:
            raise HTTPException(422, str(error)) from None
        attempt = store.begin_sync("camu", session=session)
        if attempt is None:
            raise HTTPException(409, "A MyCamu import is already running.")
        try:
            counts = store.import_week(parsed, None, attempt=attempt, session=session)
        except Exception:
            store.mark_sync("camu", "error", "The timetable could not be saved.", attempt=attempt)
            raise
        if counts is None:
            store.mark_sync("camu", "error", "The timetable import ended before completion.", attempt=attempt)
            raise HTTPException(409, "This timetable import was superseded.")
        totals = Counter(record.kind for entries in parsed.values() for record in entries.values())
        count = sum(len(entries) for entries in parsed.values())
        return {"count": count, "weeks": sorted(parsed), "totals": dict(totals),
                "imported": counts["imported"], "updated": counts["updated"],
                "unchanged": counts["unchanged"]}

    @app.post("/api/import/{source}")
    async def import_file(source: CampusSource, request: Request, format: Literal["csv", "ics"], preview: bool = False,
                          mode: Literal["merge", "replace"] = "merge", revision: str | None = None,
                          session: str = Depends(require)):
        """Preview or commit an explicit merge or full-source replacement."""
        if source == "demo":
            raise HTTPException(400, "Use the sample data action")
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_UPLOAD:
                raise HTTPException(413, "Choose a file smaller than 2 MB")
        zone = ZoneInfo((await asyncio.to_thread(store.read_preferences))["timezone"])
        try:
            entries = await asyncio.to_thread(parse_csv if format == "csv" else parse_ics, bytes(data), zone,
                                               *((source,) if format == "ics" else ()))
        except (ValueError, TypeError, KeyError, OverflowError, UnicodeError) as error:
            details = str(error) if format == "csv" and str(error).startswith("CSV") else "Check the file format and required fields."
            raise HTTPException(422, details) from None
        totals = dict(Counter(record.kind for record in entries.values()))
        count = len(entries)
        result = await asyncio.to_thread(store.import_file, source, entries, mode,
                                         preview=preview, revision=revision, session=session)
        if result is None:
            raise HTTPException(409, "The workspace or import changed. Review the file again before importing.")
        return {"count": count, "totals": totals, "preview": preview, **result}

    @app.delete("/api/import/{source}", dependencies=secure)
    def clear_import(source: CampusSource | Literal["camu-week"]):
        store.clear_import(source)
        return {"ok": True}

    @app.post("/api/demo", dependencies=secure)
    def demo():
        entries = demo_records(store.read_preferences()["timezone"])
        store.import_records("demo", entries)
        return {"count": len(entries)}

    @app.get("/api/export.csv", dependencies=secure)
    def export():
        body = write_csv(store.snapshot()["records"]).encode("utf-8-sig")
        return Response(body, media_type="text/csv",
                        headers={"Content-Disposition": 'attachment; filename="daymark.csv"'})

    @app.get("/api/backup.json", dependencies=secure)
    def backup():
        return JSONResponse(store.backup(), headers={"Content-Disposition": 'attachment; filename="daymark-backup.json"'})

    @app.post("/api/backup")
    async def restore_backup(request: Request, session: str = Depends(require)):
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > MAX_BACKUP:
                raise HTTPException(413, "Choose a backup smaller than 50 MB.")
        try:
            backup = WorkspaceBackup.model_validate_json(bytes(data))
        except (ValueError, TypeError, OverflowError):
            raise HTTPException(422, "Choose a valid Daymark workspace backup.") from None
        if not await asyncio.to_thread(store.restore_backup, backup, session=session):
            raise HTTPException(409, "Restore requires an empty workspace with no connected accounts or running imports.")
        return {"count": len(backup.records)}

    @app.post("/api/connections/camu/browser", dependencies=secure)
    def camu_browser_disabled():
        raise HTTPException(410, CAMU_DISABLED_MESSAGE)

    @app.post("/api/connections/microsoft/desktop")
    def outlook_desktop(request: Request, body: DesktopOutlookStart | None = None, session: str = Depends(require)):
        if cfg.secure or not request.client or request.client.host not in ("127.0.0.1", "::1"):
            raise HTTPException(403, "Classic Outlook can only connect from Daymark on the same computer.")
        try:
            providers.connect_desktop_outlook(body.account.strip() if body else "", session=session)
        except ProviderError as error:
            raise HTTPException(422, str(error)) from None
        return status(store.snapshot(with_connections=True))["microsoft"]

    @app.post("/api/connections/{provider}/browser")
    async def school_browser(provider: Literal["bennett"], request: Request, session: str = Depends(require)):
        if not local_desktop(request):
            raise HTTPException(403, "School sign-in needs the local Daymark desktop app.")
        if school_lock.locked():
            raise HTTPException(409, "Finish the open school sign-in first.")

        async with school_lock:
            previous = await asyncio.to_thread(store.connection, provider)
            cancelled = threading.Event()
            attempt = await asyncio.to_thread(store.begin_sync, provider, session=session)
            if attempt is None:
                raise HTTPException(409, "A refresh is already running for this source.")

            async def watch():
                while not cancelled.is_set():
                    if await request.is_disconnected():
                        cancelled.set()
                        break
                    await asyncio.sleep(0.5)

            watcher = asyncio.create_task(watch())
            try:
                result = await asyncio.to_thread(campus.school_import, provider, cancelled)
                entries = await asyncio.to_thread(providers.verify_bennett, result)
                if cancelled.is_set() or not await asyncio.to_thread(store.valid_session, session):
                    raise HTTPException(409, "School sign-in ended. No changes were made.")
                token = await asyncio.to_thread(providers.seal_feed, result)
                counts = await asyncio.to_thread(store.install_bennett, previous and previous["token"], token,
                                                 entries, datetime.now(timezone.utc).isoformat(),
                                                 attempt=attempt, session=session)
                totals = Counter(record.kind for record in entries.values())
                if counts is None:
                    raise HTTPException(409, "The connection changed during sign-in. Try again.")
                return {"totals": dict(totals)}
            except ProviderError as error:
                if attempt is not None:
                    await asyncio.to_thread(store.mark_sync, provider, "error", str(error), attempt=attempt)
                raise HTTPException(422, str(error)) from None
            except (Exception, asyncio.CancelledError):
                if attempt is not None:
                    await asyncio.to_thread(store.mark_sync, provider, "error",
                                            "School sign-in ended unexpectedly.", attempt=attempt)
                raise
            finally:
                cancelled.set()
                watcher.cancel()
                with suppress(asyncio.CancelledError):
                    await watcher

    @app.post("/api/connections/camu/login", dependencies=secure)
    def camu_login_disabled():
        raise HTTPException(410, CAMU_DISABLED_MESSAGE)

    @app.post("/api/connections/camu/otp/request", dependencies=secure)
    def camu_otp_request_disabled():
        raise HTTPException(410, CAMU_DISABLED_MESSAGE)

    @app.post("/api/connections/camu/otp/verify", dependencies=secure)
    def camu_otp_verify_disabled():
        raise HTTPException(410, CAMU_DISABLED_MESSAGE)

    @app.post("/api/connections/{provider}/start")
    def connect(provider: Provider, background: BackgroundTasks, onboarding: bool = False,
                body: ConnectionStart | None = None, session: str = Depends(require)):
        if body is not None:
            if provider != "bennett":
                raise HTTPException(422, "Use a subscription link for Bennett LMS.")
            try:
                providers.save_bennett_feed(body.subscription_url, session=session)
            except ProviderError as error:
                headers = {"X-Daymark-Error-Kind": error.error_kind} if error.error_kind else None
                raise HTTPException(422, str(error), headers=headers) from None
            return {"url": None}
        if provider == "camu" and not cfg.camu_file:
            raise HTTPException(503, CAMU_DISABLED_MESSAGE)
        if not (providers.oauth_available(provider) if provider == "microsoft" else providers.available(provider)):
            raise HTTPException(503, "This account connection hasn't been set up on this device yet.")
        if provider in ("bennett", "camu"):
            connection = store.connection(provider)
            if provider == "bennett" and not providers.has_bennett_feed(connection):
                raise HTTPException(422, "Add your Bennett LMS calendar export link first.")
            if not connection:
                locator = cfg.bennett_url if provider == "bennett" else cfg.camu_file
                store.connect(provider, digest(str(locator)), keep_records=provider == "camu")
            background.add_task(providers.sync, provider)
            return {"url": None}
        state = ("welcome." if onboarding else "") + secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(64)
        store.oauth_state(state, provider, session, verifier)
        return {"url": providers.authorization(provider, state, verifier)}

    @app.get("/api/connections/{provider}/callback")
    def callback(provider: Provider, background: BackgroundTasks, state: str = "", code: str = "",
                 error: str = "", session: str = Depends(require)):
        if provider in ("bennett", "camu") or not providers.oauth_available(provider) or len(state) > 100:
            raise HTTPException(400, "Invalid provider callback")
        onboarding = state.startswith("welcome.")

        def return_to_workspace(outcome):
            target = f"/?connection={outcome}&provider={provider}#connect" if onboarding else f"/?connection={outcome}#settings"
            return RedirectResponse(target, status_code=303)

        stored = store.consume_state(state, provider, session)
        if stored is None:
            if onboarding:
                return return_to_workspace("expired")
            raise HTTPException(400, "That sign-in timed out. Return to Daymark and try again.")
        if error or not code or len(code) > 4096:
            return return_to_workspace("declined")
        try:
            providers.complete(provider, code, stored["verifier"], session=session)
        except ProviderError:
            return return_to_workspace("failed")
        background.add_task(providers.sync, provider)
        return return_to_workspace("connected")

    @app.get("/api/outlook/callback")
    def legacy_microsoft_callback(background: BackgroundTasks, state: str = "", code: str = "",
                                  error: str = "", session: str = Depends(require)):
        if not cfg.microsoft_public_client or cfg.microsoft_callback_path != "/api/outlook/callback":
            raise HTTPException(400, "Invalid provider callback")
        return callback("microsoft", background, state, code, error, session)

    @app.get("/api/sync/status", dependencies=secure)
    def sync_status():
        tokens, states = store.sync_summary()
        sources = [{
            "name": name, "sync_state": states.get(name, {}).get("state", "idle"),
            "error": states.get(name, {}).get("error"),
            "error_kind": states.get(name, {}).get("error_kind"),
            "last_started": states.get(name, {}).get("last_started"),
            "last_finished": states.get(name, {}).get("last_finished"),
            "last_success": states.get(name, {}).get("last_success"),
            "imported": states.get(name, {}).get("imported", 0),
            "updated": states.get(name, {}).get("updated", 0),
            "connected": providers.is_connected(name, tokens),
        } for name in providers.locks]
        busy = any(item["sync_state"] == "running" for item in sources)
        return {"interval_seconds": cfg.sync_seconds, "busy": busy, "sources": sources}

    @app.post("/api/connections/{provider}/sync", dependencies=secure)
    def sync(provider: Provider):
        connection = store.connection(provider)
        if provider == "camu" and not cfg.camu_file:
            raise HTTPException(503, CAMU_DISABLED_MESSAGE)
        if not providers.available(provider) or not connection:
            raise HTTPException(409, "Connect the source first")
        if provider == "bennett" and not providers.has_bennett_feed(connection):
            raise HTTPException(409, "Add your Bennett LMS calendar export link first.")
        providers.sync(provider)
        return status(store.snapshot(with_connections=True))[provider]

    @app.get("/api/outlook/mail", dependencies=secure)
    def outlook_mail():
        try:
            return providers.microsoft_mail()
        except ProviderError as error:
            headers = {"X-Daymark-Error-Kind": error.error_kind} if error.error_kind else None
            raise HTTPException(409, str(error), headers=headers) from None
        except (httpx.HTTPError, KeyError, ValueError, InvalidToken):
            raise HTTPException(502, "Could not read Outlook headers. Check consent and reconnect.") from None

    @app.delete("/api/connections/{provider}", dependencies=secure)
    def disconnect(provider: Provider):
        store.disconnect(provider)
        return {"ok": True}

    if DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")
        @app.get("/{path:path}", include_in_schema=False)
        def frontend(path: str):
            if path.startswith("api/"):
                raise HTTPException(404)
            if path in {"sw.js", "manifest.webmanifest", "daymark.svg", "icon-192.png", "icon-512.png"}:
                return FileResponse(DIST / path, headers={"Cache-Control": "no-cache"})
            if path:
                raise HTTPException(404)
            return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
    else:
        @app.get("/")
        def missing_build():
            return {"detail": "Run npm --prefix frontend ci and npm --prefix frontend run build."}

    return app


app = create_app()
