import base64
import hashlib
import json
import os
import re
import sys
import threading
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from html.parser import HTMLParser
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
from .connectors.outlook_desktop import DesktopOutlookError, classic_outlook_installed, desktop_request
from .connectors.outlook_desktop_worker import bennett_address
from .models import Record, as_day
from .transfer import bounds, identity, parse_csv, parse_ics, text_value


class ProviderError(Exception):
    def __init__(self, message, needs_sign_in=False, error_kind=None):
        super().__init__(message)
        self.needs_sign_in = needs_sign_in
        self.error_kind = error_kind if error_kind is not None else ("auth" if needs_sign_in else None)


RATE_LIMIT_REASONS = frozenset({
    "rateLimitExceeded",
    "userRateLimitExceeded",
    "dailyLimitExceeded",
    "quotaExceeded",
    "TooManyRequests",
    "activityLimitExceeded",
})


def is_rate_limit_error(error):
    """Detect HTTP 429 or structured quota/rate-limit error bodies."""
    response = getattr(error, "response", None)
    if response is None:
        return False
    if response.status_code == 429:
        return True
    if response.status_code != 403:
        return False
    try:
        payload = response.json() or {}
    except (ValueError, AttributeError, TypeError):
        return False
    detail = payload.get("error") if isinstance(payload, dict) else None
    if isinstance(detail, dict):
        code = detail.get("code")
        if code in RATE_LIMIT_REASONS or detail.get("status") == "RESOURCE_EXHAUSTED":
            return True
        errors = detail.get("errors")
        if isinstance(errors, list):
            return any(isinstance(item, dict) and item.get("reason") in RATE_LIMIT_REASONS for item in errors)
    return isinstance(detail, str) and detail in RATE_LIMIT_REASONS


