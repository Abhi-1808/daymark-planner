"""Synthetic fixtures for Bennett's supported Moodle calendar subscription."""

import os
import threading
import time
import unittest
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from backend.campus import BENNETT, moodle_export, read_moodle_export, wait_for_export
from backend.config import Settings
from backend.main import create_app
from backend.providers import ProviderError
from backend.store import Store

ORIGIN = "http://localhost:8000"
FEED = "https://lms.bennett.edu.in/calendar/export_execute.php?userid=fixture&authtoken=synthetic"
INVALID_FEED = FEED.replace("synthetic", "invalid")


class BennettBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from playwright.sync_api import sync_playwright
        except ImportError:
            raise unittest.SkipTest("Playwright is not installed")
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        executable = os.getenv("DAYMARK_CHROMIUM") or cls.playwright.chromium.executable_path
        if not Path(executable).is_file():
            raise unittest.SkipTest("Chromium is not installed; set DAYMARK_CHROMIUM")
        cls.browser = cls.playwright.chromium.launch(executable_path=executable)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.context = self.browser.new_context()
        self.addCleanup(self.context.close)
        self.context.route("**/*", lambda route: route.abort())
        self.page = self.context.new_page()
        self.cancelled = threading.Event()

    def page_html(self, html, url=BENNETT):
        self.context.route(url, lambda route: route.fulfill(content_type="text/html", body=html))
        self.page.goto(url)

    def test_modern_select_form_generates_a_complete_feed(self):
        self.page_html(f"""
            <select name="events[exportevents]"><option value="selected">Selected</option>
            <option value="all">All</option></select>
            <select name="period[timeperiod]"><option value="recent">Recent</option>
            <option value="recentupcoming">Recent and upcoming</option></select>
            <input readonly id="calendarexporturl">
            <button name="generateurl">Generate</button>
            <script>
              document.querySelector('button').onclick = () => {{
                if (document.querySelectorAll('select')[0].value === 'all' &&
                    document.querySelectorAll('select')[1].value === 'recentupcoming') {{
                  document.querySelector('input').value = '{FEED}';
                }}
              }};
            </script>
        """)
        self.assertEqual(wait_for_export(self.page, "bennett", self.cancelled), FEED)

    def test_legacy_radio_form_generates_a_text_calendar(self):
        self.page_html(f"""
            <input type="radio" name="events[exportevents]" value="selected" checked>
            <input type="radio" name="events[exportevents]" value="all">
            <input type="radio" name="period[timeperiod]" value="recent" checked>
            <input type="radio" name="period[timeperiod]" value="recentupcoming">
            <div class="calendarurl"></div>
            <button name="generateurl">Generate</button>
            <script>
              document.querySelector('button').onclick = () => {{
                if (document.querySelector('input[value=all]').checked &&
                    document.querySelector('input[value=recentupcoming]').checked) {{
                  document.querySelector('.calendarurl').textContent = '{FEED}';
                }}
              }};
            </script>
        """)
        self.assertEqual(wait_for_export(self.page, "bennett", self.cancelled), FEED)

    def test_existing_result_is_accepted_without_generate_button(self):
        self.page_html(f'<a id="exporturl" href="{FEED}">Subscription link</a>')
        self.assertEqual(wait_for_export(self.page, "bennett", self.cancelled), FEED)

    def test_export_submission_can_replace_the_document(self):
        form = """
            <form method="post">
              <select name="events[exportevents]"><option value="all">All</option></select>
              <select name="period[timeperiod]"><option value="recentupcoming">Recent and upcoming</option></select>
              <button name="generateurl" value="yes">Generate</button>
            </form>
        """
        submitted = []

        def export(route):
            if route.request.method == "POST":
                submitted.append(route.request.post_data)
                route.fulfill(content_type="text/html", body=f'<input readonly id="calendarexporturl" value="{FEED}">')
            else:
                route.fulfill(content_type="text/html", body=form)

        self.context.route(BENNETT, export)
        self.page.goto(BENNETT)
        self.assertEqual(wait_for_export(self.page, "bennett", self.cancelled), FEED)
        self.assertEqual(len(submitted), 1)

    def test_unrelated_page_is_not_inspected(self):
        self.page_html(f'<input id="calendarexporturl" value="{FEED}">', "https://example.test/")
        self.assertIsNone(read_moodle_export(self.page))

    def test_foreign_result_link_is_rejected_even_with_embedded_bennett_url(self):
        self.page_html(f'<input id="calendarexporturl" value="https://example.test/?redirect={FEED}">')
        self.assertIsNone(read_moodle_export(self.page))

    def test_missing_complete_export_option_does_not_submit(self):
        self.page_html("""
            <select name="events[exportevents]"><option value="selected">Selected</option></select>
            <select name="period[timeperiod]"><option value="recentupcoming">Recent and upcoming</option></select>
            <button name="generateurl" onclick="window.submitted = true">Generate</button>
        """)
        with self.assertRaisesRegex(ProviderError, "options could not be found"):
            moodle_export(self.page, self.cancelled)
        self.assertFalse(self.page.evaluate("Boolean(window.submitted)"))

    def test_cancelled_generation_does_not_return_new_feed(self):
        self.page_html(f"""
            <select name="events[exportevents]"><option value="all">All</option></select>
            <select name="period[timeperiod]"><option value="recentupcoming">Recent and upcoming</option></select>
            <input readonly id="calendarexporturl">
            <button name="generateurl">Generate</button>
            <script>
              document.querySelector('button').onclick = () => {{
                console.log('fixture-cancel');
                document.querySelector('input').value = '{FEED}';
              }};
            </script>
        """)
        self.page.on("console", lambda message: self.cancelled.set() if message.text == "fixture-cancel" else None)
        with self.assertRaisesRegex(ProviderError, "canceled"):
            wait_for_export(self.page, "bennett", self.cancelled)


