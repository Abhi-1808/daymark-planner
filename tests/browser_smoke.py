"""Exercise the built Daymark app in Chromium with an isolated workspace."""

import os
import secrets
import socket
import subprocess
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]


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
    page.get_by_role("button", name="Import file").click()
    expect(page.get_by_text("Processed 1 records from timetable.csv.")).to_be_visible()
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
    if page.get_by_role("button", name="Load sample data").count():
        page.get_by_role("button", name="Load sample data").click()
    expect(page.locator(".timed-item").filter(has_text="Database Systems Lab")).to_be_visible()
    page.get_by_role("button", name="month", exact=True).click()
    expect(page).to_have_url(url + "/#calendar")
    page.reload()
    expect(calendar).to_be_visible()
    for section in ["Today", "Tasks", "Study", "Settings"]:
        page.get_by_role("link", name=section, exact=True).click()
        expect(page.get_by_role("heading", name=section, exact=True)).to_be_visible()
    page.get_by_role("button", name="Sign out").click()
    expect(cover).to_be_visible()
    page.goto(url + "/#calendar")
    expect(login).to_be_enabled()
    expect(calendar).to_have_count(0)
    assert not page_errors, page_errors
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
    page.get_by_role("button", name="Import file").click()
    expect(page.get_by_text("1 task imported.", exact=True)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth") == 360
    page.get_by_role("button", name="View calendar").click()
    expect(page.get_by_role("heading", name="Calendar", exact=True)).to_be_visible()
    context.close()


@contextmanager
def serve(password=""):
    port = free_port()
    url = f"http://localhost:{port}"
    with tempfile.TemporaryDirectory() as temp:
        env = {**os.environ, "DAYMARK_ORIGIN": url, "DAYMARK_DB": str(Path(temp) / "smoke.sqlite3"),
               "DISPLAY": os.getenv("DISPLAY") or ":99",
               "DAYMARK_PASSWORD": password, "DAYMARK_SYNC_SECONDS": "0", "DAYMARK_CAMU_FILE": "", "DAYMARK_BENNETT_ICS": "",
               "DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE": "", "DAYMARK_GOOGLE_CLIENT_ID": "", "DAYMARK_GOOGLE_CLIENT_SECRET": "",
               "DAYMARK_MICROSOFT_CLIENT_ID": "", "DAYMARK_MICROSOFT_CLIENT_SECRET": ""}
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1",
                                   "--port", str(port), "--no-access-log"], cwd=ROOT, env=env)
        try:
            wait_for_server(url, server)
            yield url
        finally:
            server.terminate()
            server.wait(timeout=8)


def main():
    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        raise SystemExit("Build the frontend before running the browser smoke test.")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=os.getenv("DAYMARK_CHROMIUM"),
                                             args=["--no-sandbox"])
        try:
            school_windows(browser)
            with serve() as url:
                exercise(browser, url)
                mobile(browser, url)
            with serve() as url:
                onboarding(browser, url)
            password = secrets.token_urlsafe(24)
            with serve(password) as url:
                for width, height in [(1366, 900), (820, 1180), (390, 844)]:
                    protected_login(browser, url, password, width, height)
        finally:
            browser.close()
    print("Chromium desktop, tablet, mobile, onboarding, login and offline workflows passed.")


if __name__ == "__main__":
    main()