def classify_http_error(error):
    """Return (error_kind, needs_sign_in, safe_message) from structured HTTP status/body."""
    if is_resource_auth_failure(error):
        return ("auth", True, "Provider authorization failed. Reconnect the account to continue syncing.")
    if is_rate_limit_error(error):
        return ("rate_limit", False, "Provider rate limit reached. Your previous data is still available. Try again shortly.")
    response = getattr(error, "response", None)
    if response is not None and 500 <= response.status_code <= 599:
        return ("unavailable", False, "The provider is temporarily unavailable. Your previous data is still available. Try again later.")
    return ("unknown", False, "Sync failed. Your previous data is still available. Check the connection and try again.")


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
        if self.cipher is None and (
            self.config.google_desktop or self.config.microsoft_public_client or self.key_path.is_file()
        ):
            self.cipher = Fernet(local_token_key(self.key_path))

    def _saved_bennett_url(self, connection):
        if not connection:
            return None
        token = connection["token"]
        if token.startswith("feed:"):
            if self.cipher is None:
                return None
            try:
                decoded = json.loads(self.cipher.decrypt(token.removeprefix("feed:").encode()))
                return decoded if isinstance(decoded, str) and decoded else None
            except (InvalidToken, ValueError, TypeError, UnicodeDecodeError):
                return None
        return self.bennett_url or None

    def save_bennett_feed(self, url, *, session=None):
        validate_bennett_url(url)
        with self.locks["bennett"]:
            previous = self.store.connection("bennett")
            saved_url = self._saved_bennett_url(previous)
            is_replacement = bool(saved_url and url != saved_url)
            prior = self.store.sync_states().get("bennett")
            if prior is not None and prior.get("state") == "running":
                prior = None
            attempt = self.store.begin_sync("bennett", session=session)
            if attempt is None:
                raise ProviderError("A Bennett refresh is already running. Try again shortly.")
            try:
                events = self.verify_bennett(url)
                counts = self.store.install_bennett(
                    previous["token"] if previous else None, self.seal_feed(url), events,
                    datetime.now(timezone.utc).isoformat(), attempt=attempt, session=session,
                )
                if counts is None:
                    raise ProviderError("The Bennett connection changed. Try again.")
            except ProviderError as error:
                if is_replacement:
                    if not self.store.restore_sync_state("bennett", prior, attempt=attempt):
                        raise ProviderError("The Bennett connection changed. Try again.") from None
                else:
                    kind = error.error_kind or ("auth" if error.needs_sign_in else "unknown")
                    state = "needs_sign_in" if error.needs_sign_in else "error"
                    self.store.mark_sync("bennett", state, str(error), attempt=attempt, error_kind=kind)
                raise
            except Exception:
                if is_replacement:
                    self.store.restore_sync_state("bennett", prior, attempt=attempt)
                else:
                    self.store.mark_sync(
                        "bennett", "error", "The Bennett connection could not be saved.",
                        attempt=attempt, error_kind="unknown",
                    )
                raise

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
        except httpx.HTTPStatusError as error:
            error_kind, needs_sign_in, safe_message = classify_http_error(error)
            raise ProviderError(safe_message, needs_sign_in=needs_sign_in, error_kind=error_kind) from None
        except (httpx.TimeoutException, httpx.NetworkError, httpx.TransportError, OSError):
            raise ProviderError(
                "Could not reach Bennett. Your previous data is still available. Check your connection and try again.",
                error_kind="unavailable",
            ) from None
        except (ValueError, KeyError, TypeError, OverflowError):
            raise ProviderError(
                "Bennett returned an invalid calendar. Check the export link or use manual import.",
                error_kind="invalid_response",
            ) from None
        except httpx.HTTPError:
            raise ProviderError(
                "Bennett could not provide a calendar. Try again or use manual import.",
                error_kind="unavailable",
            ) from None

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
        if provider == "microsoft" and self.microsoft_mode() == "desktop":
            return not self.config.secure and bool(self.cipher)
        return self.oauth_available(provider)

    def oauth_available(self, provider):
        args = self.oauth_config(provider)
        client_auth_available = bool(args["client_secret"])
        if provider == "microsoft":
            client_auth_available = client_auth_available or self.config.microsoft_public_client
        return bool(self.cipher and args["client_id"] and client_auth_available)

    def microsoft_mode(self):
        connection = self.store.connection("microsoft")
        return "desktop" if connection and connection["token"].startswith("desktop:") else "graph"

    def desktop_outlook_status(self):
        local = not self.config.secure and sys.platform == "win32"
        return {"supported": local, "installed": local and classic_outlook_installed()}

    def desktop_outlook_payload(self, token):
        try:
            payload = json.loads(self.cipher.decrypt(token.removeprefix("desktop:").encode()))
            if not bennett_address(payload.get("account")):
                raise ValueError()
            return payload
        except (InvalidToken, ValueError, AttributeError, TypeError):
            raise ProviderError("Reconnect Classic Outlook to restore its selected account.", needs_sign_in=True) from None

    def desktop_outlook_snapshot(self, zone, requested=""):
        start, end = bounds(zone)
        try:
            snapshot = desktop_request("read", account=requested, start=start.isoformat(), end=end.isoformat())
        except DesktopOutlookError as error:
            raise ProviderError(str(error), error_kind=error.error_kind) from None
        account = bennett_address(snapshot.get("account"))
        events, tasks = snapshot.get("events"), snapshot.get("tasks")
        if not account or (requested and account != requested) or not isinstance(events, list) or (
                tasks is not None and not isinstance(tasks, list)):
            raise ProviderError("Classic Outlook returned an incomplete or different account snapshot.", error_kind="invalid_response")
        feeds = {"outlook": {}}
        for event in events:
            if not isinstance(event, dict) or not event.get("id"):
                raise ProviderError("Classic Outlook returned an appointment without an identifier.", error_kind="invalid_response")
            if event.get("isCancelled"):
                continue
            first, last = (event["localStart"], event["localEnd"]) if event.get("isAllDay") else (
                event["start"]["dateTime"], event["end"]["dateTime"])
            feeds["outlook"][identity("classic", account, event["id"])] = event_record(
                event.get("subject"), first, last, (event.get("location") or {}).get("displayName"),
                event.get("showAs") != "free",
            )
        if tasks is not None:
            feeds["outlook-tasks"] = {}
            for task in tasks:
                if not isinstance(task, dict) or not task.get("id"):
                    raise ProviderError("Classic Outlook returned a task without an identifier.", error_kind="invalid_response")
                feeds["outlook-tasks"][identity("classic", account, task["id"])] = Record(
                    kind="task", title=text_value(task.get("title"), 200) or "Untitled task",
                    due=task.get("due"), done=bool(task.get("done")),
                )
        return feeds, {"account": account, "tasks": tasks is not None, "offline": bool(snapshot.get("offline"))}

    def connect_desktop_outlook(self, account="", *, session=None):
        requested = bennett_address(account) if account else ""
        if account and not requested:
            raise ProviderError("Choose a Bennett email address.")
        with self.locks["microsoft"]:
            previous = self.store.connection("microsoft")
            attempt = self.store.begin_sync("microsoft", session=session)
            if attempt is None:
                raise ProviderError("An Outlook import is already running. Try again shortly.")
            try:
                zone = ZoneInfo(self.store.read_preferences()["timezone"])
                feeds, payload = self.desktop_outlook_snapshot(zone, requested)
                feeds.setdefault("outlook-tasks", {})
                if self.cipher is None:
                    try:
                        self.cipher = Fernet(local_token_key(self.key_path))
                    except (OSError, ValueError):
                        raise ProviderError(
                            "Daymark could not access its local encryption key. Your previous data is still available."
                        ) from None
                counts = self.store.install_provider_snapshot(
                    "microsoft", previous["token"] if previous else None,
                    "desktop:" + self.seal(payload), feeds, datetime.now(timezone.utc).isoformat(),
                    attempt=attempt, session=session,
                )
                if counts is None:
                    raise ProviderError("The Outlook connection changed during import. Try again.")
            except ProviderError as error:
                self.store.mark_sync("microsoft", "error", str(error), attempt=attempt, error_kind=error.error_kind)
                raise
            except (ValueError, TypeError, KeyError, OSError):
                message = "Classic Outlook returned an incomplete snapshot. Your previous data is still available."
                self.store.mark_sync("microsoft", "error", message, attempt=attempt, error_kind="invalid_response")
                raise ProviderError(message, error_kind="invalid_response") from None
            except Exception:
                self.store.mark_sync(
                    "microsoft", "error", "Classic Outlook could not be connected.",
                    attempt=attempt, error_kind="unknown",
                )
                raise
        return counts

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
        calendar_scope = "Calendars.Read.Shared" if self.config.microsoft_shared_calendars else "Calendars.ReadBasic"
        authority = f"https://login.microsoftonline.com/{self.config.microsoft_tenant}/oauth2/v2.0"
        return {
            "authorize": f"{authority}/authorize", "token": f"{authority}/token",
            "client_id": self.config.microsoft_id, "client_secret": self.config.microsoft_secret,
            "scope": f"offline_access https://graph.microsoft.com/{calendar_scope} https://graph.microsoft.com/Tasks.Read{mail_scope}",
        }

    def callback(self, provider):
        if provider == "microsoft" and self.config.microsoft_public_client:
            return f"{self.config.origin}{self.config.microsoft_callback_path}"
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
        elif provider == "microsoft":
            params["prompt"] = "select_account"
        return settings["authorize"] + "?" + urlencode(params)

    def seal(self, token):
        return self.cipher.encrypt(json.dumps(token).encode()).decode()

    def token(self, provider, **params):
        settings = self.oauth_config(provider)
        try:
            data = {"client_id": settings["client_id"], **params}
            if settings["client_secret"]:
                data["client_secret"] = settings["client_secret"]
            with self.client() as client:
                response = client.post(settings["token"], data=data)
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

    def complete(self, provider, code, verifier, *, session=None):
        token = self.token(provider, grant_type="authorization_code", code=code,
                           code_verifier=verifier, redirect_uri=self.callback(provider))
        if not token.get("refresh_token"):
            raise ProviderError("Provider did not issue a refresh token. Allow offline access and reconnect.")
        token.setdefault("scope", self.oauth_config(provider)["scope"])
        with self.locks[provider]:
            keep_records = False
            if provider == "google":
                access = self.google_access(token)
                if not (access["calendar"] or access["tasks"]):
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
            elif provider == "microsoft":
                access = self.microsoft_access(token)
                if not (access["calendar"] or access["tasks"]):
                    raise ProviderError("Allow access to Outlook Calendar or Microsoft To Do and reconnect.")
            if not self.store.connect(provider, self.seal(token), keep_records=keep_records, session=session):
                raise ProviderError("This Daymark sign-in ended. Reconnect the account.")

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

    def microsoft_access(self, token):
        scopes = {scope.removeprefix("https://graph.microsoft.com/") for scope in
                  unquote(token.get("scope", self.oauth_config("microsoft")["scope"])).lower().split()}
        shared = bool(scopes & {"calendars.read.shared", "calendars.readwrite.shared"})
        return {
            "calendar": shared or bool(scopes & {"calendars.readbasic", "calendars.read", "calendars.readwrite"}),
            "shared": shared,
            "tasks": bool(scopes & {"tasks.read", "tasks.readwrite"}),
            "mail": bool(scopes & {"mail.readbasic", "mail.read", "mail.readwrite"}),
        }

    def microsoft_connection_access(self):
        connection = self.store.connection("microsoft")
        if not connection or not self.cipher:
            return None
        try:
            if connection["token"].startswith("desktop:"):
                payload = self.desktop_outlook_payload(connection["token"])
                return {"calendar": True, "tasks": bool(payload.get("tasks")), "shared": False,
                        "mail": self.config.microsoft_mail}
            return self.microsoft_access(json.loads(self.cipher.decrypt(connection["token"].encode())))
        except (ProviderError, InvalidToken, ValueError, TypeError, AttributeError):
            return None

    def microsoft_notice(self, access):
        if not access:
            return "Reconnect Microsoft to restore access."
        if self.microsoft_mode() == "desktop":
            return ("Reading the selected Classic Outlook profile. Keep Classic Outlook open for updates."
                    if access["tasks"] else "Classic Outlook Calendar is connected. Its local Tasks folder is unavailable.")
        missing = [label for key, label in (("calendar", "Outlook Calendar"), ("tasks", "Microsoft To Do"))
                   if not access[key]]
        if self.config.microsoft_shared_calendars and not access["shared"]:
            missing.append("shared calendars")
        if self.config.microsoft_mail and not access["mail"]:
            missing.append("email headers")
        return f"Reconnect Microsoft to include {' and '.join(missing)}." if missing else None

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
            if encrypted.startswith("desktop:"):
                account = self.desktop_outlook_payload(encrypted)["account"]
                try:
                    snapshot = desktop_request("mail", account=account,
                                               mail_from=(datetime.now(timezone.utc) - timedelta(days=30)).isoformat())
                except DesktopOutlookError as error:
                    raise ProviderError(str(error), error_kind=error.error_kind) from None
                if snapshot.get("account") != account or not isinstance(snapshot.get("messages"), list):
                    raise ProviderError("Classic Outlook returned incomplete email headers.", error_kind="invalid_response")
                return [_format_mail_header(item) for item in snapshot["messages"]]

            prior = self.store.sync_states().get(provider)
            if prior is not None and prior.get("state") == "running":
                prior = None
            attempt = self.store.begin_sync(provider, expected_token=encrypted)
            if attempt is None:
                raise ProviderError("An Outlook refresh is already running. Try again shortly.")
            updated = encrypted
            needs_sign_in_error = None
            result = None
            error_to_raise = None
            try:
                token, updated = self.access_token(provider, encrypted)
                if not self.microsoft_access(token)["mail"]:
                    error_to_raise = ProviderError("Reconnect Microsoft and approve email header access.")
                else:
                    url = "https://graph.microsoft.com/v1.0/me/mailFolders/inbox/messages"
                    params = {"$select": "id,subject,from,receivedDateTime", "$top": 25, "$orderby": "receivedDateTime desc"}
                    try:
                        with self.client(headers={"Authorization": f"Bearer {token['access_token']}"}) as client:
                            response = client.get(url, params=params)
                            response.raise_for_status()
                    except httpx.HTTPStatusError as error:
                        if not is_resource_auth_failure(error):
                            raise
                        renewed = self.token(provider, grant_type="refresh_token",
                                             refresh_token=token.get("refresh_token", ""))
                        renewed.setdefault("refresh_token", token.get("refresh_token", ""))
                        if "scope" in token:
                            renewed.setdefault("scope", token["scope"])
                        updated = self.seal(renewed)
                        with self.client(headers={"Authorization": f"Bearer {renewed['access_token']}"}) as client:
                            response = client.get(url, params=params)
                            response.raise_for_status()
                    payload = response.json()
                    messages = payload.get("value", []) if isinstance(payload, dict) else None
                    if not isinstance(messages, list):
                        raise ProviderError("Outlook returned incomplete email headers.")
                    result = [_format_mail_header(item) for item in messages]
            except ProviderError as error:
                error_to_raise = error
                if error.needs_sign_in:
                    needs_sign_in_error = str(error)
            except httpx.HTTPStatusError as error:
                if is_resource_auth_failure(error):
                    message = "Provider authorization failed. Reconnect the account to continue syncing."
                    needs_sign_in_error = message
                    error_to_raise = ProviderError(message, needs_sign_in=True)
                else:
                    error_to_raise = error
            except Exception as error:
                error_to_raise = error

            # Finalize exactly once across all exit paths so attempt_id is never cleared twice.
            if needs_sign_in_error is not None:
                committed = self.store.finish_sync(
                    provider, encrypted, updated, {}, None, needs_sign_in_error,
                    state="needs_sign_in", attempt=attempt,
                )
                restored = committed is not None
            else:
                committed = self.store.finish_sync(
                    provider, encrypted, updated, {}, None, connection["error"], attempt=attempt,
                )
                restored = (
                    committed is not None
                    and self.store.restore_sync_state(provider, prior, attempt=attempt)
                )
            if committed is None or not restored:
                raise ProviderError("The Outlook connection changed. Try again.")
            if error_to_raise is not None:
                raise error_to_raise
            return result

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
            error_kind = None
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
                elif provider == "microsoft" and encrypted.startswith("desktop:"):
                    payload = self.desktop_outlook_payload(encrypted)
                    feeds, refreshed = self.desktop_outlook_snapshot(zone, payload["account"])
                    updated_token = "desktop:" + self.seal(refreshed)
                else:
                    token, updated_token = self.access_token(provider, encrypted)
                    try:
                        with self.client(headers={"Authorization": f"Bearer {token['access_token']}"}) as client:
                            feeds = (self.google(client, zone, self.google_access(token)) if provider == "google"
                                     else self.microsoft_feeds(client, zone, self.microsoft_access(token)))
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
                            feeds = (self.google(client, zone, self.google_access(renewed)) if provider == "google"
                                     else self.microsoft_feeds(client, zone, self.microsoft_access(renewed)))
            except ProviderError as error:
                safe_error = str(error)
                needs_sign_in = bool(getattr(error, "needs_sign_in", False))
                error_kind = getattr(error, "error_kind", None) or ("auth" if needs_sign_in else "unknown")
            except httpx.HTTPStatusError as error:
                error_kind, needs_sign_in, safe_error = classify_http_error(error)
            except (httpx.TimeoutException, httpx.NetworkError, httpx.TransportError, OSError):
                error_kind = "unavailable"
                safe_error = "Could not reach the provider. Your previous data is still available. Check your connection and try again."
            except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
                error_kind = "invalid_response"
                safe_error = "Provider returned an unexpected response. Your previous data is still available. Try again later."
            except InvalidToken:
                error_kind = "unknown"
                safe_error = "Sync failed. Your previous data is still available. Check the connection and try again."
            except Exception:
                self.store.mark_sync(provider, "error", "Unexpected error while refreshing.", attempt=attempt, error_kind="unknown")
                raise
            now = datetime.now(timezone.utc).isoformat()
            state = "success" if not safe_error else ("needs_sign_in" if needs_sign_in else "error")
            try:
                self.store.finish_sync(provider, encrypted, updated_token, feeds if not safe_error else {},
                                       now if not safe_error else None, safe_error, state=state,
                                       attempt=attempt, error_kind=error_kind)
            except Exception:
                self.store.mark_sync(provider, "error", "The refresh could not be saved.", attempt=attempt, error_kind="unknown")
                raise

    def bennett_events(self, zone, url):
        validate_bennett_url(url)
        with self.client() as client, client.stream("GET", url) as response:
            if response.status_code in (401, 403):
                raise ProviderError("Bennett rejected the calendar subscription. Sign in to Bennett again.", needs_sign_in=True)
            if response.is_redirect:
                target = urlsplit(response.headers.get("location", ""))
                same_site_login = (not target.netloc or (target.scheme, target.netloc.lower()) == ("https", "lms.bennett.edu.in")) and target.path.startswith("/login/")
                sso_login = (target.scheme, target.netloc.lower()) == ("https", "login.microsoftonline.com")
                if same_site_login or sso_login:
                    raise ProviderError("Bennett needs a new calendar subscription. Sign in to Bennett again.", needs_sign_in=True)
            response.raise_for_status()
            if "text/html" in response.headers.get("content-type", "").lower():
                raise ProviderError("Bennett returned a web page instead of a calendar. Refresh or reconnect Bennett.", error_kind="invalid_response")
            payload = bytearray()
            for chunk in response.iter_bytes():
                payload.extend(chunk)
                if len(payload) > 2_000_000:
                    raise ProviderError("The Bennett calendar exceeds 2 MB.", error_kind="invalid_response")
        raw = bytes(payload)
        head = raw[:512].removeprefix(b"\xef\xbb\xbf").lstrip().lower()
        if head.startswith((b"<!doctype html", b"<html", b"<head", b"<body")):
            raise ProviderError("Bennett returned a web page instead of a calendar. Refresh or reconnect Bennett.", error_kind="invalid_response")
        return parse_ics(raw, zone, "bennett-lms")

    @staticmethod
    def pages(client, url, params=None, item_key="items", expected_kind=None, headers=None):
        host = urlsplit(url).netloc.lower()
        seen = set()
        for _ in range(100):
            response = client.get(url, params=params, headers=headers)
            response.raise_for_status()
            payload = response.json()
            if str(response.request.url) in seen:
                raise ProviderError("Provider repeated a page. Your previous data is still available.", error_kind="invalid_response")
            seen.add(str(response.request.url))
            if (not isinstance(payload, dict) or "error" in payload
                    or (expected_kind is not None and "kind" in payload and payload["kind"] != expected_kind)
                    or (item_key not in payload and (expected_kind is None or payload.get("kind") != expected_kind))
                    or not isinstance(payload.get(item_key, []), list)):
                raise ProviderError("Provider returned an incomplete list. Your previous data is still available.", error_kind="invalid_response")
            yield from payload.get(item_key, [])
            # Microsoft Graph @odata.nextLink terminates only when absent or JSON null;
            # any other non-URL value (including "") fails closed.
            # Google API nextPageToken additionally treats "" as a valid terminal value.
            next_link = payload.get("@odata.nextLink")
            next_token = payload.get("nextPageToken")
            if next_link is not None and next_token is not None:
                raise ProviderError("Provider returned conflicting pagination fields.")
            if next_link is not None:
                if not isinstance(next_link, str) or not next_link or any(ch.isspace() for ch in next_link):
                    raise ProviderError("Provider returned an invalid pagination URL.")
                target = urlsplit(next_link)
                if (target.scheme != "https" or target.netloc.lower() != host
                        or target.username or target.password or target.fragment):
                    raise ProviderError("Provider returned an invalid pagination URL.")
                url, params = next_link, None
            elif next_token is not None:
                if not isinstance(next_token, str):
                    raise ProviderError("Provider returned an invalid pagination cursor.")
                if next_token == "":
                    return
                if not next_token.strip():
                    raise ProviderError("Provider returned an invalid pagination cursor.")
                params = {**(params or {}), "pageToken": next_token}
            else:
                return
        raise ProviderError("Provider returned too many pages. No changes were applied.")

    def google(self, client, zone, access):
        if not access["calendar"] and not access["tasks"]:
            raise ProviderError("Reconnect Google and allow access to events or tasks.", needs_sign_in=True)
        # Publish both sources together so a changed account never inherits old rows.
        return {
            "google-calendar": self.google_events(client, zone, access["list"]) if access["calendar"] else {},
            "google-tasks": self.google_tasks(client) if access["tasks"] else {},
        }

    def google_events(self, client, zone, list_calendars):
        start, end = bounds(zone)
        api = "https://www.googleapis.com/calendar/v3"
        calendars = (self.pages(client, f"{api}/users/me/calendarList", {"minAccessRole": "reader"},
                                expected_kind="calendar#calendarList")
                     if list_calendars else [{"id": "primary"}])
        events = {}
        for calendar in calendars:
            raw_cal_id = calendar.get("id") if isinstance(calendar, dict) else None
            if not isinstance(raw_cal_id, str) or not raw_cal_id.strip():
                raise ProviderError("Google returned a calendar without an identifier.")
            calendar_id = quote(raw_cal_id, safe="")
            for event in self.pages(client, f"{api}/calendars/{calendar_id}/events", {
                "timeMin": start.isoformat(), "timeMax": end.isoformat(),
                "singleEvents": "true", "maxResults": 2500,
            }, expected_kind="calendar#events"):
                if not isinstance(event, dict) or not isinstance(event.get("id"), str) or not event["id"].strip():
                    raise ProviderError("Google returned an event without an identifier.")
                if event.get("status") == "cancelled":
                    continue
                first, last = event.get("start"), event.get("end")
                if not isinstance(first, dict) or not isinstance(last, dict):
                    raise ProviderError("Google returned an event with missing dates.")
                events[identity(calendar_id, event["id"])] = event_record(
                    event.get("summary"), google_event_time(first),
                    google_event_time(last), event.get("location"),
                    event.get("transparency") != "transparent",
                )
        return events

    def google_tasks(self, client):
        task_lists = self.pages(client, "https://tasks.googleapis.com/tasks/v1/users/@me/lists", {"maxResults": 100},
                                expected_kind="tasks#taskLists")
        tasks = {}
        for task_list in task_lists:
            raw_list_id = task_list.get("id") if isinstance(task_list, dict) else None
            if not isinstance(raw_list_id, str) or not raw_list_id.strip():
                raise ProviderError("Google returned a task list without an identifier.")
            list_id = quote(raw_list_id, safe="")
            for task in self.pages(client, f"https://tasks.googleapis.com/tasks/v1/lists/{list_id}/tasks", {
                "maxResults": 100, "showCompleted": "true", "showHidden": "true", "showAssigned": "true",
            }, expected_kind="tasks#tasks"):
                if not isinstance(task, dict) or not isinstance(task.get("id"), str) or not task["id"].strip():
                    raise ProviderError("Google returned a task without an identifier.")
                if task.get("deleted"):
                    continue
                tasks[identity(list_id, task["id"])] = Record(
                    kind="task", title=text_value(task.get("title"), 200) or "Untitled task",
                    notes=text_value(task.get("notes"), 10000),
                    due=google_due_date(task.get("due")),
                    done=task.get("status") == "completed",
                )
        return tasks

    def microsoft(self, client, zone):
        start, end = bounds(zone)
        base = "https://graph.microsoft.com/v1.0"
        # Pass Outlook-specific Prefer headers per request so they never leak into To Do calls.
        outlook_headers = {"Prefer": 'outlook.timezone="UTC", IdType="ImmutableId"'}
        outlook = {}
        calendars = self.pages(client, f"{base}/me/calendars", {"$select": "id"}, item_key="value", headers=outlook_headers)
        for calendar in calendars:
            calendar_id = quote(calendar["id"], safe="")
            events = self.pages(client, f"{base}/me/calendars/{calendar_id}/calendarView", {
                "startDateTime": start.isoformat(), "endDateTime": end.isoformat(), "$top": 200,
                "$select": "id,subject,start,end,location,isAllDay,isCancelled,showAs,originalStartTimeZone,originalEndTimeZone",
            }, item_key="value", headers=outlook_headers)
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

    def microsoft_feeds(self, client, zone, access):
        if not (access["calendar"] or access["tasks"]):
            raise ProviderError("Reconnect Microsoft and allow Calendar or To Do access.", needs_sign_in=True)
        feeds = self.microsoft(client, zone) if access["calendar"] else {"outlook": {}}
        feeds["outlook-tasks"] = self.microsoft_tasks(client, zone) if access["tasks"] else {}
        return feeds

    def microsoft_tasks(self, client, zone):
        base = "https://graph.microsoft.com/v1.0/me/todo/lists"
        tasks = {}
        for task_list in self.pages(client, base, item_key="value"):
            list_id = quote(task_list["id"], safe="")
            for task in self.pages(client, f"{base}/{list_id}/tasks", {"$top": 100}, item_key="value"):
                tasks[identity(list_id, task["id"])] = Record(
                    kind="task", title=text_value(task.get("title"), 200) or "Untitled task",
                    notes=graph_body_text(task.get("body")),
                    due=graph_due_date(task.get("dueDateTime"), zone),
                    done=task.get("status") == "completed",
                )
        return tasks


