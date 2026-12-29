"""MyCamu session sign-in and four-week timetable import.

The direct sign-in calls MyCamu's private, undocumented login endpoints.
They were observed from the public portal bundle but are not a supported
integration; the endpoints can change or stop working without notice.
The password is used only in-flight and is never stored or logged.
"""

import json
import secrets
import time
from datetime import date, datetime, timedelta
from hashlib import sha256
from http.cookiejar import Cookie, CookieJar
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import (
    HTTPCookieProcessor,
    HTTPRedirectHandler,
    Request,
    build_opener,
)
from zoneinfo import ZoneInfo

from ..models import Record

PORTAL_URL = "https://student.camu.in"
TRUSTED_PORTAL_URLS = frozenset({PORTAL_URL, "https://student.bennetterp.camu.in"})
READ_PATHS = {"/api/studentprog/getStudProg", "/api/Timetable/get"}
AUTH_PATHS = {"/login/validate", "/api/login/create-login-otp", "/api/login/verify-otp"}
CHALLENGE_SECONDS = 600
PROGRESSION_FIELDS = ("InId", "StuID", "PrID", "CrID", "AcYr", "DeptID", "SemID", "SecID")
ZONE = ZoneInfo("Asia/Kolkata")

SESSION_EXPRESSION = r"""(() => {
  if (!['https://student.camu.in', 'https://student.bennetterp.camu.in'].includes(location.origin)) return null;
  const parse = value => { try { return typeof value === 'string' ? JSON.parse(value) : value; } catch { return null; } };
  const root = parse(localStorage.getItem('persist:root'));
  const common = parse(root?.common);
  const user = parse(root?.user);
  const login = user?.userDetails;
  const details = parse(localStorage.getItem('ngStorage-LoginDetails')) || login?.logindetails || common?.loginDetails;
  const progressions = parse(localStorage.getItem('ngStorage-progressionData')) || login?.progressionData || common?.progressionData || (common?.Progression ? [common.Progression] : null);
  if (details?.Type !== 'student' || !Array.isArray(details.Student) || !Array.isArray(progressions) || !progressions.length) return null;
  return {
    portal_url: location.origin,
    logindetails: {Type: details.Type, t: details.t, Student: details.Student.map(student => ({StuID: student.StuID}))},
    progressionData: progressions.map(progression => Object.fromEntries(
      ['InId','StuID','PrID','CrID','AcYr','DeptID','SemID','SecID'].filter(key => key in progression).map(key => [key, progression[key]])
    ))
  };
})()"""


class CamuError(RuntimeError):
    def __init__(self, message, status_code=502):
        super().__init__(message)
        self.status_code = status_code


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def trusted_portal(url):
    try:
        parsed = urlsplit(url)
        return (url in TRUSTED_PORTAL_URLS and parsed.scheme == "https"
                and parsed.port in (None, 443) and not parsed.username and not parsed.password)
    except (TypeError, ValueError):
        return False


def _cookie_domain(domain, portal_url):
    if not trusted_portal(portal_url):
        return False
    host = urlsplit(portal_url).hostname
    domain = domain.lstrip(".")
    return domain == host or (domain == "camu.in" or domain.endswith(".camu.in")) and host.endswith("." + domain)


def _response_data(body, empty_timetable=False):
    output = body.get("output") if isinstance(body, dict) else None
    if not isinstance(output, dict):
        raise CamuError("MyCamu returned an unexpected response. Try again later.")
    errors = output.get("errors")
    if errors:
        error = errors[0] if isinstance(errors, list) else errors
        code = error.get("code") if isinstance(error, dict) else None
        if empty_timetable and code in (200, "200"):
            return []
        if code in ("INVALID_OTP", "NO_DATA"):
            raise CamuError("The verification code is invalid or expired.", 400)
        if code in ("INVALID_SESSION", "UNAUTHORIZED", 401, "401"):
            raise CamuError("MyCamu sign-in has expired. Sign in again to refresh your timetable.", 401)
        raise CamuError("MyCamu could not complete this request. Try signing in again.")
    return output.get("data")


