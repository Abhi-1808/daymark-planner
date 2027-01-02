"""User-initiated imports from the two student-facing websites on a local desktop."""

import os
import re
import sys
import time
from datetime import datetime, timedelta
from importlib.util import find_spec
from itertools import pairwise
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from .connectors.camo import (
    SESSION_EXPRESSION,
    TRUSTED_PORTAL_URLS,
    CamuError,
    connect_browser_session,
)
from .models import Record
from .providers import ProviderError, validate_bennett_url
from .transfer import identity, text_value

BENNETT = "https://lms.bennett.edu.in/calendar/export.php"
CAMU = "https://student.bennetterp.camu.in/v2/?id=c535636f2d99a84e9bd26d345aaf04a9"
SIGN_IN_SECONDS = 300


def browser_available():
    display = sys.platform in ("win32", "darwin") or os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY")
    return bool(display and find_spec("playwright"))


def school_import(provider, cancelled):
    from playwright.sync_api import Error, sync_playwright

    if cancelled.is_set():
        raise ProviderError("Sign-in canceled. No changes were made.", error_kind="canceled")
    try:
        with sync_playwright() as playwright:
            chromium = playwright.chromium
            executable = os.getenv("DAYMARK_CHROMIUM") or chromium.executable_path
            options = {"executable_path": executable}
            if not Path(executable).is_file() and sys.platform == "win32" and not os.getenv("DAYMARK_CHROMIUM"):
                options = {"channel": "msedge"}
            browser = chromium.launch(headless=False, chromium_sandbox=True, **options)
            try:
                # A fresh, nonpersistent context. Leave login, SSO and MFA to the user.
                page = browser.new_page(accept_downloads=False, timezone_id="Asia/Kolkata")
                page.set_default_timeout(12000)
                if cancelled.is_set():
                    raise ProviderError("Sign-in canceled. No changes were made.", error_kind="canceled")
                page.goto(BENNETT if provider == "bennett" else CAMU, wait_until="commit", timeout=30000)
                if provider == "camu":
                    captured = wait_for_camu_session(page, cancelled)
                    try:
                        return connect_browser_session(captured["data"], captured["cookies"], cancelled.is_set)
                    except CamuError as error:
                        raise ProviderError(str(error), needs_sign_in=error.status_code == 401) from None
                return wait_for_export(page, provider, cancelled)
            finally:
                browser.close()
    except Error:
        # Browser exceptions can include page URLs, field values or page content.
        raise ProviderError("The school window closed or could not load. Try again or use manual import.") from None


def wait_for_export(page, provider, cancelled):
    from playwright.sync_api import Error

    deadline = time.monotonic() + SIGN_IN_SECONDS
    opened = False
    while time.monotonic() < deadline and not cancelled.is_set():
        if page.is_closed():
            raise ProviderError("Sign-in window closed. No changes were made.", error_kind="canceled")
        url = urlsplit(page.url)
        if provider == "bennett" and (url.scheme, url.netloc) == ("https", "lms.bennett.edu.in"):
            if url.path == "/calendar/export.php":
                # SSO may replace the page just as the portal becomes ready.
                try:
                    link = read_moodle_export(page)
                    if link:
                        if cancelled.is_set():
                            raise ProviderError("Sign-in canceled. No changes were made.", error_kind="canceled")
                        return link
                    if page.locator('[name="generateurl"]').is_visible():
                        return moodle_export(page, cancelled)
                except Error:
                    pass
            # Some SSO configurations return to the dashboard instead of the requested page.
            if not opened and url.path in ("/", "/my/", "/my/index.php") and page.locator('a[href*="/login/logout.php"]').count():
                opened = True
                page.goto(BENNETT, wait_until="commit")
        page.wait_for_timeout(400)
    raise ProviderError("Sign-in canceled or timed out. Please try again.", error_kind="canceled")


def wait_for_camu_session(page, cancelled):
    from playwright.sync_api import Error

    deadline = time.monotonic() + SIGN_IN_SECONDS
    while time.monotonic() < deadline and not cancelled.is_set():
        if page.is_closed():
            raise ProviderError("Sign-in window closed. No changes were made.", error_kind="canceled")
        for portal_page in page.context.pages:
            try:
                parsed = urlsplit(portal_page.url)
                origin = f"{parsed.scheme}://{parsed.netloc}"
                if origin not in TRUSTED_PORTAL_URLS or parsed.username or parsed.password:
                    continue
                message = portal_page.locator("body").inner_text(timeout=1000).lower()
                if "developer tools" in message and "not allowed" in message:
                    raise ProviderError(
                        "MyCamu blocked sign-in in Daymark's automated browser "
                        "(Developer tools not allowed). Use an authorized ICS or CSV timetable import instead."
                    )
                data = portal_page.evaluate(SESSION_EXPRESSION)
                if isinstance(data, dict):
                    cookies = portal_page.context.cookies([origin + "/"])
                    return {"data": data, "cookies": cookies}
            except Error:
                continue
        page.wait_for_timeout(400)
    raise ProviderError("Sign-in canceled or timed out. Please try again.", error_kind="canceled")