def google_event_time(bound):
    """Normalize a Google Calendar event start/end object to YYYY-MM-DD or offset-aware ISO.

    Explicit UTC offsets in dateTime always take precedence. Offset-free dateTime
    values require an explicit, valid IANA timeZone on the event bound (never
    guessed silently) and fail closed on nonexistent (spring-forward gap) or
    ambiguous (fall-back overlap) local times.
    """
    if not isinstance(bound, dict):
        raise ProviderError("Google returned an event with missing dates.")
    raw_dt = bound.get("dateTime")
    if raw_dt is None:
        raw_date = bound.get("date")
        if not isinstance(raw_date, str) or not raw_date.strip():
            raise ProviderError("Google returned an event with missing dates.")
        return as_day(raw_date.strip()).isoformat()
    if not isinstance(raw_dt, str) or not raw_dt.strip():
        raise ProviderError("Google returned an event with an invalid start or end time.")
    text = raw_dt.strip()
    if "T" not in text:
        raise ProviderError("Google returned an event with an invalid start or end time.")
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        raise ProviderError("Google returned an event with an invalid start or end time.") from None
    if parsed.tzinfo is not None:
        return parsed.isoformat()
    raw_zone = bound.get("timeZone")
    if not isinstance(raw_zone, str) or not raw_zone.strip():
        raise ProviderError("Google returned a timed event without a time zone.")
    try:
        tz = ZoneInfo(raw_zone.strip())
    except (ZoneInfoNotFoundError, ValueError):
        raise ProviderError("Google returned an event with an unknown time zone.") from None
    dt0 = parsed.replace(tzinfo=tz, fold=0)
    dt1 = parsed.replace(tzinfo=tz, fold=1)
    rt0 = dt0.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None)
    rt1 = dt1.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None)
    if rt0 != parsed or rt1 != parsed:
        raise ProviderError("Google returned a nonexistent local event time without an offset.")
    if dt0.utcoffset() != dt1.utcoffset():
        raise ProviderError("Google returned an ambiguous local event time without an offset.")
    return dt0.isoformat()