class CamuSession:
    def __init__(self, portal_url=PORTAL_URL, cookies=None, api_key="", student_ids=None, progression=None):
        if not trusted_portal(portal_url):
            raise CamuError("This MyCamu portal is not supported.", 400)
        self.portal_url = portal_url
        self.cookies = cookies or CookieJar()
        self.api_key = api_key
        self.student_ids = student_ids or []
        self.progression = progression or {}

    def request(self, path, payload, auth=False):
        if path not in READ_PATHS and not (auth and path in AUTH_PATHS):
            raise CamuError("This MyCamu operation is not supported.", 400)
        headers = {
            "Content-Type": "application/json", "Accept": "application/json",
            "Origin": self.portal_url, "Referer": self.portal_url + "/",
            "User-Agent": "Daymark/0.1 (MyCamu timetable import)",
            "clientTzOfst": "330", "appVersion": "v1",
        }
        if self.api_key:
            headers["api-key"] = self.api_key
        request = Request(self.portal_url + path, data=json.dumps(payload).encode(),
                          headers=headers, method="POST")
        opener = build_opener(HTTPCookieProcessor(self.cookies), NoRedirects())
        try:
            with opener.open(request, timeout=25) as response:
                body = json.loads(response.read(5_000_001))
        except HTTPError as error:
            if path == "/api/Timetable/get" and error.code == 400:
                try:
                    empty = _response_data(json.loads(error.read(5_000_001)), empty_timetable=True)
                    if empty == []:
                        return []
                except (ValueError, TypeError, AttributeError, CamuError):
                    pass
            if error.code in (401, 403):
                raise CamuError("MyCamu sign-in has expired. Sign in again to refresh your timetable.", 401) from None
            if error.code == 429:
                raise CamuError("MyCamu is limiting requests. Wait before trying again.", 429) from None
            raise CamuError("MyCamu could not complete this request. Try again later.") from None
        except (URLError, TimeoutError, OSError):
            raise CamuError("Cannot reach MyCamu. Check your connection and try again.") from None
        except (ValueError, UnicodeError):
            raise CamuError("MyCamu returned an unexpected response. Try again later.") from None
        return _response_data(body, empty_timetable=path == "/api/Timetable/get")

    def payload(self):
        cookie_fields = ("version", "name", "value", "port", "port_specified", "domain", "domain_specified",
                         "domain_initial_dot", "path", "path_specified", "secure", "expires", "discard",
                         "comment", "comment_url", "rfc2109")
        return {
            "portal_url": self.portal_url, "api_key": self.api_key, "student_ids": self.student_ids,
            "progression": self.progression,
            "cookies": [{**{key: getattr(cookie, key) for key in cookie_fields}, "rest": cookie._rest}
                        for cookie in self.cookies],
        }

    @classmethod
    def from_payload(cls, payload):
        if not isinstance(payload, dict) or not trusted_portal(payload.get("portal_url")):
            raise CamuError("The saved MyCamu session is invalid. Sign in again.", 401)
        ids, progression, cookies = payload.get("student_ids"), payload.get("progression"), payload.get("cookies")
        api_key = payload.get("api_key") or ""
        if (not isinstance(ids, list) or not ids or not isinstance(progression, dict)
                or not isinstance(cookies, list) or not isinstance(api_key, str)):
            raise CamuError("The saved MyCamu session is invalid. Sign in again.", 401)
        session = cls(payload["portal_url"], api_key=api_key,
                      student_ids=ids, progression=progression)
        for values in cookies:
            if isinstance(values, dict) and _cookie_domain(values.get("domain", ""), session.portal_url):
                try:
                    session.cookies.set_cookie(Cookie(**values))
                except (TypeError, ValueError):
                    raise CamuError("The saved MyCamu session is invalid. Sign in again.", 401) from None
        if not session.api_key and not len(session.cookies):
            raise CamuError("The saved MyCamu session is invalid. Sign in again.", 401)
        return session


