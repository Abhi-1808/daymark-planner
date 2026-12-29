import base64
import hashlib
import json
import os
import re
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote, unquote, urlencode, urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from babel.core import get_global
from cryptography.fernet import Fernet, InvalidToken

from .connectors.camo import (
    CamuError,
    CamuSession,
    fetch_weeks,
    login,
    request_otp,
    verify_otp,
)
from .models import Record
from .transfer import bounds, identity, parse_csv, parse_ics, text_value


class ProviderError(Exception):
    def __init__(self, message, needs_sign_in=False):
        super().__init__(message)
        self.needs_sign_in = needs_sign_in


def is_auth_failure(error):
    """Detect a revoked/expired OAuth grant without logging provider bodies."""
    response = getattr(error, "response", None)
    if response is not None:
        status = response.status_code
        if status == 401:
            return True
        try:
            detail = (response.json() or {}).get("error", "")
        except (ValueError, AttributeError, TypeError):
            detail = ""
        if isinstance(detail, str) and detail in ("invalid_grant", "invalid_token", "unauthorized", "access_denied"):
            return True
    if isinstance(error, ValueError) and str(error) == "Missing access token":
        return True
    return False


def is_resource_auth_failure(error):
    """Only renew for authentication failures. In particular, 403 can mean a quota limit."""
    response = getattr(error, "response", None)
    if response is None:
        return False
    if response.status_code == 401:
        return True
    try:
        payload = response.json() or {}
    except (ValueError, AttributeError, TypeError):
        return False
    detail = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(detail, dict):
        return detail.get("status") == "UNAUTHENTICATED" or detail.get("code") == 401
    return isinstance(detail, str) and detail in ("invalid_token", "unauthorized")


def validate_bennett_url(value):
    try:
        url = urlsplit(value)
    except ValueError:
        raise ProviderError("Paste your Bennett LMS calendar export link.") from None
    if (url.scheme, url.netloc, url.path) != ("https", "lms.bennett.edu.in", "/calendar/export_execute.php") or any(char.isspace() for char in value):
        raise ProviderError("Paste your Bennett LMS calendar export link.")
    if not url.query or url.fragment:
        raise ProviderError("Copy the complete Bennett LMS export link, including the part after the question mark.")