_GOOGLE_DUE_TIMESTAMP = re.compile(
    r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?P<offset>Z|[+-](?P<oh>\d{2}):(?P<om>\d{2}))"
)


def google_due_date(value):
    """Validate a Google Tasks due value under Daymark's supported timestamp profile.

    Google Tasks discards the time component and encodes date-only deadlines as
    midnight UTC (YYYY-MM-DDT00:00:00.000Z), so the date component is preserved
    directly without converting across user time zones.

    This enforces Daymark's supported profile rather than comprehensive RFC 3339
    compliance: accepts None, exact zero-padded YYYY-MM-DD, or timestamps with
    uppercase 'T', seconds (optional fractional seconds), and uppercase 'Z' or
    '±HH:MM' where offset hours are 00-23 and minutes are 00-59. Offset components
    are checked before datetime.fromisoformat() so malformed offsets cannot be
    silently normalized. Intentionally rejects lowercase 't'/'z', space
    separators, offset-free timestamps, leap-second '60', invalid leap days, and
    non-string values.
    """
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Invalid Google task due date")
    text = value.strip()
    if len(text) == 10:
        return as_day(text).isoformat()
    match = _GOOGLE_DUE_TIMESTAMP.fullmatch(text)
    if not match:
        raise ValueError("Invalid Google task due date")
    if match.group("offset") != "Z":
        offset_hours = int(match.group("oh"))
        offset_minutes = int(match.group("om"))
        if offset_hours > 23 or offset_minutes > 59:
            raise ValueError("Invalid Google task due date")
    parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if parsed.tzinfo is None or parsed.utcoffset() is None or abs(parsed.utcoffset()) >= timedelta(hours=24):
        raise ValueError("Invalid Google task due date")
    return parsed.date().isoformat()