class PendingLogin:
    """A password-verified, MFA-pending sign-in held only in memory.

    The password is consumed and dropped by ``login``; nothing here is stored.
    """

    def __init__(self, session, challenge, methods, expires):
        self.session = session
        self.challenge = challenge
        self.methods = methods
        self.expires = expires

    def check(self, challenge):
        if (not self.challenge or not challenge or not secrets.compare_digest(self.challenge, challenge)
                or self.expires < time.monotonic()):
            raise CamuError("This sign-in attempt has expired. Enter your credentials again.", 400)


def login(email, password, request=None):
    """Password sign-in against MyCamu's private endpoints. Never stores the password."""
    request = request or CamuSession().request
    session = CamuSession()
    data = session.request("/login/validate", {"Email": email.strip(), "pwd": password, "dtype": "w"}, auth=True)
    if not isinstance(data, dict):
        raise CamuError("MyCamu could not sign you in. Try again later.")
    code = data.get("code")
    if code == "ACC_LOCKED":
        raise CamuError("MyCamu has temporarily locked sign-in. Try again later.", 400)
    if code in ("INVALID_CRED", "INCRT_CRD"):
        raise CamuError("MyCamu rejected those credentials. Check them before trying again; repeated failures can lock your account.", 400)
    if code or data.get("message"):
        raise CamuError(str(data.get("message") or "MyCamu could not sign you in.")[:500], 400)
    details = data.get("logindetails") or {}
    if details.get("enblMfa") and details.get("portalMfa"):
        session.api_key = details.get("t") or ""
        methods = [method for method, enabled in (("email", details.get("prtMfaEmail")), ("sms", details.get("prtMfaSms"))) if enabled]
        if not methods:
            raise CamuError("MyCamu requires verification but has no delivery method enabled. Check the portal.", 400)
        pending = PendingLogin(session, secrets.token_urlsafe(32), methods, time.monotonic() + CHALLENGE_SECONDS)
        return (pending, {
            "connected": False, "requires_otp": True, "challenge": pending.challenge, "methods": methods,
            "message": "Choose where MyCamu should send your verification code.",
        })
    return None, {"connected": True, "requires_otp": False, "payload": _finish(session, data)}


def _finish(session, data):
    """Turn a verified login response into the stored-session payload."""
    details = data.get("logindetails") if isinstance(data, dict) else None
    if not isinstance(details, dict) or details.get("Type") != "student":
        raise CamuError("Sign in with your MyCamu student account.", 400)
    session.api_key = details.get("t") or ""
    session.student_ids = [str(row["StuID"]) for row in details.get("Student", []) if isinstance(row, dict) and row.get("StuID")]
    progressions = data.get("progressionData") or []
    if not session.student_ids or not isinstance(progressions, list) or not progressions or not isinstance(progressions[0], dict):
        raise CamuError("MyCamu did not return an active student programme. Check your portal account.", 400)
    if not session.api_key and not len(session.cookies):
        raise CamuError("MyCamu did not create a session. Sign in again.", 400)
    session.progression = {key: progressions[0][key] for key in PROGRESSION_FIELDS if key in progressions[0]}
    verified = session.request("/api/studentprog/getStudProg", session.student_ids)
    if not isinstance(verified, list) or not verified:
        raise CamuError("MyCamu could not verify your student programme. Try signing in again.", 400)
    progression = next((row for row in verified if str(row.get("StuID")) in session.student_ids), None)
    if not isinstance(progression, dict):
        raise CamuError("MyCamu could not verify your student programme. Try signing in again.", 400)
    session.progression = {key: progression[key] for key in PROGRESSION_FIELDS if key in progression}
    return session.payload()


