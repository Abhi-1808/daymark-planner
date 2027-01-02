"""Exercise the built Daymark app in Chromium with an isolated workspace."""

import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.demo import demo_records


def free_port():
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return server.getsockname()[1]


def wait_for_server(url, server):
    for _ in range(90):
        if server.poll() is not None:
            raise RuntimeError(f"Daymark server exited ({server.returncode})")
        try:
            if httpx.get(url, timeout=0.5, trust_env=False).is_success:
                return
        except httpx.HTTPError:
            time.sleep(0.1)
    raise RuntimeError("Daymark server did not start")


def exercise(browser, url):
    context = browser.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True, color_scheme="light")
    page = context.new_page()
    page.set_default_timeout(9000)
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(url)
    page.get_by_role("button", name="Open calendar", exact=True).click()
    expect(page.get_by_role("heading", name="Bring in your schedule")).to_be_visible()
    page.get_by_role("button", name="Skip for now").click()
    expect(page.get_by_role("heading", name="Calendar", exact=True)).to_be_visible()
    sample = page.get_by_role("button", name="Load sample data")
    sample.click()
    expect(sample).to_have_count(0)
    page.get_by_role("link", name="Today", exact=True).click()
    expect(page.get_by_role("heading", name="Today", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name="Coming up")).to_be_visible()
    expect(page.locator(".schedule-panel")).to_have_css("backdrop-filter", "none")
    expect(page.locator(".event-row").first).to_have_css("backdrop-filter", "none")
    if screenshot := os.getenv("DAYMARK_SMOKE_SCREENSHOT"):
        page.screenshot(path=screenshot)

    page.get_by_role("link", name="Tasks", exact=True).click()
    page.get_by_role("button", name="New task", exact=True).click()
    page.get_by_label("Title", exact=True).fill("Browser smoke task")
    page.get_by_label("Repeat", exact=True).select_option("daily")
    page.get_by_role("button", name="Save", exact=True).click()
    page.get_by_role("button", name="Complete Browser smoke task").first.click()
    page.get_by_role("button", name="Completed", exact=True).click()
    expect(page.get_by_role("button", name="Reopen Browser smoke task")).to_be_visible()
    page.get_by_role("button", name="Search anything").click()
    page.get_by_placeholder("Search events, tasks, and subjects").fill("smoke task")
    page.locator("dialog").get_by_role("button", name="Browser smoke task").click()
    expect(page.get_by_role("heading", name="Task details")).to_be_visible()
    page.keyboard.press("Escape")

    page.get_by_role("button", name="Create", exact=True).click()
    page.get_by_role("button", name="Quick Add", exact=True).click()
    page.get_by_label("What do you need to do?").fill("Review transactions tomorrow for 30m p1")
    page.get_by_role("button", name="Review draft").click()
    expect(page.get_by_label("Title", exact=True)).to_have_value("Review transactions")
    expect(page.get_by_label("Estimate in minutes")).to_have_value("30")
    page.get_by_role("button", name="Save", exact=True).click()

    page.get_by_role("link", name="Calendar", exact=True).click()
    page.get_by_role("button", name="week", exact=True).click()
    expect(page.locator(".time-grid.week")).to_be_visible()
    page.get_by_role("button", name="day", exact=True).click()
    expect(page.get_by_role("heading", name="Day agenda")).to_be_visible()
    page.get_by_role("button", name="month", exact=True).click()
    page.locator(".date-cell").first.click()
    expect(page.locator(".time-grid.day")).to_be_visible()
    page.get_by_role("button", name="Filters").click()
    expect(page.get_by_text("Sources", exact=True)).to_be_visible()

    page.get_by_role("link", name="Study", exact=True).click()
    tomorrow = (datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)).isoformat()
    page.get_by_label("Planning date").fill(tomorrow)
    page.get_by_label("Review transactions").check()
    page.get_by_role("button", name="Preview study plan").click()
    expect(page.get_by_role("heading", name="Review your study plan")).to_be_visible()
    page.get_by_role("button", name="Confirm and add").click()
    expect(page.get_by_text("1 study blocks added.")).to_be_visible()

    page.get_by_role("button", name="Exam prep", exact=True).click()
    page.get_by_label("Topic 1", exact=True).fill("Indexing and joins")
    page.get_by_role("button", name="Preview revision plan").click()
    expect(page.get_by_role("heading", name="Review your study plan")).to_be_visible()
    page.get_by_role("button", name="Confirm and add").click()
    expect(page.get_by_text("2 study blocks added.")).to_be_visible()

    page.get_by_role("button", name="Attendance", exact=True).click()
    page.get_by_label("Subject", exact=True).select_option("CSE201")
    expect(page.get_by_text("87.5%", exact=True)).to_be_visible()
    page.get_by_role("button", name="Log attendance").click()
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("88.9%", exact=True)).to_be_visible()

    page.get_by_role("link", name="Settings", exact=True).click()
    page.get_by_role("button", name="Toggle dark mode").click()
    expect(page.get_by_label("Color mode")).to_have_value("dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    expect(page.locator("html")).to_have_css("background-color", "rgb(18, 22, 31)")
    expect(page.get_by_role("heading", name="Settings")).to_have_css("font-family", 'Calibri, Carlito, "Segoe UI", system-ui, sans-serif')
    page.reload()
    expect(page.get_by_label("Color mode")).to_have_value("dark")
    if screenshot := os.getenv("DAYMARK_SMOKE_SCREENSHOT"):
        page.screenshot(path=str(Path(screenshot).with_name("daymark-dark.png")))
    page.get_by_label("Import as").select_option("camu")
    page.get_by_label("CSV or ICS file").set_input_files({"name": "timetable.csv", "mimeType": "text/csv",
        "buffer": b"kind,title,course\ntask,Review MyCamu export,CSE201\n"})
    review = page.get_by_role("button", name="Review import")
    confirm = page.get_by_role("button", name="Confirm import")
    review.click()
    expect(confirm).to_be_visible()
    assert not page.evaluate("""async () => (await (await fetch('/api/workspace')).json()).records.some(record => record.title === 'Review MyCamu export')""")
    page.get_by_label("Import mode").select_option("replace")
    expect(confirm).to_have_count(0)
    page.get_by_label("Import mode").select_option("merge")
    review.click()
    confirm.click()
    expect(page.get_by_text("Processed 1 records from timetable.csv.")).to_be_visible()

    # A second merge preserves earlier records. Only a reviewed replacement can remove them.
    second = {"name": "second.csv", "mimeType": "text/csv", "buffer": b"kind,title\ntask,Campus fixture second\n"}
    page.get_by_label("CSV or ICS file").set_input_files(second)
    review.click()
    confirm.click()
    expect(page.get_by_text("Processed 1 records from second.csv.")).to_be_visible()

    def camu_titles():
        return page.evaluate("""async () => (await (await fetch('/api/workspace')).json()).records
          .filter(record => record.source === 'camu').map(record => record.title)""")

    assert {"Review MyCamu export", "Campus fixture second"}.issubset(camu_titles())
    page.get_by_label("CSV or ICS file").set_input_files(second)
    page.get_by_label("Import mode").select_option("replace")
    review.click()
    expect(page.get_by_text("Confirming will remove 1 existing record from this source.")).to_be_visible()
    # Simulate another tab importing a row after this review.
    assert page.evaluate("""async () => {
      const body = 'kind,title\\ntask,Campus fixture concurrent\\n';
      const path = '/api/import/camu?format=csv&mode=merge';
      const reviewed = await fetch(path + '&preview=true', {method: 'POST', body});
      const {revision} = await reviewed.json();
      return (await fetch(path + '&revision=' + encodeURIComponent(revision), {method: 'POST', body})).ok;
    }""")
    confirm.click()
    expect(page.get_by_text("The workspace changed. Review the file again before importing.")).to_be_visible()
    expect(confirm).to_have_count(0)
    assert "Campus fixture concurrent" in camu_titles()
    review.click()
    expect(page.get_by_text("Confirming will remove 2 existing records from this source.")).to_be_visible()
    confirm.click()
    expect(page.get_by_text("Processed 1 records from second.csv.")).to_be_visible()
    assert camu_titles() == ["Campus fixture second"]
    with page.expect_download() as work:
        page.get_by_role("link", name="Export CSV").click()
    assert work.value.suggested_filename == "daymark.csv"

    page.evaluate("navigator.serviceWorker.ready")
    page.wait_for_function("Boolean(navigator.serviceWorker.controller)")
    page.wait_for_function("""async () => {
      const cache = await caches.keys();
      const entries = await (await caches.open(cache.find(key => key.startsWith('daymark-shell-')))).keys();
      return entries.some(item => item.url.endsWith('.woff2')) &&
        entries.some(item => item.url.includes('/bennett-university-library-') && item.url.endsWith('.webp')) &&
        !entries.some(item => item.url.includes('/api/'));
    }""")
    context.set_offline(True)
    page.reload()
    expect(page.get_by_text("Offline view", exact=False)).to_be_visible()
    expect(page.get_by_role("button", name="Save preferences")).to_be_disabled()
    context.set_offline(False)
    expect(page.get_by_text("Offline view", exact=False)).to_have_count(0)
    assert not errors, errors
    context.close()


def mobile(browser, url):
    phone = browser.new_context(viewport={"width": 360, "height": 800}, is_mobile=True,
                                device_scale_factor=2, has_touch=True, color_scheme="dark")
    page = phone.new_page()
    page.goto(url)
    expect(page.locator("html")).to_have_css("background-color", "rgb(18, 22, 31)")
    page.get_by_role("button", name="Open calendar", exact=True).click()
    expect(page.get_by_role("heading", name="Calendar", exact=True)).to_be_visible()
    page.get_by_role("link", name="Today", exact=True).click()
    expect(page.get_by_role("heading", name="Today", exact=True)).to_be_visible()
    expect(page.get_by_role("navigation", name="Mobile workspace")).to_be_visible()
    if screenshot := os.getenv("DAYMARK_SMOKE_SCREENSHOT"):
        page.screenshot(path=str(Path(screenshot).with_name("daymark-glass-mobile.png")))
    page.get_by_role("link", name="Calendar", exact=True).click()
    page.get_by_role("button", name="week", exact=True).click()
    expect(page.locator(".time-grid.week")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    page.get_by_role("link", name="Settings", exact=True).click()
    page.get_by_label("Color mode").select_option("light")
    expect(page.locator("html")).to_have_css("background-color", "rgb(233, 239, 250)")
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    phone.close()


def protected_login(browser, url, password, width, height):
    context = browser.new_context(viewport={"width": width, "height": height}, color_scheme="dark",
                                  has_touch=width < 600, is_mobile=width < 600)
    page = context.new_page()
    page_errors = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    page.goto(url + "/#study")
    cover = page.get_by_role("heading", name="Plan study time")
    login = page.get_by_role("button", name="Log in", exact=True)
    expect(cover).to_be_visible()
    expect(page.get_by_role("link", name="Calendar", exact=True)).to_have_count(0)
    assert page.evaluate("document.documentElement.scrollWidth") == width
    login.click()
    field = page.get_by_label("Workspace password")
    expect(field).to_be_focused()
    page.get_by_role("button", name="Back", exact=True).click()
    expect(login).to_be_focused()
    login.click()
    field.fill("wrong-demo-entry")
    login.click()
    expect(page.get_by_role("alert")).to_have_text("Incorrect password")
    field.fill(password)
    login.click()
    calendar = page.get_by_role("heading", name="Calendar", exact=True)
    skip = page.get_by_role("button", name="Skip for now")
    expect(calendar.or_(skip).first).to_be_visible()
    if skip.is_visible():
        skip.click()
    expect(calendar).to_be_visible()
    page.get_by_role("button", name="day", exact=True).click()
    show_demo_day(page)
    page.get_by_role("button", name="month", exact=True).click()
    expect(page).to_have_url(url + "/#calendar")
    snapshot_absent = """async () => new Promise((resolve, reject) => {
      const open = indexedDB.open('daymark-view', 1);
      open.onupgradeneeded = () => open.result.createObjectStore('workspace');
      open.onerror = () => reject(open.error);
      open.onsuccess = () => {
        const db = open.result;
        const tx = db.transaction('workspace', 'readonly');
        const result = tx.objectStore('workspace').get('snapshot');
        tx.oncomplete = () => { db.close(); resolve(!result.result); };
      };
    })"""
    seed_legacy_snapshot = """async () => new Promise((resolve, reject) => {
      const open = indexedDB.open('daymark-view', 1);
      open.onerror = () => reject(open.error);
      open.onsuccess = () => {
        const db = open.result;
        const tx = db.transaction('workspace', 'readwrite');
        tx.objectStore('workspace').put({workspace: {protected: false, records: [{title: 'Legacy fixture'}]}, saved: Date.now()}, 'snapshot');
        tx.oncomplete = () => { db.close(); resolve(); };
      };
    })"""
    # Password-protected data is never saved to the workspace cache.
    page.wait_for_function(snapshot_absent)
    if width == 1366:
        page.evaluate(seed_legacy_snapshot)
        assert not page.evaluate(snapshot_absent)
    page.reload()
    expect(calendar).to_be_visible()
    page.wait_for_function(snapshot_absent)
    if width == 1366:
        page.evaluate("navigator.serviceWorker.ready")
        page.wait_for_function("Boolean(navigator.serviceWorker.controller)")
        page.evaluate(seed_legacy_snapshot)
        context.set_offline(True)
        expect(page.get_by_text("Connect to the Daymark server to open this private workspace.")).to_be_visible()
        expect(cover).to_be_visible()
        expect(calendar).to_have_count(0)
        page.wait_for_function(snapshot_absent)
        page.reload()
        expect(cover).to_be_visible()
        expect(page.get_by_text("Connect to the Daymark server to open this private workspace.")).to_be_visible()
        expect(page.get_by_text("Offline view", exact=False)).to_have_count(0)
        page.wait_for_function(snapshot_absent)
        context.set_offline(False)
        expect(calendar).to_be_visible()
    for section in ["Today", "Tasks", "Study", "Settings"]:
        page.get_by_role("link", name=section, exact=True).click()
        expect(page.get_by_role("heading", name=section, exact=True)).to_be_visible()
    if width == 390:
        page.get_by_role("button", name="Clear workspace", exact=True).click()
        purge = page.get_by_role("button", name="Permanently clear workspace")
        expect(purge).to_be_disabled()
        page.get_by_label("Type CLEAR to confirm").fill("CLEAR")
        expect(purge).to_be_enabled()
        purge.click()
        expect(cover).to_be_visible()
        expect(login).to_be_enabled()
        page.wait_for_function(snapshot_absent)
        login.click()
        field.fill(password)
        login.click()
        expect(calendar.or_(skip).first).to_be_visible()
        assert page.evaluate("""async () => (await (await fetch('/api/workspace')).json()).records.length === 0""")
        assert not page_errors, page_errors
        context.close()
        return
    page.get_by_role("button", name="Sign out").click()
    expect(cover).to_be_visible()
    page.goto(url + "/#calendar")
    expect(login).to_be_enabled()
    expect(calendar).to_have_count(0)
    assert not page_errors, page_errors
    context.close()


def protected_revocation(browser, url, password):
    """A protected tab must lock when its session is revoked elsewhere."""
    context = browser.new_context(viewport={"width": 1366, "height": 900}, color_scheme="dark")
    page = context.new_page()
    page.goto(url + "/#study")
    cover = page.get_by_role("heading", name="Plan study time")
    cover.wait_for()
    page.get_by_role("button", name="Log in", exact=True).click()
    page.get_by_label("Workspace password").fill(password)
    page.get_by_role("button", name="Log in", exact=True).click()
    calendar = page.get_by_role("heading", name="Calendar", exact=True)
    skip = page.get_by_role("button", name="Skip for now")
    expect(calendar.or_(skip).first).to_be_visible()
    if skip.is_visible():
        skip.click()
    expect(calendar).to_be_visible()
    if page.get_by_role("button", name="Load sample data").count():
        page.get_by_role("button", name="Load sample data").click()
    # Simulate the session being revoked elsewhere, then poke a visible refresh.
    assert page.evaluate("""async () => {
      const response = await fetch('/api/logout', {method: 'POST'});
      return response.ok;
    }""")
    page.evaluate("""() => {
      document.dispatchEvent(new Event('visibilitychange'));
      window.dispatchEvent(new Event('focus'));
    }""")
    expect(cover).to_be_visible()
    expect(calendar).to_have_count(0)
    assert page.evaluate("""async () => new Promise(resolve => {
      const open = indexedDB.open('daymark-view', 1);
      open.onsuccess = () => {
        const db = open.result;
        const tx = db.transaction('workspace', 'readonly');
        const result = tx.objectStore('workspace').get('snapshot');
        tx.oncomplete = () => { db.close(); resolve(!result.result); };
      };
    })""")
    context.close()


def school_windows(browser):
    sys.path.insert(0, str(ROOT))
    from backend.campus import BENNETT, CAMU, wait_for_camu_session, wait_for_export
    from backend.providers import ProviderError

    assert CAMU == "https://student.bennetterp.camu.in/v2/?id=c535636f2d99a84e9bd26d345aaf04a9"
    context = browser.new_context(timezone_id="Asia/Kolkata")
    page = context.new_page()
    cancelled = threading.Event()
    # Only synthetic pages can be reached from this context.
    context.route("**/*", lambda request: request.abort())
    context.route(BENNETT, lambda route: route.fulfill(content_type="text/html", body="""
      <form onsubmit="return false">
        <select name="events[exportevents]"><option value="selected">Selected events</option><option value="all">All events</option></select>
        <select name="period[timeperiod]"><option value="recent">Recent</option><option value="recentupcoming">Recent and upcoming</option></select>
        <input type="submit" name="generateurl" onclick="
          if (document.querySelector('[name=&quot;events[exportevents]&quot;]').value==='all' &&
              document.querySelector('[name=&quot;period[timeperiod]&quot;]').value==='recentupcoming') {
            document.querySelector('#calendarexporturl').value='https://lms.bennett.edu.in/calendar/export_execute.php?userid=7&amp;authtoken=mock';
            document.querySelector('.calendarurl').hidden=false;
          }">
      </form>
      <div hidden class="calendarurl"><input id="calendarexporturl" readonly value=""></div>
    """))
    page.goto(BENNETT)
    assert wait_for_export(page, "bennett", cancelled).endswith("userid=7&authtoken=mock")
    context.route("https://student.bennetterp.camu.in/**", lambda route: route.fulfill(content_type="text/html", body="""
      <script>
        localStorage.setItem('ngStorage-LoginDetails', JSON.stringify({
          Type:'student', t:'mock-api-key', Student:[{StuID:'student-7'}]
        }));
        localStorage.setItem('ngStorage-progressionData', JSON.stringify([{StuID:'student-7'}]));
        document.cookie = 'session=mock-session; Secure; SameSite=None; path=/';
      </script>
    """))
    page.goto(CAMU)
    captured = wait_for_camu_session(page, cancelled)
    assert captured["data"]["logindetails"]["Type"] == "student"
    assert captured["data"]["progressionData"][0]["StuID"] == "student-7"
    assert any(cookie["value"] == "mock-session" for cookie in captured["cookies"])
    context.close()

    blocked_context = browser.new_context()
    blocked_context.route("https://student.bennetterp.camu.in/**", lambda route: route.fulfill(
        content_type="text/html", body="<p>Developer tools not allowed</p>"))
    blocked_page = blocked_context.new_page()
    blocked_page.goto(CAMU)
    try:
        wait_for_camu_session(blocked_page, cancelled)
    except ProviderError as error:
        assert "Developer tools not allowed" in str(error)
        assert "ICS or CSV" in str(error)
    else:
        raise AssertionError("Expected the MyCamu browser restriction to be reported.")
    blocked_context.close()


def onboarding(browser, url):
    context = browser.new_context(viewport={"width": 360, "height": 800}, color_scheme="dark")
    page = context.new_page()
    page.goto(url)
    page.get_by_role("button", name="Open calendar").click()
    expect(page.get_by_role("heading", name="Bring in your schedule")).to_be_visible()
    expect(page.get_by_text("Ask whoever installed Daymark to enable Google sign-in.", exact=False)).to_be_visible()
    expect(page.get_by_text("Ask whoever installed Daymark to enable Microsoft sign-in.", exact=False)).to_be_visible()
    expect(page.get_by_role("button", name="Sign in to Bennett LMS")).to_be_visible()
    expect(page.get_by_role("button", name="Try MyCamu Microsoft sign-in")).to_have_count(0)
    page.get_by_text("Paste a Bennett LMS link or upload a timetable", exact=True).click()
    expect(page.get_by_text("Automatic MyCamu sign-in and refresh are unavailable pending a supported integration.", exact=False)).to_be_visible()
    bennett_calls = {"count": 0}

    def bennett_result(route):
        if bennett_calls["count"] == 1:
            route.fulfill(status=422, json={"detail": "Try again later."})
        else:
            route.fulfill(json={"totals": {"event": 0, "task": 0}})
        bennett_calls["count"] += 1

    page.route("**/api/connections/bennett/browser", bennett_result)
    page.get_by_role("button", name="Sign in to Bennett LMS").click()
    expect(page.get_by_text("Bennett LMS sign-in successful. 0 events and 0 tasks imported.")).to_be_visible()
    page.get_by_role("link", name="Settings", exact=True).click()
    expect(page.get_by_role("button", name="Sign in to Bennett LMS")).to_be_visible()
    page.get_by_role("button", name="Sign in to Bennett LMS").click()
    expect(page.get_by_text("Try again later.")).to_be_visible()
    page.get_by_role("button", name="Sign in to Bennett LMS").click()
    expect(page.get_by_text("Bennett LMS sign-in successful. 0 events and 0 tasks imported.")).to_be_visible()
    page.get_by_role("link", name="Settings", exact=True).click()
    expect(page.get_by_role("button", name="Try MyCamu Microsoft sign-in")).to_have_count(0)
    expect(page.get_by_role("button", name="Upload timetable")).to_be_visible()
    expect(page.get_by_text("Automatic sign-in is unavailable pending a supported integration.", exact=False)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    page.get_by_role("button", name="Add link").click()
    expect(page.get_by_label("Bennett LMS calendar export link")).to_be_focused()
    for name, destination in [
        ("Open Bennett LMS in a new tab", "https://lms.bennett.edu.in/calendar/export.php"),
        ("Open MyCamu in a new tab", "https://student.bennetterp.camu.in/v2/?id=c535636f2d99a84e9bd26d345aaf04a9"),
    ]:
        context.route(destination, lambda route: route.fulfill(status=200, body="School sign-in fixture"))
        link = page.get_by_role("link", name=name)
        with page.expect_popup() as new_tab:
            link.click()
        popup = new_tab.value
        expect(popup).to_have_url(destination)
        assert popup.evaluate("window.opener === null")
        popup.close()
    page.get_by_role("link", name="Settings", exact=True).click()
    page.get_by_role("button", name="Upload timetable").click()
    expect(page.get_by_label("Timetable file")).to_be_focused()
    page.get_by_label("Timetable file").set_input_files({"name": "timetable.csv", "mimeType": "text/csv",
        "buffer": b"kind,title\ntask,Plan campus study\n"})
    page.get_by_role("button", name="Review import").click()
    expect(page.get_by_text("Import review", exact=True)).to_be_visible()
    page.get_by_role("button", name="Confirm import").click()
    expect(page.get_by_text("1 task imported.", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    page.get_by_role("button", name="View calendar").click()
    expect(page.get_by_role("heading", name="Calendar", exact=True)).to_be_visible()
    context.close()


def school_outlook_timetable(browser, url):
    """School timetable controls use Microsoft consent and refresh routes only."""
    context = browser.new_context(viewport={"width": 360, "height": 800})
    page = context.new_page()
    calls = {"start": 0, "sync": 0}
    totals = {"event": 2, "task": 1, "course": 0, "attendance": 0}

    def workspace(route):
        data = route.fetch().json()
        microsoft = data["connections"]["microsoft"]
        microsoft.update(available=True, shared_calendars=True)
        if calls["start"]:
            microsoft.update(connected=True, state="ready", sync_state="success",
                             synced=datetime.now(ZoneInfo("UTC")).isoformat(), totals=totals,
                             access={"calendar": True, "tasks": True, "shared": calls["start"] > 1, "mail": False})
        route.fulfill(json=data)

    def start(route):
        assert route.request.method == "POST"
        calls["start"] += 1
        route.fulfill(json={"url": url + "/?connection=connected&provider=microsoft#connect"})

    def sync(route):
        assert route.request.method == "POST"
        calls["sync"] += 1
        route.fulfill(json={"sync_state": "success", "totals": totals})

    page.route("**/api/workspace", workspace)
    page.route("**/api/connections/microsoft/start?onboarding=true", start)
    page.route("**/api/connections/microsoft/sync", sync)
    page.goto(url)
    page.get_by_role("button", name="Open calendar").click()
    expect(page.get_by_text("If Bennett publishes or shares your timetable there", exact=False)).to_be_visible()
    expect(page.get_by_role("link", name="Open MyCamu in a new tab")).to_be_visible()
    page.get_by_role("button", name="Connect school Outlook").click()
    expect(page.get_by_text("Reconnect Microsoft to grant shared calendar access.")).to_be_visible()
    expect(page.get_by_text("Shared calendar access is granted.", exact=False)).to_have_count(0)
    page.get_by_role("button", name="Reconnect school Outlook").click()
    expect(page.get_by_text("Shared calendar access is granted. Bennett must still publish a timetable to your account.")).to_be_visible()
    page.get_by_role("button", name="Refresh school Outlook").click()
    expect(page.get_by_text("Outlook refreshed. 2 events and 1 task imported.")).to_be_visible()
    page.get_by_role("link", name="Settings", exact=True).click()
    page.get_by_role("button", name="Refresh school Outlook").click()
    expect(page.get_by_text("Outlook refreshed. 2 events and 1 task imported.")).to_be_visible()
    expect(page.get_by_role("button", name="Try MyCamu Microsoft sign-in")).to_have_count(0)
    assert calls == {"start": 2, "sync": 2}
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    context.close()


def classic_outlook(browser, url):
    context = browser.new_context(viewport={"width": 360, "height": 800})
    page = context.new_page()
    connected = False
    totals = {"event": 1, "task": 1, "course": 0, "attendance": 0}

    def workspace(route):
        data = route.fetch().json()
        outlook = data["connections"]["microsoft"]
        outlook.update(graph_available=False, available=connected, desktop={"supported": True, "installed": True})
        if connected:
            outlook.update(mode="desktop", connected=True, state="ready", sync_state="success", totals=totals,
                           access={"calendar": True, "tasks": True, "shared": False, "mail": False},
                           synced=datetime.now(ZoneInfo("UTC")).isoformat())
        route.fulfill(json=data)

    def connect(route):
        nonlocal connected
        assert route.request.method == "POST"
        assert route.request.post_data_json == {"account": ""}
        connected = True
        route.fulfill(json={"sync_state": "success", "totals": totals})

    page.route("**/api/workspace", workspace)
    page.route("**/api/connections/microsoft/desktop", connect)
    page.goto(url)
    page.get_by_role("button", name="Open calendar").click()
    page.get_by_role("button", name="Connect Classic Outlook").click()
    expect(page.get_by_text("1 event and 1 task imported.", exact=True).first).to_be_visible()
    expect(page.get_by_role("button", name="Reconnect Classic Outlook")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    context.close()


@contextmanager
def serve_restartable(password=""):
    """Start Daymark on a disposable DB that persists across explicit stop/restart cycles."""
    temp = tempfile.mkdtemp(prefix="daymark-restart-")
    db_path = Path(temp) / "smoke.sqlite3"
    state = {"server": None, "url": None, "port": None}

    def stop():
        server = state["server"]
        if server is None:
            return
        state["server"] = None
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=8)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)

    def start():
        prev_port = state["port"]
        stop()
        port = free_port()
        while port == prev_port:
            port = free_port()
        url = f"http://localhost:{port}"
        env = {**os.environ, "DAYMARK_ORIGIN": url, "DAYMARK_DB": str(db_path),
               "DISPLAY": os.getenv("DISPLAY") or ":99",
               "DAYMARK_PASSWORD": password, "DAYMARK_SYNC_SECONDS": "0", "DAYMARK_CAMU_FILE": "",
               "DAYMARK_BENNETT_ICS": "", "DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE": "",
               "DAYMARK_GOOGLE_CLIENT_ID": "", "DAYMARK_GOOGLE_CLIENT_SECRET": "",
               "DAYMARK_MICROSOFT_CLIENT_ID": "", "DAYMARK_MICROSOFT_CLIENT_SECRET": "",
               "DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE": ""}
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1",
                                   "--port", str(port), "--no-access-log"], cwd=ROOT, env=env)
        state["server"] = server
        state["url"] = url
        state["port"] = port
        wait_for_server(url, server)
        return url

    class _Handle:
        @property
        def url(self):
            return state["url"]

        def restart(self):
            return start()

    try:
        start()
        yield _Handle()
    finally:
        stop()
        for _ in range(15):
            try:
                shutil.rmtree(temp, ignore_errors=False)
                break
            except PermissionError:
                time.sleep(0.2)
        else:
            shutil.rmtree(temp, ignore_errors=True)


@contextmanager
def serve(password=""):
    port = free_port()
    url = f"http://localhost:{port}"
    # On Windows the uvicorn process can hold sqlite's .lock/.wal briefly after
    # terminate(); use ignore_cleanup_errors so a transient lock does not fail
    # the run after everything passed.
    temp = tempfile.mkdtemp(prefix="daymark-smoke-")
    env = {**os.environ, "DAYMARK_ORIGIN": url, "DAYMARK_DB": str(Path(temp) / "smoke.sqlite3"),
           "DISPLAY": os.getenv("DISPLAY") or ":99",
           "DAYMARK_PASSWORD": password, "DAYMARK_SYNC_SECONDS": "0", "DAYMARK_CAMU_FILE": "", "DAYMARK_BENNETT_ICS": "",
           "DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE": "", "DAYMARK_GOOGLE_CLIENT_ID": "", "DAYMARK_GOOGLE_CLIENT_SECRET": "",
            "DAYMARK_MICROSOFT_CLIENT_ID": "", "DAYMARK_MICROSOFT_CLIENT_SECRET": "",
            "DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE": ""}
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1",
                               "--port", str(port), "--no-access-log"], cwd=ROOT, env=env)
    try:
        wait_for_server(url, server)
        yield url
    finally:
        server.terminate()
        server.wait(timeout=8)
        for _ in range(10):
            try:
                shutil.rmtree(temp, ignore_errors=False)
                break
            except PermissionError:
                time.sleep(0.2)
        else:
            shutil.rmtree(temp, ignore_errors=True)