class _PlainTextExtractor(HTMLParser):
    """Strip HTML tags/scripts/styles into readable plain text for To Do notes."""

    _SKIP_TAGS = frozenset({"script", "style", "head"})
    _BLOCK_TAGS = frozenset({"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6"})

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts = []

    def handle_starttag(self, tag, _attrs):
        name = tag.lower()
        if name in self._SKIP_TAGS:
            self._skip_depth += 1
        elif name in self._BLOCK_TAGS and self._skip_depth == 0:
            self._parts.append("\n")

    def handle_endtag(self, tag):
        name = tag.lower()
        if name in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        elif name in self._BLOCK_TAGS and self._skip_depth == 0:
            self._parts.append("\n")

    def handle_data(self, data):
        if self._skip_depth == 0:
            self._parts.append(data)

    def get_text(self):
        lines = [re.sub(r"[ \t\xa0]+", " ", line).strip() for line in "".join(self._parts).splitlines()]
        collapsed = "\n".join(line for line in lines if line)
        return text_value(collapsed, 10000)


def graph_body_text(body):
    if not isinstance(body, dict):
        return ""
    content = body.get("content")
    if not isinstance(content, str):
        return ""
    if str(body.get("contentType") or "").strip().lower() == "html":
        parser = _PlainTextExtractor()
        parser.feed(content)
        parser.close()
        return parser.get_text()
    return text_value(content, 10000)