class BennettRefreshTests(unittest.TestCase):
    def test_saved_feed_refreshes_after_restart_and_retains_data_on_failure(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {
            "DAYMARK_ORIGIN": ORIGIN, "DAYMARK_DB": str(Path(directory) / "daymark.sqlite3"),
            "DAYMARK_SYNC_SECONDS": "0", "DAYMARK_PASSWORD": "", "DAYMARK_TOKEN_KEY": "",
            "DAYMARK_BENNETT_ICS": "", "DAYMARK_CAMU_FILE": "",
            "DAYMARK_GOOGLE_CLIENT_ID": "", "DAYMARK_GOOGLE_CLIENT_SECRET": "",
            "DAYMARK_GOOGLE_DESKTOP_CLIENT_FILE": "",
                "DAYMARK_MICROSOFT_CLIENT_ID": "", "DAYMARK_MICROSOFT_CLIENT_SECRET": "",
                "DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE": "",
            "DAYMARK_MICROSOFT_DESKTOP_CLIENT_FILE": "",
        }):
            config = Settings()

            def calendar(summary, cancelled=False):
                start = (date.today() + timedelta(days=1)).strftime("%Y%m%d")
                status = "STATUS:CANCELLED\r\n" if cancelled else ""
                return ("BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\nUID:keep\r\n"
                        f"DTSTART;VALUE=DATE:{start}\r\nSUMMARY:{summary}\r\nEND:VEVENT\r\n"
                        f"BEGIN:VEVENT\r\nUID:removed\r\nDTSTART;VALUE=DATE:{start}\r\n"
                        f"SUMMARY:Cancelled lesson\r\n{status}END:VEVENT\r\nEND:VCALENDAR\r\n")

            phase = {"mode": "initial"}
            requests = []

            def respond(request):
                requests.append(str(request.url))
                if str(request.url) == INVALID_FEED:
                    return httpx.Response(302, headers={"Location": "https://example.test/"})
                self.assertEqual(str(request.url), FEED)
                if phase["mode"] == "error":
                    return httpx.Response(403)
                if phase["mode"] == "changed":
                    return httpx.Response(200, text=calendar("Updated", cancelled=True))
                return httpx.Response(200, text=calendar("Initial"))

            transport = httpx.MockTransport(respond)
            with patch("backend.campus.browser_available", return_value=True), \
                    patch("backend.campus.school_import", return_value=FEED) as school, \
                    TestClient(create_app(config, transport), base_url=ORIGIN,
                               headers={"Origin": ORIGIN}, client=("127.0.0.1", 1234)) as client:
                result = client.post("/api/connections/bennett/browser")
                self.assertEqual(result.status_code, 200)
                self.assertEqual(school.call_count, 1)
                before = client.get("/api/workspace").json()
                self.assertEqual({r["title"] for r in before["records"]}, {"Initial", "Cancelled lesson"})
                encrypted = Store(config.db).connection("bennett")["token"]
                self.assertNotIn("synthetic", encrypted)
                initial_id = next(row["id"] for row in before["records"] if row["title"] == "Initial")
                failed_replacement = client.post("/api/connections/bennett/start",
                                                 json={"subscription_url": INVALID_FEED})
                self.assertEqual(failed_replacement.status_code, 422)
                self.assertEqual(Store(config.db).connection("bennett")["token"], encrypted)
                self.assertEqual(client.get("/api/workspace").json()["records"], before["records"])

            # Start a new app instance to exercise the real periodic scheduler
            # and its persisted encrypted subscription. No connection or refresh
            # action is called by the user.
            config.sync_seconds = 0.05
            phase["mode"] = "changed"

            def wait_for(client, predicate):
                deadline = time.monotonic() + 5
                while time.monotonic() < deadline:
                    result = client.get("/api/workspace").json()
                    if predicate(result):
                        return result
                    time.sleep(0.05)
                self.fail("Scheduled refresh did not finish")

            with patch("backend.campus.school_import", side_effect=AssertionError("unexpected sign-in")) as login, \
                    TestClient(create_app(config, transport), base_url=ORIGIN, headers={"Origin": ORIGIN}) as client:
                after = wait_for(client, lambda data: [r["title"] for r in data["records"]] == ["Updated"])
                self.assertEqual(after["records"][0]["id"], initial_id)
                phase["mode"] = "error"
                failed = wait_for(client, lambda data: data["connections"]["bennett"]["sync_state"] == "needs_sign_in")
                self.assertEqual(failed["records"], after["records"])
                self.assertGreaterEqual(len(requests), 4)
                paused_count = len(requests)
                time.sleep(0.2)
                self.assertEqual(len(requests), paused_count)
                login.assert_not_called()


if __name__ == "__main__":
    unittest.main()