def a11y_dialogs(browser, url):
    """A11Y-01 (#26): dialog accessible names, search input label, Escape focus restore, and Tab wrap."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    page = context.new_page()
    try:
        page.goto(url + "/#settings")
        open_btn = page.get_by_role("button", name="Open calendar", exact=True)
        skip = page.get_by_role("button", name="Skip for now")
        create_btn = page.get_by_role("button", name="Create", exact=True)
        expect(open_btn.or_(skip).or_(create_btn).first).to_be_visible()
        if open_btn.is_visible():
            open_btn.click()
            expect(skip.or_(create_btn).first).to_be_visible()
        if skip.is_visible():
            skip.click()
        # 1. New event dialog opened from + New dropdown menu.
        create_btn = page.get_by_role("button", name="Create", exact=True)
        create_btn.click()
        page.get_by_role("banner").get_by_role("button", name="New event", exact=True).click()
        event_dialog = page.get_by_role("dialog", name="New event", exact=True)
        expect(event_dialog).to_be_visible()
        # Focus containment: Tab wraps from last focusable to first, Shift+Tab wraps back.
        save_btn = event_dialog.get_by_role("button", name="Save", exact=True)
        close_btn = event_dialog.get_by_role("button", name="Close dialog", exact=True)
        save_btn.focus()
        page.keyboard.press("Tab")
        expect(close_btn).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(save_btn).to_be_focused()
        # Escape closes and restores focus to + New trigger.
        page.keyboard.press("Escape")
        expect(event_dialog).to_have_count(0)
        expect(create_btn).to_be_focused()

        # 2. New task dialog opened from + New dropdown menu.
        create_btn.click()
        page.get_by_role("banner").get_by_role("button", name="New task", exact=True).click()
        task_dialog = page.get_by_role("dialog", name="New task", exact=True)
        expect(task_dialog).to_be_visible()
        page.keyboard.press("Escape")
        expect(task_dialog).to_have_count(0)
        expect(create_btn).to_be_focused()

        # 3. Search dialog + explicit searchbox accessible name + Tab wrap + focus restore.
        search_btn = page.get_by_role("button", name="Search anything", exact=True)
        search_btn.click()
        search_dialog = page.get_by_role("dialog", name="Search your workspace", exact=True)
        expect(search_dialog).to_be_visible()
        search_box = search_dialog.get_by_role("searchbox", name="Search events, tasks, and subjects", exact=True)
        expect(search_box).to_be_visible()
        search_close = search_dialog.get_by_role("button", name="Close dialog", exact=True)
        search_box.focus()
        expect(search_box).to_be_focused()
        page.keyboard.press("Tab")
        expect(search_close).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(search_box).to_be_focused()
        page.keyboard.press("Shift+Tab")
        expect(search_close).to_be_focused()
        page.keyboard.press("Escape")
        expect(search_dialog).to_have_count(0)
        expect(search_btn).to_be_focused()
    finally:
        context.close()


def a11y_responsive_settings(browser, url):
    """A11Y-02 (#27): connector reflow at high zoom, distinct Sync button names, mobile Calendar cue."""
    def enter_workspace(page, route):
        page.goto(f"{url}/#{route}")
        open_btn = page.get_by_role("button", name="Open calendar", exact=True)
        skip = page.get_by_role("button", name="Skip for now")
        nav_link = page.get_by_role("link", name=route.capitalize(), exact=True)
        expect(open_btn.or_(skip).or_(nav_link).first).to_be_visible()
        if open_btn.is_visible():
            open_btn.click()
            expect(skip.or_(nav_link).first).to_be_visible()
        if skip.is_visible():
            skip.click()
        page.get_by_role("link", name=route.capitalize(), exact=True).click()

    def mock_connected(page):
        def fulfill(route):
            resp = route.fetch()
            data = resp.json()
            stamp = "2027-01-01T02:41:00+05:30"
            data["connections"] = {
                "google": {"available": True, "configured": True, "connected": True, "synced": stamp, "totals": {"event": 3, "task": 1}},
                "microsoft": {"available": True, "configured": True, "connected": True, "synced": stamp, "graph_available": False, "desktop": {"supported": True, "installed": True}, "totals": {"event": 2}},
                "bennett": {"available": True, "configured": True, "connected": True, "browser": True, "synced": stamp, "totals": {"event": 0}},
                "camu": {"available": False, "configured": False, "connected": False},
            }
            route.fulfill(response=resp, json=data)
        page.route("**/api/workspace", fulfill)

    # 1. Connected Settings at 768x520, 640x480 (~200% zoom), and 1366x900 (dark + light).
    for vw, vh, scheme, min_width in ((768, 520, "dark", 200), (640, 480, "dark", 200), (640, 480, "light", 200), (1366, 900, "dark", 400)):
        ctx = browser.new_context(viewport={"width": vw, "height": vh}, color_scheme=scheme)
        page = ctx.new_page()
        try:
            mock_connected(page)
            enter_workspace(page, "settings")
            # Distinct accessible names retaining the full visible label ("Sync now") per WCAG 2.5.3.
            for label in (
                "Sync now — Google Calendar and Tasks",
                "Sync now — Microsoft Outlook",
                "Sync now — Bennett LMS",
            ):
                btn = page.get_by_role("button", name=label, exact=True)
                expect(btn).to_be_visible()
                if vw == 640 and scheme == "dark":
                    btn.focus()
                    expect(btn).to_be_focused()
            widths = page.evaluate("""() => [...document.querySelectorAll('.provider-description')].map(el => Math.round(el.getBoundingClientRect().width))""")
            assert widths and min(widths) >= min_width, f"{vw}x{vh} {scheme} narrow provider descriptions: {widths}"
            assert page.evaluate("document.documentElement.scrollWidth <= document.documentElement.clientWidth"), f"{vw}x{vh} horizontal overflow"
        finally:
            ctx.close()

    # 2. Mobile Calendar 400x661 month view: scroll cue visible and all 7 weekdays remain accessible.
    ctx = browser.new_context(viewport={"width": 400, "height": 661}, color_scheme="dark")
    page = ctx.new_page()
    try:
        enter_workspace(page, "calendar")
        page.get_by_role("button", name="month", exact=True).click()
        expect(page.locator(".month-scroll-cue")).to_be_visible()
        for day_name in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"):
            expect(page.locator(".weekday").filter(has_text=day_name)).to_have_count(1)
        # Scroll horizontally and verify Sunday becomes actually visible within the scroll viewport.
        sunday_state = page.evaluate("""() => {
            const scroller = document.querySelector('.month-scroll');
            const sun = [...document.querySelectorAll('.weekday')].find(el => el.textContent.trim() === 'Sun');
            if (!scroller || !sun) return null;
            const before = sun.getBoundingClientRect();
            const srBefore = scroller.getBoundingClientRect();
            scroller.scrollLeft = scroller.scrollWidth;
            const after = sun.getBoundingClientRect();
            const srAfter = scroller.getBoundingClientRect();
            return {
                scrolled: scroller.scrollLeft > 0,
                sunClippedBefore: before.right > srBefore.right + 1,
                sunVisibleAfter: after.left >= srAfter.left - 1 && after.right <= srAfter.right + 1,
            };
        }""")
        assert sunday_state and sunday_state["scrolled"] and sunday_state["sunVisibleAfter"], f"Sunday not visible after scroll: {sunday_state}"
    finally:
        ctx.close()


def show_demo_day(page, zone="Asia/Kolkata"):
    """Ensure the day view aligns with the server-seeded demo day only across an exact +1 day rollover.

    Never navigates to mask an unrelated rendering or date-calculation defect:
    - If seeded_day == visible_day: zero navigation (asserts immediately).
    - If seeded_day == visible_day + 1 day: steps forward exactly once to seeded_day.
    - Any other mismatch fails loudly without navigating.
    Returns True if a +1 day rollover step occurred, False otherwise.
    """
    captured = {}

    def on_workspace(response):
        if response.url.endswith("/api/workspace") and response.status == 200:
            try:
                data = response.json()
                for rec in data.get("records", []):
                    if rec.get("title") == "Database Systems Lab" and rec.get("start"):
                        dt = datetime.fromisoformat(rec["start"].replace("Z", "+00:00"))
                        captured["seeded_day"] = dt.astimezone(ZoneInfo(zone)).date()
                        break
            except (ValueError, KeyError, TypeError):
                pass

    page.on("response", on_workspace)
    try:
        sample = page.get_by_role("button", name="Load sample data")
        if sample.count():
            with page.expect_response(lambda r: r.url.endswith("/api/workspace") and r.status == 200):
                sample.click()
            expect(sample).to_have_count(0)
        elif "seeded_day" not in captured:
            data = page.evaluate("async () => (await fetch('/api/workspace')).json()")
            for rec in data.get("records", []):
                if rec.get("title") == "Database Systems Lab" and rec.get("start"):
                    dt = datetime.fromisoformat(rec["start"].replace("Z", "+00:00"))
                    captured["seeded_day"] = dt.astimezone(ZoneInfo(zone)).date()
                    break
    finally:
        page.remove_listener("response", on_workspace)

    heading = page.locator(".calendar-navigation h2")
    visible_text = heading.inner_text().strip()
    visible_day = datetime.strptime(visible_text, "%A, %d %B %Y").date()
    seeded_day = captured.get("seeded_day")
    assert seeded_day is not None, "Seeded 'Database Systems Lab' event date not found in /api/workspace"

    navigated = False
    if seeded_day == visible_day + timedelta(days=1):
        # Exact +1 day rollover between browser load and POST /api/demo.
        page.get_by_role("button", name="Next period", exact=True).click()
        navigated = True
        updated_day = datetime.strptime(heading.inner_text().strip(), "%A, %d %B %Y").date()
        assert updated_day == seeded_day, f"Expected heading {seeded_day} after rollover step, got {updated_day}"
    else:
        assert seeded_day == visible_day, (
            f"Unexpected day mismatch (visible={visible_day}, seeded={seeded_day}); refusing to mask defect"
        )

    expect(page.locator(".timed-item").filter(has_text="Database Systems Lab")).to_be_visible()
    return navigated


def midnight_rollover_smoke(browser):
    """TEST-01 (#24): deterministic same-day control + midnight, month-end, and year-end IST rollovers."""
    cases = (
        ("same_day_control", "2027-01-05T10:00:00Z", "2027-01-05T10:00:05Z", "Tuesday, 5 January 2027", False),
        ("midnight", "2027-01-05T18:29:50Z", "2027-01-05T18:30:05Z", "Wednesday, 6 January 2027", True),
        ("month_end", "2026-11-30T18:29:50Z", "2026-11-30T18:30:05Z", "Tuesday, 1 December 2026", True),
        ("year_end", "2026-12-31T18:29:50Z", "2026-12-31T18:30:05Z", "Friday, 1 January 2027", True),
    )
    for label, client_utc, server_utc, expected_heading, expect_step in cases:
        with serve() as url:
            context = browser.new_context(viewport={"width": 1366, "height": 900}, timezone_id="Asia/Kolkata")
            page = context.new_page()
            try:
                # Freeze the browser clock strictly so CI runner speed cannot affect Date.now() or intervals.
                page.clock.install(time=client_utc)
                page.clock.pause_at(client_utc)

                def handle_workspace(route, _req=None, s_utc=server_utc):
                    resp = route.fetch()
                    data = resp.json()
                    if page.evaluate("window.__daymarkDemoSeeded"):
                        server_dt = datetime.fromisoformat(s_utc.replace("Z", "+00:00"))

                        class FrozenDT(datetime):
                            @classmethod
                            def now(cls, tz=None):
                                return server_dt.astimezone(tz) if tz else server_dt

                        with patch("backend.demo.datetime", FrozenDT):
                            seeded = demo_records("Asia/Kolkata")
                        data["records"] = [
                            {**rec.model_dump(), "id": f"demo-{key}", "source": "demo", "modified": s_utc}
                            for key, rec in seeded.items()
                        ]
                        data["revision"] = "rev-demo-rollover"
                    route.fulfill(response=resp, json=data)

                page.add_init_script("window.__daymarkDemoSeeded = false;")
                page.route("**/api/workspace", handle_workspace)
                page.route("**/api/demo", lambda route: (
                    page.evaluate("window.__daymarkDemoSeeded = true"),
                    route.fulfill(status=200, content_type="application/json", body='{"count": 22}'),
                ))
                page.goto(url + "/#calendar")
                open_btn = page.get_by_role("button", name="Open calendar", exact=True)
                skip = page.get_by_role("button", name="Skip for now")
                expect(open_btn.or_(skip).first).to_be_visible()
                if open_btn.is_visible():
                    open_btn.click()
                    expect(skip).to_be_visible()
                skip.click()
                page.get_by_role("button", name="day", exact=True).click()
                navigated = show_demo_day(page)
                assert navigated is expect_step, f"{label}: expected navigated={expect_step}, got {navigated}"
                expect(page.locator(".calendar-navigation h2")).to_have_text(expected_heading)
            finally:
                context.close()


def restore_contract(browser, url):
    def check_case(can_restore_mode, expect_enabled):
        context = browser.new_context(viewport={"width": 1366, "height": 900}, color_scheme="dark")
        page = context.new_page()

        def intercept(route):
            response = route.fetch()
            payload = response.json()
            payload["records"] = []
            if can_restore_mode == "omit":
                payload.pop("can_restore", None)
            else:
                payload["can_restore"] = can_restore_mode
            for conn in payload.get("connections", {}).values():
                conn["connected"] = False
            route.fulfill(response=response, json=payload)

        try:
            page.route("**/api/workspace", intercept)
            page.goto(url + "/#settings")
            open_btn = page.get_by_role("button", name="Open calendar", exact=True)
            skip = page.get_by_role("button", name="Skip for now")
            nav_link = page.get_by_role("link", name="Settings", exact=True)
            expect(open_btn.or_(skip).or_(nav_link).first).to_be_visible()
            if open_btn.is_visible():
                open_btn.click()
                expect(skip.or_(nav_link).first).to_be_visible()
            if skip.is_visible():
                skip.click()
            nav_link.click()
            file_input = page.get_by_label("Daymark backup file")
            if expect_enabled:
                expect(file_input).to_be_enabled()
                expect(page.get_by_text("Restore a backup into this empty workspace.")).to_be_visible()
            else:
                expect(file_input).to_be_disabled()
                expect(page.get_by_role("button", name="Restore workspace")).to_be_disabled()
                expect(page.get_by_text("Restore requires an empty workspace with no connected accounts or running imports.")).to_be_visible()
        finally:
            context.close()

    check_case(False, False)
    check_case("omit", False)
    check_case(True, True)


def multi_week_import_lifecycle(browser, fmt):
    """Phase 2 (#23): real UI multi-week import lifecycle (CSV or ICS) with restart persistence."""
    assert fmt in ("csv", "ics")
    target_source = "camu" if fmt == "csv" else "bennett-lms"
    other_source = "ics" if fmt == "csv" else "csv"
    zone = ZoneInfo("Asia/Kolkata")
    base_day = datetime.now(zone).date() + timedelta(days=7)
    d0 = base_day
    d7 = base_day + timedelta(days=7)
    d14 = base_day + timedelta(days=14)
    d21 = base_day + timedelta(days=21)

    def utc_iso(day, hour, minute):
        return datetime(day.year, day.month, day.day, hour, minute, tzinfo=zone).astimezone(
            ZoneInfo("UTC")).isoformat(timespec="milliseconds")

    def ics_bytes(*events):
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Daymark//Phase2 UI QA//EN"]
        for ev in events:
            lines.extend(ev)
        lines.append("END:VCALENDAR")
        return ("\r\n".join(lines) + "\r\n").encode("utf-8")

    def ics_event(uid, title, start_prop, end_prop, notes, course=""):
        return [
            "BEGIN:VEVENT",
            f"UID:{uid}",
            f"SUMMARY:{title}",
            f"DTSTART{start_prop}",
            f"DTEND{end_prop}",
            f"DESCRIPTION:{notes}",
            *(["CATEGORIES:" + course] if course else []),
            "END:VEVENT",
        ]

    # Fixture records spanning 3 full weeks (d0 -> d21), with overlapping timed events (a & b) and date-only event (c).
    def make_fixture(which):
        notes_b = "Original B notes" if which == "A" else "Updated B notes"
        if fmt == "csv":
            header = "kind,title,course,start,end,notes\n"
            rows = {
                "a": f"event,Week 1 Architecture Lecture,CSE301,{d0.isoformat()}T09:00,{d0.isoformat()}T10:30,Initial A\n",
                "b": f"event,Week 1 Overlap Lab,CSE301,{d0.isoformat()}T10:00,{d0.isoformat()}T11:30,{notes_b}\n",
                "c": f"event,Week 2 Study Holiday,GEN101,{d7.isoformat()},{(d7 + timedelta(days=1)).isoformat()},Unchanged C\n",
                "d": f"event,Week 3 Review Session,CSE301,{d14.isoformat()}T14:00,{d14.isoformat()}T15:00,Only in A\n",
                "e": f"event,Week 4 Capstone Demo,CSE301,{d21.isoformat()}T15:00,{d21.isoformat()}T16:30,Added in B\n",
            }
            keys = ("a", "b", "c", "d") if which == "A" else ("b", "c", "e")
            return (header + "".join(rows[k] for k in keys)).encode("utf-8")
        events = {
            "a": ics_event("uid-mw-a", "Week 1 Architecture Lecture",
                           f";TZID=Asia/Kolkata:{d0.strftime('%Y%m%d')}T090000",
                           f";TZID=Asia/Kolkata:{d0.strftime('%Y%m%d')}T103000", "Initial A", "CSE301"),
            "b": ics_event("uid-mw-b", "Week 1 Overlap Lab",
                           f";TZID=Asia/Kolkata:{d0.strftime('%Y%m%d')}T100000",
                           f";TZID=Asia/Kolkata:{d0.strftime('%Y%m%d')}T113000", notes_b, "CSE301"),
            "c": ics_event("uid-mw-c", "Week 2 Study Holiday",
                           f";VALUE=DATE:{d7.strftime('%Y%m%d')}",
                           f";VALUE=DATE:{(d7 + timedelta(days=1)).strftime('%Y%m%d')}", "Unchanged C", "GEN101"),
            "d": ics_event("uid-mw-d", "Week 3 Review Session",
                           f";TZID=Asia/Kolkata:{d14.strftime('%Y%m%d')}T140000",
                           f";TZID=Asia/Kolkata:{d14.strftime('%Y%m%d')}T150000", "Only in A", "CSE301"),
            "e": ics_event("uid-mw-e", "Week 4 Capstone Demo",
                           f";TZID=Asia/Kolkata:{d21.strftime('%Y%m%d')}T150000",
                           f";TZID=Asia/Kolkata:{d21.strftime('%Y%m%d')}T163000", "Added in B", "CSE301"),
        }
        keys = ("a", "b", "c", "d") if which == "A" else ("b", "c", "e")
        return ics_bytes(*(events[k] for k in keys))

    expected_meta = {
        "Week 1 Architecture Lecture": (utc_iso(d0, 9, 0), utc_iso(d0, 10, 30), "Initial A"),
        "Week 1 Overlap Lab": (utc_iso(d0, 10, 0), utc_iso(d0, 11, 30), None),
        "Week 2 Study Holiday": (d7.isoformat(), (d7 + timedelta(days=1)).isoformat(), "Unchanged C"),
        "Week 3 Review Session": (utc_iso(d14, 14, 0), utc_iso(d14, 15, 0), "Only in A"),
        "Week 4 Capstone Demo": (utc_iso(d21, 15, 0), utc_iso(d21, 16, 30), "Added in B"),
    }
    titles_a = {"Week 1 Architecture Lecture", "Week 1 Overlap Lab", "Week 2 Study Holiday", "Week 3 Review Session"}
    titles_merge = titles_a | {"Week 4 Capstone Demo"}
    titles_b = {"Week 1 Overlap Lab", "Week 2 Study Holiday", "Week 4 Capstone Demo"}

    def checked_by_title(rows, expected_titles):
        rows = list(rows)
        titles = [row["title"] for row in rows]
        assert len(rows) == len(expected_titles), f"{fmt}: count {len(rows)} != {len(expected_titles)}: {titles}"
        assert len(set(titles)) == len(titles), f"{fmt}: duplicate titles: {titles}"
        assert set(titles) == expected_titles, f"{fmt}: titles {set(titles)} != {expected_titles}"
        return {row["title"]: row for row in rows}

    def stable_state(url):
        ws = httpx.get(f"{url}/api/workspace", timeout=5, trust_env=False).json()
        return {key: ws[key] for key in ("records", "preferences", "dismissed", "revision", "connections", "can_restore")}

    def open_settings(page, url):
        page.goto(f"{url}/#settings")
        open_btn = page.get_by_role("button", name="Open calendar", exact=True)
        skip = page.get_by_role("button", name="Skip for now")
        nav_link = page.get_by_role("link", name="Settings", exact=True)
        expect(open_btn.or_(skip).or_(nav_link).first).to_be_visible()
        if open_btn.is_visible():
            open_btn.click()
            expect(skip.or_(nav_link).first).to_be_visible()
        if skip.is_visible():
            skip.click()
        nav_link.click()
        expect(page.get_by_role("heading", name="Settings", exact=True)).to_be_visible()

    def assert_preview_counts(page, count, new, updated, unchanged, removed):
        card = page.locator(".import-preview")
        expect(card).to_be_visible()
        expect(card.get_by_text(f"{count} records in the file.", exact=True)).to_be_visible()
        for dt, val in (("New", new), ("Updated", updated), ("Unchanged", unchanged), ("Removed", removed)):
            expect(card.locator(f"xpath=.//dt[text()='{dt}']/following-sibling::dd")).to_have_text(str(val))

    def upload_payload(name, data):
        mime = "text/csv" if fmt == "csv" else "text/calendar"
        return {"name": name, "mimeType": mime, "buffer": data}

    def verify_sentinels(state, manual_sentinel, other_sentinel, prefs, expected_target_count):
        assert state["preferences"] == prefs, f"{fmt}: preferences drifted"
        assert len(state["records"]) == expected_target_count + 2, f"{fmt}: unexpected stray records"
        manuals = [r for r in state["records"] if r["source"] == "manual"]
        others = [r for r in state["records"] if r["source"] == other_source]
        assert manuals == [manual_sentinel], f"{fmt}: manual sentinel mutated"
        assert others == [other_sentinel], f"{fmt}: second-source sentinel mutated"

    def verify_imported(state, expected_titles, b_notes):
        subset = [r for r in state["records"] if r["source"] == target_source]
        by_title = checked_by_title(subset, expected_titles)
        for title, rec in by_title.items():
            exp_start, exp_end, exp_notes = expected_meta[title]
            assert rec["start"] == exp_start, f"{fmt} {title}: start {rec['start']} != {exp_start}"
            assert rec["end"] == exp_end, f"{fmt} {title}: end {rec['end']} != {exp_end}"
            assert rec["notes"] == (b_notes if title == "Week 1 Overlap Lab" else exp_notes), f"{fmt} {title}: notes mismatch"
        return by_title

    fixture_a = make_fixture("A")
    fixture_b = make_fixture("B")
    malformed = (
        f"kind,title,start,end\nevent,Should Not Persist,{d0.isoformat()},{ (d0 + timedelta(days=1)).isoformat() }\n"
        f"event,Bad Row,2027-02-30,2027-02-31\n"
    ).encode("utf-8") if fmt == "csv" else ics_bytes(
        ics_event("uid-bad-ok", "Should Not Persist", f";VALUE=DATE:{d0.strftime('%Y%m%d')}",
                  f";VALUE=DATE:{(d0 + timedelta(days=1)).strftime('%Y%m%d')}", "valid first"),
        ["BEGIN:VEVENT", "UID:uid-bad-2", "SUMMARY:Bad Second", "DTSTART:notadate", "END:VEVENT"],
    )
    concurrent = (
        f"kind,title,course,start,end,notes,external_id\n"
        f"event,Concurrent Item,CSE301,{d7.isoformat()}T18:00,{d7.isoformat()}T19:00,Other tab,conc-1\n"
    ).encode("utf-8") if fmt == "csv" else ics_bytes(
        ics_event("uid-mw-concurrent", "Concurrent Item",
                  f";TZID=Asia/Kolkata:{d7.strftime('%Y%m%d')}T180000",
                  f";TZID=Asia/Kolkata:{d7.strftime('%Y%m%d')}T190000", "Other tab", "CSE301"),
    )

    with serve_restartable() as handle:
        url = handle.url
        headers = {"Origin": url}
        prefs = {"name": "UI Lifecycle QA", "timezone": "Asia/Kolkata", "buffer": 15, "day_start": 7, "day_end": 22}
        assert httpx.put(f"{url}/api/preferences", json=prefs, headers=headers, trust_env=False).status_code == 200
        manual_res = httpx.post(f"{url}/api/records", json={
            "kind": "task", "title": "Manual Sentinel Keep", "due": d0.isoformat(), "notes": "manual untouched",
        }, headers=headers, trust_env=False)
        assert manual_res.status_code == 201
        manual_sentinel = manual_res.json()

        other_body = (
            f"kind,title,due,external_id\ntask,Second Source Sentinel,{d0.isoformat()},sec-1\n".encode("utf-8")
            if other_source == "csv"
            else ics_bytes(ics_event("uid-sec-1", "Second Source Sentinel",
                                     f";VALUE=DATE:{d0.strftime('%Y%m%d')}",
                                     f";VALUE=DATE:{(d0 + timedelta(days=1)).strftime('%Y%m%d')}", "second source"))
        )
        other_fmt = "csv" if other_source == "csv" else "ics"
        assert httpx.post(f"{url}/api/import/{other_source}?format={other_fmt}&mode=merge",
                          content=other_body, headers=headers, trust_env=False).status_code == 200
        other_sentinel = next(r for r in stable_state(url)["records"] if r["source"] == other_source)

        context = browser.new_context(viewport={"width": 1366, "height": 900}, color_scheme="dark")
        page = context.new_page()
        page.set_default_timeout(9000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        try:
            open_settings(page, url)
            page.get_by_label("Import as").select_option(target_source)
            page.get_by_label("Import mode").select_option("merge")
            file_input = page.get_by_label("CSV or ICS file")
            review = page.get_by_role("button", name="Review import")
            confirm = page.get_by_role("button", name="Confirm import")

            # Step 1: Import A (preview leaves state unchanged, then confirm)
            before_a = stable_state(url)
            file_input.set_input_files(upload_payload(f"week-a.{fmt}", fixture_a))
            with page.expect_response(lambda r: f"/api/import/{target_source}" in r.url and "preview=true" in r.url) as ra:
                review.click()
            assert ra.value.status == 200
            assert_preview_counts(page, 4, 4, 0, 0, 0)
            assert stable_state(url) == before_a
            confirm.click()
            expect(page.get_by_text(f"Processed 4 records from week-a.{fmt}.")).to_be_visible()
            state_a = stable_state(url)
            verify_sentinels(state_a, manual_sentinel, other_sentinel, prefs, len(titles_a))
            recs_a = verify_imported(state_a, titles_a, "Original B notes")

            # Step 2: Merge B {b(updated), c(unchanged), e(new)} -> {a, b, c, d, e}
            file_input.set_input_files(upload_payload(f"week-b.{fmt}", fixture_b))
            review.click()
            assert_preview_counts(page, 3, 1, 1, 1, 0)
            assert stable_state(url) == state_a
            confirm.click()
            expect(page.get_by_text(f"Processed 3 records from week-b.{fmt}.")).to_be_visible()
            state_m = stable_state(url)
            verify_sentinels(state_m, manual_sentinel, other_sentinel, prefs, len(titles_merge))
            recs_m = verify_imported(state_m, titles_merge, "Updated B notes")
            for retained in ("Week 1 Architecture Lecture", "Week 1 Overlap Lab", "Week 2 Study Holiday", "Week 3 Review Session"):
                assert recs_m[retained]["id"] == recs_a[retained]["id"], f"{fmt}: ID changed for {retained}"

            # Step 3: Repeat B -> identical records, IDs, revision, and content
            file_input.set_input_files(upload_payload(f"week-b.{fmt}", fixture_b))
            review.click()
            assert_preview_counts(page, 3, 0, 0, 3, 0)
            confirm.click()
            expect(page.get_by_text(f"Processed 3 records from week-b.{fmt}.")).to_be_visible()
            state_r = stable_state(url)
            assert state_r == state_m, f"{fmt}: repeat import changed records, IDs, or revision"
            verify_sentinels(state_r, manual_sentinel, other_sentinel, prefs, len(titles_merge))

            # Step 4: Failure retention (valid first item + invalid later item -> HTTP 422, zero partial import)
            file_input.set_input_files(upload_payload(f"malformed.{fmt}", malformed))
            with page.expect_response(lambda r: f"/api/import/{target_source}" in r.url and "preview=true" in r.url) as rf:
                review.click()
            assert rf.value.status == 422
            expect(confirm).to_have_count(0)
            expected_err = "CSV row 3" if fmt == "csv" else "Check the file format and required fields."
            expect(page.get_by_role("status").filter(has_text=expected_err)).to_be_visible()
            assert stable_state(url) == state_r
            verify_sentinels(stable_state(url), manual_sentinel, other_sentinel, prefs, len(titles_merge))

            # Step 5: Stale-revision rejection during reviewed replace -> HTTP 409, re-review -> exact {b, c, e}
            page.get_by_label("Import mode").select_option("replace")
            file_input.set_input_files(upload_payload(f"week-b.{fmt}", fixture_b))
            review.click()
            assert_preview_counts(page, 3, 0, 0, 3, 2)
            expect(page.get_by_text("Confirming will remove 2 existing records from this source.")).to_be_visible()
            assert httpx.post(f"{url}/api/import/{target_source}?format={fmt}&mode=merge",
                              content=concurrent, headers=headers, trust_env=False).status_code == 200
            state_conc = stable_state(url)
            with page.expect_response(lambda r: f"/api/import/{target_source}" in r.url and "revision=" in r.url) as rc:
                confirm.click()
            assert rc.value.status == 409
            expect(page.get_by_text("The workspace changed. Review the file again before importing.")).to_be_visible()
            expect(confirm).to_have_count(0)
            assert stable_state(url) == state_conc

            # Re-review and confirm replacement removes a, d, and concurrent item, keeping b, c, e + sentinels
            review.click()
            assert_preview_counts(page, 3, 0, 0, 3, 3)
            expect(page.get_by_text("Confirming will remove 3 existing records from this source.")).to_be_visible()
            confirm.click()
            expect(page.get_by_text(f"Processed 3 records from week-b.{fmt}.")).to_be_visible()
            state_final = stable_state(url)
            verify_sentinels(state_final, manual_sentinel, other_sentinel, prefs, len(titles_b))
            recs_final = verify_imported(state_final, titles_b, "Updated B notes")
            for kept in titles_b:
                assert recs_final[kept]["id"] == recs_m[kept]["id"], f"{fmt}: replace changed ID for {kept}"
            assert not errors, errors
        finally:
            context.close()

        # Step 6: True server-restart persistence verified via fresh browser context against restarted backend
        url2 = handle.restart()
        assert url2 != url
        after_restart = stable_state(url2)
        assert after_restart == state_final, f"{fmt}: workspace changed across backend restart"
        verify_sentinels(after_restart, manual_sentinel, other_sentinel, prefs, len(titles_b))
        verify_imported(after_restart, titles_b, "Updated B notes")

        fresh = browser.new_context(viewport={"width": 1366, "height": 900}, color_scheme="dark")
        page2 = fresh.new_page()
        page2.set_default_timeout(9000)
        errors2 = []
        page2.on("pageerror", lambda err: errors2.append(str(err)))
        try:
            open_settings(page2, url2)
            expect(page2.get_by_label("Display name")).to_have_value("UI Lifecycle QA")
            page2.get_by_role("link", name="Calendar", exact=True).click()
            page2.get_by_role("button", name="day", exact=True).click()
            # Step to exact d7 heading (no overshoot) and verify all-day date-only event c in .timeline-all-day
            expected_heading = page2.evaluate(
                """day => new Intl.DateTimeFormat('en-GB', {
                    timeZone: 'UTC', weekday: 'long', month: 'long', day: 'numeric', year: 'numeric'
                }).format(new Date(day + 'T12:00:00Z'))""",
                d7.isoformat(),
            )
            heading = page2.locator(".calendar-navigation h2")
            for _ in range(40):
                if heading.inner_text().strip() == expected_heading:
                    break
                page2.get_by_role("button", name="Next period").click()
            expect(heading).to_have_text(expected_heading)
            expect(page2.locator(".timeline-all-day").get_by_role(
                "button", name="Week 2 Study Holiday", exact=True)).to_be_visible()

            # Verify updated timed event b (with updated notes), new event e, and removed items a, d, concurrent in Search
            search_dialog = page2.locator("dialog")
            page2.get_by_role("button", name="Search anything").click()
            page2.get_by_placeholder("Search events, tasks, and subjects").fill("Week 1 Overlap Lab")
            expect(search_dialog.get_by_role("button", name="Week 1 Overlap Lab")).to_be_visible()
            search_dialog.get_by_role("button", name="Week 1 Overlap Lab").click()
            details_dialog = page2.get_by_role("dialog", name="Event details")
            expect(details_dialog.get_by_text("Updated B notes", exact=True)).to_be_visible()
            page2.keyboard.press("Escape")
            expect(details_dialog).to_have_count(0)

            page2.get_by_role("button", name="Search anything").click()
            page2.get_by_placeholder("Search events, tasks, and subjects").fill("Week 4 Capstone Demo")
            expect(search_dialog.get_by_role("button", name="Week 4 Capstone Demo")).to_be_visible()
            search_dialog.get_by_role("button", name="Close dialog").click()
            expect(search_dialog).to_have_count(0)

            for removed_title in ("Week 1 Architecture Lecture", "Week 3 Review Session", "Concurrent Item"):
                page2.get_by_role("button", name="Search anything").click()
                page2.get_by_placeholder("Search events, tasks, and subjects").fill(removed_title)
                expect(search_dialog.get_by_text("No results", exact=True)).to_be_visible()
                expect(search_dialog.get_by_role("button", name=removed_title)).to_have_count(0)
                search_dialog.get_by_role("button", name="Close dialog").click()
                expect(search_dialog).to_have_count(0)
            assert not errors2, errors2
        finally:
            fresh.close()


def sync_diagnostics_ui(browser, url):
    """#25: verify rendered Settings badges, messages, and non-success styling for syncOutcome()."""
    context = browser.new_context(viewport={"width": 1366, "height": 900})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    responses = [
        {"sync_state": "running"},
        {"sync_state": "idle"},
        {"sync_state": "error", "error_kind": "desktop_unavailable", "error": "Daymark could not connect to Classic Outlook."},
        {"sync_state": "success"},
    ]
    step = {"i": 0}

    def workspace(route):
        route.fulfill(json={
            "records": [],
            "preferences": {"name": "Student", "timezone": "Asia/Kolkata", "day_start": 8, "day_end": 21, "buffer": 10},
            "dismissed": [],
            "revision": "0" * 64,
            "protected": False,
            "can_restore": False,
            "outlook_mail": False,
            "connections": {
                "google": {
                    "available": True, "configured": True, "connected": True,
                    "synced": "2027-01-01T10:00:00+00:00", "state": "ready",
                    "sync_state": "error", "error_kind": "desktop_unavailable",
                    "error": "Daymark could not connect to Classic Outlook.",
                    "totals": {"event": 1, "task": 0}, "counts": {},
                },
                "microsoft": {
                    "available": True, "configured": True, "connected": True,
                    "synced": "2027-01-01T10:00:00+00:00", "state": "failed",
                    "sync_state": "error", "error_kind": "future_unknown_kind",
                    "error": "Temporary issue.",
                    "totals": {"event": 0, "task": 0}, "counts": {},
                },
                "bennett": {
                    "available": True, "configured": True, "connected": True, "browser": False,
                    "synced": "2027-01-01T10:00:00+00:00", "state": "failed",
                    "sync_state": "error", "error_kind": "rate_limit",
                    "error": "Provider rate limit reached. Your previous data is still available. Try again shortly.",
                    "totals": {"event": 1, "task": 0}, "counts": {},
                },
                "camu": {"available": False, "configured": False, "connected": False, "sync_state": "idle"},
            },
        })

    def sync(route):
        body = responses[step["i"]]
        step["i"] += 1
        route.fulfill(json=body)

    page.route("**/api/workspace", workspace)
    page.route("**/api/connections/google/sync", sync)
    try:
        page.goto(f"{url}#settings")
        open_btn = page.get_by_role("button", name="Open calendar")
        settings_link = page.get_by_role("link", name="Settings", exact=True)
        open_btn.or_(settings_link).first.wait_for()
        if open_btn.is_visible():
            open_btn.click()
        settings_link.click()
        expect(page.get_by_text("Unavailable here", exact=True)).to_be_visible()
        expect(page.get_by_text("Sync error", exact=True)).to_be_visible()
        expect(page.get_by_text("Rate limited", exact=True)).to_be_visible()
        expect(page.get_by_text("Provider rate limit reached. Your previous data is still available. Try again shortly.", exact=True)).to_be_visible()
        expect(page.get_by_text("Sign-in issue", exact=False)).to_have_count(0)

        sync_btn = page.get_by_role("button", name="Sync now — Google Calendar and Tasks")

        # 1. running -> neutral muted styling, never "up to date" or .status-text
        sync_btn.click()
        msg_running = page.get_by_text("Google Calendar and Tasks refresh is still running.", exact=True)
        expect(msg_running).to_be_visible()
        assert "status-text" not in (msg_running.get_attribute("class") or "")
        assert "muted" in (msg_running.get_attribute("class") or "")
        expect(page.get_by_text("up to date", exact=False)).to_have_count(0)

        # 2. incomplete (idle) -> warning-panel styling, never "up to date" or .status-text
        sync_btn.click()
        msg_inc = page.get_by_text("Google Calendar and Tasks refresh did not complete. Showing your last saved schedule.", exact=True)
        expect(msg_inc).to_be_visible()
        assert "warning-panel" in (msg_inc.get_attribute("class") or "")
        assert "status-text" not in (msg_inc.get_attribute("class") or "")
        expect(page.get_by_text("up to date", exact=False)).to_have_count(0)

        # 3. error -> error-msg styling, never "up to date"
        sync_btn.click()
        err_msg = page.locator('div.space-top[role="status"] .error-msg')
        expect(err_msg).to_be_visible()
        expect(err_msg).to_contain_text("Daymark could not connect to Classic Outlook.")
        expect(page.get_by_text("up to date", exact=False)).to_have_count(0)

        # 4. success -> .status-text styling and "up to date"
        sync_btn.click()
        msg_ok = page.get_by_text("Google Calendar and Tasks is up to date.", exact=True)
        expect(msg_ok).to_be_visible()
        assert "status-text" in (msg_ok.get_attribute("class") or "")
        assert not errors, errors
    finally:
        context.close()


def main():
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Build the frontend before running the browser smoke test.")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("DAYMARK_CHROMIUM"),
                                             args=["--no-sandbox"])
        try:
            school_windows(browser)
            midnight_rollover_smoke(browser)
            with serve() as url:
                restore_contract(browser, url)
                a11y_dialogs(browser, url)
                a11y_responsive_settings(browser, url)
                exercise(browser, url)
                mobile(browser, url)
            multi_week_import_lifecycle(browser, "csv")
            multi_week_import_lifecycle(browser, "ics")
            with serve() as url:
                onboarding(browser, url)
            with serve() as url:
                school_outlook_timetable(browser, url)
            with serve() as url:
                classic_outlook(browser, url)
            with serve() as url:
                sync_diagnostics_ui(browser, url)
            password = secrets.token_urlsafe(24)
            with serve(password) as url:
                for width, height in [(1366, 900), (820, 1180), (390, 844)]:
                    protected_login(browser, url, password, width, height)
                protected_revocation(browser, url, password)
        finally:
            browser.close()
    print("Chromium desktop, tablet, mobile, onboarding, login and offline workflows passed.")


if __name__ == "__main__":
    main()