def _format_mail_header(item):
    if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"].strip():
        raise ProviderError("Outlook returned an email header without an identifier.", error_kind="invalid_response")
    raw_from = item.get("from")
    if raw_from is None:
        raw_from = {}
    elif not isinstance(raw_from, dict):
        raise ProviderError("Outlook returned an invalid email header.", error_kind="invalid_response")
    address = raw_from.get("emailAddress")
    if address is None:
        address = {}
    elif not isinstance(address, dict):
        raise ProviderError("Outlook returned an invalid email header.", error_kind="invalid_response")
    subject = item.get("subject")
    received = item.get("receivedDateTime")
    sender_address = address.get("address")
    sender_name = address.get("name")
    if any(value is not None and not isinstance(value, str) for value in (subject, received, sender_address, sender_name)):
        raise ProviderError("Outlook returned an invalid email header.", error_kind="invalid_response")
    return {
        "id": item["id"],
        "subject": text_value(subject, 200) or "Untitled message",
        "sender": text_value(sender_address or sender_name, 200),
        "received": received,
    }


def resolve_zone(name, fallback_zone):
    """Map a Windows or IANA zone name, falling back to fallback_zone.

    Microsoft Graph can emit proprietary or custom labels (such as "Customized
    Time Zone") absent from Babel's windows_zone_mapping and IANA tzdata.
    Falling back to the user's Daymark preference zone avoids dropping real
    deadlines or failing an entire mailbox sync over one unrecognized label,
    while keeping malformed timestamp strings fail-closed in graph_due_date().
    """
    if not isinstance(name, str):
        return fallback_zone
    cleaned = name.strip()
    if not cleaned:
        return fallback_zone
    try:
        return ZoneInfo(get_global("windows_zone_mapping").get(cleaned, cleaned))
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return fallback_zone