def local_token_key(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        with TemporaryDirectory(dir=path.parent) as temp:
            candidate = Path(temp) / "token-key"
            candidate.touch(mode=0o600)
            candidate.write_bytes(Fernet.generate_key())
            try:
                os.link(candidate, path)
            except FileExistsError:
                pass
        return path.read_bytes()


class Providers:
    def __init__(self, config, store, transport=None):
        if not re.fullmatch(r"[A-Za-z0-9.-]+", config.microsoft_tenant):
            raise RuntimeError("DAYMARK_MICROSOFT_TENANT is invalid")
        self.config = config
        self.store = store
        self.cipher = Fernet(config.key) if config.key else None
        self.locks = {name: threading.Lock() for name in ("google", "microsoft", "bennett", "camu")}
        self.transport = transport
        self.bennett_url = config.bennett_url
        self.camu_pending = {}
        self.camu_attempts = deque()
        self.camu_lock = threading.Lock()
        self.camu_session = None
        if self.bennett_url:
            try:
                validate_bennett_url(self.bennett_url)
            except ProviderError as error:
                raise RuntimeError(f"DAYMARK_BENNETT_ICS is invalid. {error}") from error
        db = config.db
        self.key_path = db.with_name(f"{db.name}.token-key")

    def initialize(self):
        if self.cipher is None and (self.config.google_desktop or self.key_path.is_file()):
            self.cipher = Fernet(local_token_key(self.key_path))

    def save_bennett_feed(self, url):
        validate_bennett_url(url)
        with self.locks["bennett"]:
            self.store.connect("bennett", self.seal_feed(url), keep_records=True)

    def seal_feed(self, url):
        if self.cipher is None:
            self.cipher = Fernet(local_token_key(self.key_path))
        return "feed:" + self.seal(url)

    def connect_camu_session(self, payload, previous_token, attempt):
        try:
            session = CamuSession.from_payload(payload)
        except CamuError as error:
            raise ProviderError(str(error), needs_sign_in=error.status_code == 401) from None
        if self.cipher is None:
            self.cipher = Fernet(local_token_key(self.key_path))
        try:
            weeks, refreshed = fetch_weeks(session.payload())
        except CamuError as error:
            raise ProviderError(str(error), needs_sign_in=error.status_code == 401) from None
        token = "camu:" + self.seal(refreshed)
        counts = self.store.import_week(
            weeks, None, attempt=attempt, previous_token=previous_token, new_token=token,
        )
        if counts is None:
            raise ProviderError("The MyCamu connection changed during sign-in. Try again.")
        return counts

    def camu_start_login(self, email, password):
        """Start a private-API MyCamu sign-in. The password is used in-flight only.

        Returns ``(None, result)`` when MFA is required, or ``(payload, None)``
        when the session is already complete.
        """
        with self.camu_lock:
            now = time.monotonic()
            while self.camu_attempts and now - self.camu_attempts[0] > 300:
                self.camu_attempts.popleft()
            if len(self.camu_attempts) >= 5:
                raise ProviderError("Too many sign-in attempts. Wait a few minutes before trying again.")
            self.camu_attempts.append(now)
            try:
                pending, result = login(email, password)
            except CamuError as error:
                raise ProviderError(str(error), needs_sign_in=error.status_code == 401) from None
            if pending is None:
                return result["payload"], None
            self.camu_pending[pending.challenge] = pending
            return None, result

    def camu_challenge(self, challenge):
        pending = self.camu_pending.get(challenge or "")
        if pending is None:
            raise ProviderError("This sign-in attempt has expired. Enter your credentials again.")
        try:
            pending.check(challenge)
        except CamuError as error:
            self.camu_pending.pop(challenge, None)
            raise ProviderError(str(error), needs_sign_in=error.status_code == 401) from None
        return pending

    def camu_request_otp(self, challenge, method):
        pending = self.camu_challenge(challenge)
        try:
            return request_otp(pending, method)
        except CamuError as error:
            raise ProviderError(str(error), needs_sign_in=error.status_code == 401) from None

    def camu_verify_otp(self, challenge, otp):
        pending = self.camu_challenge(challenge)
        try:
            payload = verify_otp(pending, challenge, otp)
        except CamuError as error:
            raise ProviderError(str(error), needs_sign_in=error.status_code == 401) from None
        finally:
            self.camu_pending.pop(challenge, None)
        return payload

    def verify_bennett(self, url):
        zone = ZoneInfo(self.store.read_preferences()["timezone"])
        try:
            return self.bennett_events(zone, url)
        except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError):
            raise ProviderError("Bennett could not provide a calendar. Try again or use manual import.") from None

    def has_bennett_feed(self, connection):
        return bool(self.bennett_url or (connection and connection["token"].startswith("feed:")))

    def is_connected(self, provider, tokens):
        """Single definition of a usable connection, shared by workspace and sync status.

        ``tokens`` maps provider name to its stored connection token (from sync_summary).
        """
        token = tokens.get(provider)
        if token is None:
            return False
        if provider == "bennett":
            return bool(self.bennett_url or token.startswith("feed:"))
        if provider == "camu":
            return bool(token)
        return True

    def available(self, provider):
        if provider == "bennett":
            return True
        if provider == "camu":
            return bool(self.config.camu_file)
        args = self.oauth_config(provider)
        return bool(self.cipher and args["client_id"] and args["client_secret"])

    def oauth_config(self, provider):
        if provider == "google":
            return {
                "authorize": "https://accounts.google.com/o/oauth2/v2/auth",
                "token": "https://oauth2.googleapis.com/token",
                "client_id": self.config.google_id,
                "client_secret": self.config.google_secret,
                "scope": "openid https://www.googleapis.com/auth/calendar.calendarlist.readonly https://www.googleapis.com/auth/calendar.events.readonly https://www.googleapis.com/auth/tasks.readonly",
            }
        mail_scope = " https://graph.microsoft.com/Mail.ReadBasic" if self.config.microsoft_mail else ""
        authority = f"https://login.microsoftonline.com/{self.config.microsoft_tenant}/oauth2/v2.0"
        return {
            "authorize": f"{authority}/authorize", "token": f"{authority}/token",
            "client_id": self.config.microsoft_id, "client_secret": self.config.microsoft_secret,
            "scope": f"offline_access https://graph.microsoft.com/Calendars.ReadBasic https://graph.microsoft.com/Tasks.Read{mail_scope}",
        }

    def callback(self, provider):
        return f"{self.config.origin}/api/connections/{provider}/callback"

    def authorization(self, provider, state, verifier):
        settings = self.oauth_config(provider)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
        params = {
            "client_id": settings["client_id"], "redirect_uri": self.callback(provider),
            "response_type": "code", "scope": settings["scope"], "state": state,
            "code_challenge_method": "S256", "code_challenge": challenge,
        }
        if provider == "google":
            params.update(access_type="offline", prompt="select_account consent")
        return settings["authorize"] + "?" + urlencode(params)

    def seal(self, token):
        return self.cipher.encrypt(json.dumps(token).encode()).decode()

    def token(self, provider, **params):
        settings = self.oauth_config(provider)
        try:
            with self.client() as client:
                response = client.post(settings["token"], data={
                    "client_id": settings["client_id"], "client_secret": settings["client_secret"], **params,
                })
                response.raise_for_status()
                token = response.json()
            if not token.get("access_token"):
                raise ValueError("Missing access token")
            token["expires_at"] = datetime.now(timezone.utc).timestamp() + int(token.get("expires_in", 3600))
            return token
        except (httpx.HTTPError, ValueError, TypeError, AttributeError) as error:
            raise ProviderError(
                "Provider authorization failed. Reconnect the account to continue syncing.",
                needs_sign_in=is_auth_failure(error),
            ) from error

    def complete(self, provider, code, verifier):
        token = self.token(provider, grant_type="authorization_code", code=code,
                           code_verifier=verifier, redirect_uri=self.callback(provider))
        if not token.get("refresh_token"):
            raise ProviderError("Provider did not issue a refresh token. Allow offline access and reconnect.")
        token.setdefault("scope", self.oauth_config(provider)["scope"])
        keep_records = False
        if provider == "google":
            if not any(self.google_access(token).values()):
                raise ProviderError(
                    "Allow access to events or tasks to import from Google.")
            token["google_sub"] = self.google_subject(token)
            previous = self.store.connection(provider)
            if previous:
                try:
                    old_token = json.loads(
                        self.cipher.decrypt(previous["token"].encode()))
                except (InvalidToken, ValueError, TypeError, AttributeError):
                    old_token = {}
                keep_records = (
                    isinstance(old_token, dict)
                    and old_token.get("google_sub") == token["google_sub"]
                )
        self.store.connect(provider, self.seal(token), keep_records=keep_records)

    def google_subject(self, token):
        try:
            headers = {"Authorization": f"Bearer {token['access_token']}"}
            with self.client(headers=headers) as client:
                response = client.get("https://openidconnect.googleapis.com/v1/userinfo")
                response.raise_for_status()
                identity = response.json()
            subject = identity.get("sub") if isinstance(identity, dict) else None
            if not isinstance(subject, str) or not subject:
                raise ValueError("Google did not return an account subject")
            return subject
        except (
            httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError
        ) as error:
            raise ProviderError(
                "Google could not verify the account. Reconnect and try again."
            ) from error

    def google_access(self, token):
        scopes = set(token.get("scope", self.oauth_config("google")["scope"]).split())
        prefix = "https://www.googleapis.com/auth/"
        return {
            "calendar": prefix + "calendar.events.readonly" in scopes,
            "list": prefix + "calendar.calendarlist.readonly" in scopes,
            "tasks": prefix + "tasks.readonly" in scopes,
        }

    def google_notice(self):
        connection = self.store.connection("google")
        if not connection or not self.cipher:
            return None
        try:
            access = self.google_access(json.loads(self.cipher.decrypt(connection["token"].encode())))
        except (InvalidToken, ValueError, AttributeError):
            return None
        if not access["calendar"]:
            return "Only Tasks is connected. Reconnect Google to include calendar events."
        missing = []
        if not access["list"]:
            missing.append("other calendars")
        if not access["tasks"]:
            missing.append("Tasks")
        return f"Reconnect Google to include {' and '.join(missing)}." if missing else None

    def client(self, **kwargs):
        return httpx.Client(follow_redirects=False, timeout=18, trust_env=False, transport=self.transport, **kwargs)

    def access_token(self, provider, encrypted):
        token = json.loads(self.cipher.decrypt(encrypted.encode()))
        if token["expires_at"] < datetime.now(timezone.utc).timestamp() + 120:
            previous = token
            token = self.token(provider, grant_type="refresh_token", refresh_token=previous["refresh_token"])
            token.setdefault("refresh_token", previous["refresh_token"])
            if "scope" in previous:
                token.setdefault("scope", previous["scope"])
            if "google_sub" in previous:
                token.setdefault("google_sub", previous["google_sub"])
            encrypted = self.seal(token)
        return token, encrypted

    def microsoft_mail(self):
        provider = "microsoft"
        if not self.config.microsoft_mail or not self.available(provider):
            raise ProviderError("Enable Outlook mail headers in .env and reconnect Outlook first.")
        with self.locks[provider]:
            connection = self.store.connection(provider)
            if not connection:
                raise ProviderError("Connect Outlook first.")
            encrypted = connection["token"]
            token, updated = self.access_token(provider, encrypted)
            if updated != encrypted:
                self.store.finish_sync(provider, encrypted, updated, {}, None, connection["error"])
            with self.client(headers={"Authorization": f"Bearer {token['access_token']}"}) as client:
                response = client.get("https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages", params={
                    "$select": "id,subject,from,receivedDateTime", "$top": 25, "$orderby": "receivedDateTime desc",
                })
                response.raise_for_status()
                return [{
                    "id": item["id"], "subject": text_value(item.get("subject"), 200) or "Untitled message",
                    "sender": text_value(((item.get("from") or {}).get("emailAddress") or {}).get("address"), 200),
                    "received": item.get("receivedDateTime"),
                } for item in response.json().get("value", [])]

    def should_skip_automatic(self, provider):
        """Skip automatic refresh when the last run needs a sign-in (no change until reconnect)."""
        if provider == "camu" and self.config.camu_file:
            return False
        state = self.store.sync_states().get(provider, {})
        return state.get("state") == "needs_sign_in"

    def sync(self, provider, attempt=None):
        with self.locks[provider]:
            connection = self.store.connection(provider)
            if not connection or not self.available(provider):
                return
            if provider == "bennett" and not self.has_bennett_feed(connection):
                return
            encrypted = connection["token"]
            updated_token = encrypted
            safe_error = None
            needs_sign_in = False
            if attempt is None:
                attempt = self.store.begin_sync(provider, expected_token=encrypted)
                if attempt is None:
                    return
            elif not self.store.sync_attempt_active(provider, attempt, encrypted):
                return
            try:
                zone = ZoneInfo(self.store.read_preferences()["timezone"])
                if provider == "bennett":
                    url = self.bennett_url
                    if encrypted.startswith("feed:"):
                        if self.cipher is None:
                            raise ProviderError("Add your Bennett export link again to resume syncing.")
                        url = json.loads(self.cipher.decrypt(encrypted.removeprefix("feed:").encode()))
                    if not url:
                        raise ProviderError("Add your Bennett LMS calendar export link again to resume syncing.")
                    feeds = {"bennett-feed": self.bennett_events(zone, url)}
                elif provider == "camu":
                    if self.config.camu_file:
                        with self.config.camu_file.open("rb") as timetable:
                            content = timetable.read(2_000_001)
                        if len(content) > 2_000_000:
                            raise ProviderError("The MyCamu file exceeds 2 MB.")
                        parser = parse_csv if self.config.camu_file.suffix.lower() == ".csv" else parse_ics
                        feeds = {
                            "camu-feed": parser(content, zone, *(("camu",) if parser is parse_ics else ())),
                            "camu-week": {},
                        }
                    else:
                        raise ProviderError(
                            "Automatic MyCamu refresh is disabled pending a supported integration. "
                            "Import an authorized ICS or CSV file instead."
                        )
                else:
                    token, updated_token = self.access_token(provider, encrypted)
                    try:
                        with self.client(headers={"Authorization": f"Bearer {token['access_token']}"}) as client:
                            feeds = self.google(client, zone, self.google_access(token)) if provider == "google" else self.microsoft(client, zone)
                            if provider == "microsoft":
                                scopes = unquote(token.get("scope") or "").lower().split()
                                if any(scope.removeprefix("https://graph.microsoft.com/") in ("tasks.read", "tasks.readwrite") for scope in scopes):
                                    feeds["outlook-tasks"] = self.microsoft_tasks(client)
                    except httpx.HTTPStatusError as error:
                        # A data endpoint rejected the token (revoked or rotated early).
                        # Renew once; provider errors here are classified by the caller.
                        if not is_resource_auth_failure(error):
                            raise
                        renewed = self.token(provider, grant_type="refresh_token",
                                             refresh_token=token.get("refresh_token", ""))
                        renewed.setdefault("refresh_token", token.get("refresh_token", ""))
                        if "scope" in token:
                            renewed.setdefault("scope", token["scope"])
                        if provider == "google" and "google_sub" in token:
                            renewed.setdefault("google_sub", token["google_sub"])
                        updated_token = self.seal(renewed)
                        with self.client(headers={"Authorization": f"Bearer {renewed['access_token']}"}) as client:
                            feeds = self.google(client, zone, self.google_access(renewed)) if provider == "google" else self.microsoft(client, zone)
                            if provider == "microsoft":
                                scopes = unquote(renewed.get("scope") or "").lower().split()
                                if any(scope.removeprefix("https://graph.microsoft.com/") in ("tasks.read", "tasks.readwrite") for scope in scopes):
                                    feeds["outlook-tasks"] = self.microsoft_tasks(client)
            except ProviderError as error:
                safe_error = str(error)
                needs_sign_in = bool(getattr(error, "needs_sign_in", False))
            except httpx.HTTPStatusError as error:
                # The renewed token is still rejected: the grant no longer authorizes
                # these scopes, so pause automatic retries until the user reconnects.
                safe_error = ("Provider authorization failed. Reconnect the account to continue syncing."
                              if is_resource_auth_failure(error)
                              else "Sync failed. Your previous data is still available. Check the connection and try again.")
                needs_sign_in = is_resource_auth_failure(error)
            except (httpx.HTTPError, KeyError, ValueError, InvalidToken, TypeError, AttributeError, OverflowError, OSError):
                safe_error = "Sync failed. Your previous data is still available. Check the connection and try again."
            except Exception:
                self.store.mark_sync(provider, "error", "Unexpected error while refreshing.", attempt=attempt)
                raise
            now = datetime.now(timezone.utc).isoformat()
            state = "success" if not safe_error else ("needs_sign_in" if needs_sign_in else "error")
            try:
                self.store.finish_sync(provider, encrypted, updated_token, feeds if not safe_error else {},
                                       now if not safe_error else None, safe_error, state=state)
            except Exception:
                self.store.mark_sync(provider, "error", "The refresh could not be saved.", attempt=attempt)
                raise

    def bennett_events(self, zone, url):
        validate_bennett_url(url)
        with self.client() as client, client.stream("GET", url) as response:
            response.raise_for_status()
            payload = bytearray()
            for chunk in response.iter_bytes():
                payload.extend(chunk)
                if len(payload) > 2_000_000:
                    raise ProviderError("The Bennett calendar exceeds 2 MB.")
        return parse_ics(bytes(payload), zone, "bennett-lms")

    @staticmethod
    def pages(client, url, params=None, item_key="items"):
        host = urlsplit(url).netloc
        for _ in range(100):
            response = client.get(url, params=params)
            response.raise_for_status()
            payload = response.json()
            yield from payload.get(item_key, ())
            if payload.get("@odata.nextLink"):
                url, params = payload["@odata.nextLink"], None
                target = urlsplit(url)
                if target.scheme != "https" or target.netloc != host:
                    raise ProviderError("Provider returned an invalid pagination URL.")
            elif payload.get("nextPageToken"):
                params = {**(params or {}), "pageToken": payload["nextPageToken"]}
            else:
                return
        raise ProviderError("Provider returned too many pages. No changes were applied.")

    def google(self, client, zone, access):
        if not access["calendar"] and not access["tasks"]:
            raise ProviderError("Reconnect Google and allow access to events or tasks.")
        # Publish both sources together so a changed account never inherits old rows.
        return {
            "google-calendar": self.google_events(client, zone, access["list"]) if access["calendar"] else {},
            "google-tasks": self.google_tasks(client) if access["tasks"] else {},
        }

    def google_events(self, client, zone, list_calendars):
        start, end = bounds(zone)
        api = "https://www.googleapis.com/calendar/v3"
        calendars = (self.pages(client, f"{api}/users/me/calendarList", {"minAccessRole": "reader"})
                     if list_calendars else [{"id": "primary"}])
        events = {}
        for calendar in calendars:
            calendar_id = quote(calendar["id"], safe="")
            for event in self.pages(client, f"{api}/calendars/{calendar_id}/events", {
                "timeMin": start.isoformat(), "timeMax": end.isoformat(),
                "singleEvents": "true", "maxResults": 2500,
            }):
                if event.get("status") == "cancelled":
                    continue
                first, last = event["start"], event["end"]
                events[identity(calendar_id, event["id"])] = event_record(
                    event.get("summary"), first.get("dateTime", first.get("date")),
                    last.get("dateTime", last.get("date")), event.get("location"),
                    event.get("transparency") != "transparent",
                )
        return events

    def google_tasks(self, client):
        task_lists = self.pages(client, "https://tasks.googleapis.com/tasks/v1/users/@me/lists", {"maxResults": 100})
        tasks = {}
        for task_list in task_lists:
            list_id = quote(task_list["id"], safe="")
            for task in self.pages(client, f"https://tasks.googleapis.com/tasks/v1/lists/{list_id}/tasks", {
                "maxResults": 100, "showCompleted": "true", "showHidden": "true",
            }):
                if task.get("deleted"):
                    continue
                tasks[identity(list_id, task["id"])] = Record(
                    kind="task", title=text_value(task.get("title"), 200) or "Untitled task",
                    notes=text_value(task.get("notes"), 10000),
                    due=task["due"][:10] if task.get("due") else None,
                    done=task.get("status") == "completed",
                )
        return tasks

    def microsoft(self, client, zone):
        start, end = bounds(zone)
        base = "https://graph.microsoft.com/v1.0"
        client.headers["Prefer"] = 'outlook.timezone="UTC", IdType="ImmutableId"'
        outlook = {}
        calendars = self.pages(client, f"{base}/me/calendars", {"$select": "id"}, item_key="value")
        for calendar in calendars:
            calendar_id = quote(calendar["id"], safe="")
            events = self.pages(client, f"{base}/me/calendars/{calendar_id}/calendarView", {
                "startDateTime": start.isoformat(), "endDateTime": end.isoformat(), "$top": 200,
                "$select": "id,subject,start,end,location,isAllDay,isCancelled,showAs,originalStartTimeZone,originalEndTimeZone",
            }, item_key="value")
            for event in events:
                if event.get("isCancelled"):
                    continue
                first = graph_time(event["start"], event.get("isAllDay"), event.get("originalStartTimeZone"), zone)
                last = graph_time(event["end"], event.get("isAllDay"), event.get("originalEndTimeZone"), zone)
                outlook[identity(calendar_id, event["id"])] = event_record(
                    event.get("subject"), first, last, (event.get("location") or {}).get("displayName"),
                    event.get("showAs") != "free",
                )
        return {"outlook": outlook}

    def microsoft_tasks(self, client):
        base = "https://graph.microsoft.com/v1.0/me/todo/lists"
        tasks = {}
        for task_list in self.pages(client, base, item_key="value"):
            list_id = quote(task_list["id"], safe="")
            for task in self.pages(client, f"{base}/{list_id}/tasks", {"$top": 100}, item_key="value"):
                due = (task.get("dueDateTime") or {}).get("dateTime")
                tasks[identity(list_id, task["id"])] = Record(
                    kind="task", title=text_value(task.get("title"), 200) or "Untitled task",
                    notes=text_value((task.get("body") or {}).get("content"), 10000),
                    due=due[:10] if due else None, done=task.get("status") == "completed",
                )
        return tasks


def graph_time(value, all_day, original_zone, fallback_zone):
    instant = datetime.fromisoformat(value["dateTime"])
    if not instant.tzinfo:
        instant = instant.replace(tzinfo=timezone.utc)
    if all_day:
        try:
            zone = ZoneInfo(get_global("windows_zone_mapping").get(original_zone, original_zone))
        except (ZoneInfoNotFoundError, ValueError, TypeError):
            zone = fallback_zone
        return instant.astimezone(zone).date().isoformat()
    return instant.isoformat()


def event_record(title, first, last, location, busy):
    if first == last:
        offset = timedelta(minutes=1) if len(first) > 10 else timedelta(days=1)
        last = (datetime.fromisoformat(first) + offset).isoformat()
        if len(first) == 10:
            last = last[:10]
    return Record(kind="event", title=text_value(title, 200) or "Untitled event",
                  start=first, end=last, location=text_value(location, 200), busy=busy, color="blue")