def request_otp(pending, method):
    if method not in pending.methods:
        raise CamuError("Choose a verification method enabled by MyCamu.", 400)
    data = pending.session.request("/api/login/create-login-otp", {"type": method}, auth=True)
    if not isinstance(data, dict) or (data.get("code") and data["code"] != "OTP_ALREADY_SENT"):
        raise CamuError("MyCamu could not send a verification code. Try again later.", 400)
    return {"sent": True}


def verify_otp(pending, challenge, otp):
    pending.check(challenge)
    data = pending.session.request("/api/login/verify-otp", {"otp": otp}, auth=True)
    if not isinstance(data, dict) or data.get("code"):
        raise CamuError("The verification code is invalid or expired.", 400)
    return _finish(pending.session, data)


def connect_browser_session(data, cookies, cancelled=lambda: False):
    portal_url = data.get("portal_url") if isinstance(data, dict) else None
    if not trusted_portal(portal_url):
        raise CamuError("This MyCamu portal is not supported.", 400)
    details = data.get("logindetails")
    progressions = data.get("progressionData")
    if not isinstance(details, dict) or details.get("Type") != "student":
        raise CamuError("Sign in with your MyCamu student account.", 400)
    students = details.get("Student")
    if not isinstance(students, list):
        raise CamuError("MyCamu did not return a student account.", 400)
    student_ids = [str(row["StuID"]) for row in students if isinstance(row, dict) and row.get("StuID")]
    if not student_ids or not isinstance(progressions, list) or not progressions or not isinstance(progressions[0], dict):
        raise CamuError("MyCamu did not return an active student programme.", 400)
    jar = CookieJar()
    for row in cookies:
        if not isinstance(row, dict) or not _cookie_domain(row.get("domain", ""), portal_url):
            continue
        expires = row.get("expires", -1)
        domain = row["domain"]
        jar.set_cookie(Cookie(
            version=0, name=row["name"], value=row["value"], port=None, port_specified=False,
            domain=domain, domain_specified=domain.startswith("."), domain_initial_dot=domain.startswith("."),
            path=row.get("path", "/"), path_specified=True, secure=row.get("secure", True),
            expires=int(expires) if expires and expires > 0 else None, discard=not expires or expires <= 0,
            comment=None, comment_url=None, rest={"HttpOnly": row.get("httpOnly", False)}, rfc2109=False,
        ))
    session = CamuSession(portal_url, jar, details.get("t") or "", student_ids,
                          {key: progressions[0][key] for key in PROGRESSION_FIELDS if key in progressions[0]})
    if not session.api_key and not len(session.cookies):
        raise CamuError("MyCamu did not create a session. Sign in again.", 400)
    if cancelled():
        raise CamuError("MyCamu sign-in cancelled.", 400)
    verified = session.request("/api/studentprog/getStudProg", session.student_ids)
    if not isinstance(verified, list) or not verified:
        raise CamuError("MyCamu could not verify your student programme. Try again.", 400)
    progression = next((row for row in verified if str(row.get("StuID")) in session.student_ids), None)
    if not isinstance(progression, dict):
        raise CamuError("MyCamu could not verify your student programme. Try again.", 400)
    session.progression = {key: progression[key] for key in PROGRESSION_FIELDS if key in progression}
    if cancelled():
        raise CamuError("MyCamu sign-in cancelled.", 400)
    return session.payload()