def graph_due_date(value, fallback_zone):
    """Normalize a Microsoft Graph To Do dueDateTime object to a YYYY-MM-DD string.

    Distinguishes date-only calendar values from instant-based timestamps
    (aligned with backend/models.py::canonical and parse_ics VTODO DUE):
    - None, {}, or {"dateTime": None} returns None.
    - Non-dict dueDateTime, empty/non-string dateTime, or malformed values raise
      ValueError so Providers.sync() aborts safely and preserves prior snapshots.
    - Date-only strings (exact YYYY-MM-DD, no "T" time component) represent a
      calendar date and are returned directly without timezone conversion.
    - Instant timestamps (containing "T") convert to fallback_zone before taking
      .date().isoformat(). Explicit offsets/Z convert directly; naive instants
      are interpreted in dueDateTime.timeZone via resolve_zone().
    """
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("Invalid To Do dueDateTime")
    raw = value.get("dateTime")
    if raw is None:
        return None
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("Invalid To Do dueDateTime timestamp")
    text = raw.strip()
    if len(text) == 10:
        return as_day(text).isoformat()
    if "T" not in text:
        raise ValueError("Invalid To Do dueDateTime timestamp")
    instant = datetime.fromisoformat(text)
    if instant.tzinfo is None:
        instant = instant.replace(tzinfo=resolve_zone(value.get("timeZone"), fallback_zone))
    return instant.astimezone(fallback_zone).date().isoformat()


def graph_time(value, all_day, original_zone, fallback_zone):
    instant = datetime.fromisoformat(value["dateTime"])
    if not instant.tzinfo:
        instant = instant.replace(tzinfo=timezone.utc)
    if all_day:
        return instant.astimezone(resolve_zone(original_zone, fallback_zone)).date().isoformat()
    return instant.isoformat()


def event_record(title, first, last, location, busy):
    if first == last:
        offset = timedelta(minutes=1) if len(first) > 10 else timedelta(days=1)
        last = (datetime.fromisoformat(first) + offset).isoformat()
        if len(first) == 10:
            last = last[:10]
    return Record(kind="event", title=text_value(title, 200) or "Untitled event",
                  start=first, end=last, location=text_value(location, 200), busy=busy, color="blue")