def read_moodle_export(page):
    """Read only the calendar export result on Bennett's own export page."""
    current = urlsplit(page.url)
    if (current.scheme, current.netloc, current.path) != ("https", "lms.bennett.edu.in", "/calendar/export.php"):
        return None
    # Re-check origin and path in the same execution context as the DOM read,
    # so navigation during a sign-in redirect cannot expose another page.
    candidates = page.evaluate("""() => {
      if (location.origin !== 'https://lms.bennett.edu.in' || location.pathname !== '/calendar/export.php') return [];
      return Array.from(document.querySelectorAll('#calendarexporturl, #exporturl, .calendarurl, .calendarurl input, .calendarurl a'))
        .map(element => ({url: element.value || element.href || '', text: element.textContent || ''}));
    }""")
    for candidate in candidates:
        # Moodle versions may present the result as a readonly input, a link
        # or a dedicated text container.
        url = candidate["url"].strip()
        if url:
            try:
                validate_bennett_url(url)
            except ProviderError:
                continue
            return url
        match = re.search(r"https://lms\.bennett\.edu\.in/calendar/export_execute\.php\?\S+", candidate["text"])
        if match:
            link = match.group()
            validate_bennett_url(link)
            return link
    return None


def moodle_export(page, cancelled=None):
    """Generate the subscription link the way the portal's own form does.

    Bennett's export form uses select/name pairs (``events[exportevents]``,
    ``period[timeperiod]``) rather than radio inputs; the old project's
    proven capture set both and clicked generate. Re-check for an already
    generated link first, since Moodle keeps it after generation.
    """
    from playwright.sync_api import Error

    def check_cancelled():
        if cancelled is not None and cancelled.is_set():
            raise ProviderError("Sign-in canceled. No changes were made.", error_kind="canceled")

    check_cancelled()
    if link := read_moodle_export(page):
        check_cancelled()
        return link
    try:
        generated = page.evaluate("""() => {
      if (location.origin !== 'https://lms.bennett.edu.in' || location.pathname !== '/calendar/export.php') return false;
      const select = (name, value) => {
        const element = document.querySelector(`[name="${name}"][value="${value}"],select[name="${name}"]`);
        if (!element || element.disabled) return false;
        if (element.tagName === 'SELECT') {
          if (!Array.from(element.options).some(option => option.value === value && !option.disabled)) return false;
          element.value = value;
        } else element.checked = true;
        element.dispatchEvent(new Event('change', { bubbles: true }));
        return true;
      };
      const all = select('events[exportevents]', 'all');
      const upcoming = select('period[timeperiod]', 'recentupcoming');
      const generate = document.querySelector('[name="generateurl"]');
      if (!all || !upcoming || !generate || generate.disabled) return false;
      if (!window.__daymarkGeneratedCalendar) {
        window.__daymarkGeneratedCalendar = true;
        generate.click();
      }
      return true;
    }""")
    except Error:
        # Moodle can replace the document immediately after the submit. Poll
        # the result rather than submitting again in this case.
        generated = True
    if not generated:
        raise ProviderError("Bennett's calendar export options could not be found. Use Add link or import an ICS instead.")
    for _ in range(25):
        check_cancelled()
        if page.is_closed():
            raise ProviderError("Sign-in window closed. No changes were made.", error_kind="canceled")
        try:
            link = read_moodle_export(page)
        except Error:
            link = None
        if link:
            check_cancelled()
            return link
        page.wait_for_timeout(400)
    raise ProviderError("Bennett did not generate a calendar link. Use Add link or import an ICS instead.")


def validated_weeks(pairs):
    """Only a single source of truth may cover any given date in one batch."""
    weeks = {}
    for week, entries in pairs:
        if week in weeks:
            raise ProviderError("Each timetable week may appear only once")
        weeks[week] = entries
    if not 1 <= len(weeks) <= 12:
        raise ProviderError("Provide between 1 and 12 timetable weeks")
    starts = sorted(datetime.fromisoformat(week) for week in weeks)
    if any(b - a < timedelta(days=7) for a, b in pairwise(starts)):
        raise ProviderError("Timetable weeks in one import must not overlap.")
    return weeks


def parse_week(view):
    zone = ZoneInfo("Asia/Kolkata")

    def local(value):
        instant = datetime.fromisoformat(value)
        if not instant.tzinfo:
            raise ValueError
        return instant.astimezone(zone)

    try:
        start, end = local(view["start"]), local(view["end"])
        if end - start != timedelta(days=7) or start.time() != datetime.min.time() or len(view["rows"]) > 500:
            raise ValueError
        entries = {}
        for row in view["rows"]:
            if row["cancelled"] or row["allDay"]:
                continue
            first, last = local(row["start"]), local(row["end"])
            if not start <= first < last <= end:
                raise ValueError
            record = Record(kind="event", category="class", title=text_value(row["title"], 200),
                            course=text_value(row.get("course"), 80), location=text_value(row.get("location"), 200),
                            start=first.isoformat(), end=last.isoformat())
            entries[identity(record.course, record.title, record.start, record.end)] = record
    except (TypeError, ValueError, KeyError, OverflowError):
        raise ProviderError("MyCamu returned an unfamiliar timetable. Your saved classes are unchanged.") from None
    if not entries:
        raise ProviderError("No active classes found this week. Your saved classes are unchanged.")
    return start.date().isoformat(), entries