def _wall_times(row, start, end):
    if row.get("allDay") is True:
        return start.replace(tzinfo=None), end.replace(tzinfo=None)
    if row.get("FrTime") and row.get("ToTime"):
        try:
            event_date = date.fromisoformat(str(row.get("eventDate") or start.date()))
            first = datetime.strptime(str(row["FrTime"]).strip(), "%H:%M").time()
            last = datetime.strptime(str(row["ToTime"]).strip(), "%H:%M").time()
        except (ValueError, TypeError):
            raise CamuError("MyCamu returned an invalid class time. No items were imported.") from None
        local_start = datetime.combine(event_date, first)
        local_end = datetime.combine(event_date + timedelta(days=max(0, (end.date() - start.date()).days)), last)
        if local_end < local_start:
            local_end += timedelta(days=1)
        return local_start, local_end
    start = start.replace(tzinfo=ZONE) if start.tzinfo is None else start
    end = end.replace(tzinfo=ZONE) if end.tzinfo is None else end
    return start.astimezone(ZONE), end.astimezone(ZONE)


def _parse_datetime(value):
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def parse_timetable(data, student_id):
    if not isinstance(data, list):
        raise CamuError("MyCamu's timetable format has changed. No items were imported.")
    entries = {}
    count = 0
    for group in data[:3]:
        if group is None:
            raise CamuError("MyCamu returned an incomplete timetable. No items were imported.")
        if not isinstance(group, list):
            raise CamuError("MyCamu's timetable format has changed. No items were imported.")
        for row in group:
            count += 1
            if count > 500 or not isinstance(row, dict) or not row.get("start"):
                raise CamuError("MyCamu returned an incomplete timetable. No items were imported.")
            if row.get("StF1") == "C" or row.get("cancelled") is True or row.get("allDay") is True:
                continue
            try:
                start = _parse_datetime(str(row["start"]))
                end = _parse_datetime(str(row.get("end") or row["start"]))
            except ValueError:
                raise CamuError("MyCamu returned an invalid timetable date. No items were imported.") from None
            title = str(row.get("title") or "MyCamu class").strip()[:200] or "MyCamu class"
            first, last = _wall_times(row, start, end)
            if last <= first:
                raise CamuError("MyCamu returned an invalid timetable time range. No items were imported.")
            event_id = row.get("_id") or row.get("id")
            identity_start = start.replace(tzinfo=ZONE) if start.tzinfo is None else start
            identity_end = end.replace(tzinfo=ZONE) if end.tzinfo is None else end
            identity = ([student_id, event_id, identity_start.date().isoformat()] if event_id else
                        [student_id, title, identity_start.isoformat(), identity_end.isoformat()])
            source_id = "timetable:" + sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
            record = Record(
                kind="event", category="class", title=title,
                notes=str(row.get("description") or "")[:10000],
                course=str(row.get("SubCd") or row.get("course") or "")[:80],
                location=str(row.get("Location") or row.get("location") or "")[:200],
                start=first.replace(tzinfo=ZONE).isoformat(),
                end=last.replace(tzinfo=ZONE).isoformat(),
            )
            entries[source_id] = record
    return entries


def fetch_weeks(payload):
    session = CamuSession.from_payload(payload)
    progressions = session.request("/api/studentprog/getStudProg", session.student_ids)
    if not isinstance(progressions, list) or not progressions:
        raise CamuError("MyCamu did not return an active student programme.", 401)
    progression = next((row for row in progressions
                        if str(row.get("StuID")) == str(session.progression.get("StuID"))), None)
    if not isinstance(progression, dict):
        raise CamuError("MyCamu could not verify your student programme. Sign in again.", 401)
    session.progression = {key: progression[key] for key in PROGRESSION_FIELDS if key in progression}
    today = datetime.now(ZONE).date()
    first = today - timedelta(days=(today.weekday() + 1) % 7)
    weeks = {}
    for offset in range(4):
        week = first + timedelta(weeks=offset)
        body = {
            **session.progression, "start": week.isoformat(),
            "end": (week + timedelta(days=6)).isoformat(),
            "schdlTyp": "showCurWeek" if offset == 0 else "next",
            "isShowCancelledPeriod": False, "isFromTt": True,
        }
        data = session.request("/api/Timetable/get", body)
        weeks[week.isoformat()] = parse_timetable(data, session.progression.get("StuID") or session.student_ids[0])
    return weeks, session.payload()
