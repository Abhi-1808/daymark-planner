"""Capture documentation media from the built app with a disposable sample workspace.

Run from the repository root after the frontend build and Chromium install.
Install Pillow in a separate documentation environment if needed.
"""
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

from PIL import Image
from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from browser_smoke import serve  # noqa: E402

MEDIA = Path(__file__).resolve().parent
ZONE = ZoneInfo("Asia/Kolkata")
TODAY = datetime.now(ZONE).date()


def screenshot(page):
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(250)
    return Image.open(BytesIO(page.screenshot(animations="disabled"))).convert("RGB")


def still(page, name, height=None):
    frame = screenshot(page)
    if height:
        frame = frame.crop((0, 0, frame.width, height))
    frame.save(MEDIA / f"{name}.webp", quality=90, method=6)


def animation(name, frames):
    images = []
    for frame in frames:
        frame.thumbnail((1000, 660), Image.Resampling.LANCZOS)
        images.append(frame.quantize(colors=192, method=Image.Quantize.MEDIANCUT))
    images[0].save(MEDIA / f"{name}.gif", save_all=True,
                   append_images=images[1:], duration=[1800] * (len(images) - 1) + [2400],
                   optimize=True)


def nav(page, name):
    page.get_by_role("link", name=name, exact=True).click()
    expect(page.get_by_role("heading", name=name, exact=True)).to_be_visible()


def seed(page):
    page.get_by_role("button", name="Open calendar", exact=True).click()
    page.get_by_role("button", name="Skip for now").click()
    sample = page.get_by_role("button", name="Load sample data")
    sample.click()
    expect(sample).to_have_count(0)
    records = [
        (-2, 10, "Data Structures", "CSE201", "teal"),
        (-2, 14, "Design Studio", "CSE299", "amber"),
        (-1, 9, "Probability workshop", "MAT210", "blue"),
        (-1, 13, "Database Systems", "CSE245", "violet"),
        (1, 14, "Data Structures Lab", "CSE201", "teal"),
        (2, 10, "Probability & Statistics", "MAT210", "blue"),
        (2, 13, "Studio critique", "CSE299", "amber"),
    ]
    for offset, hour, title, subject, color in records:
        start = datetime.combine(TODAY + timedelta(days=offset),
                                 datetime.min.time(), ZONE) + timedelta(hours=hour)
        response = page.request.post("/api/records", data={
            "kind": "event", "title": title, "course": subject, "color": color,
            "category": "class", "location": "Example classroom",
            "start": start.isoformat(), "end": (start + timedelta(hours=1)).isoformat(),
        })
        assert response.ok, response.status
    page.reload()
    expect(page.get_by_role("heading", name="Calendar", exact=True)).to_be_visible()
    workspace = page.request.get("/api/workspace").json()
    assert workspace["preferences"]["name"] == "Student"
    assert all(record["source"] in {"demo", "manual"} for record in workspace["records"])
    assert not any(connection.get("connected") for connection in workspace["connections"].values())
    print(f"Synthetic workspace: {len(workspace['records'])} records, no connected accounts.")


def capture(browser, url):
    context = browser.new_context(base_url=url, extra_http_headers={"Origin": url}, viewport={"width": 1440, "height": 900},
                                  color_scheme="light", device_scale_factor=1)
    page = context.new_page()
    page.goto(url)
    seed(page)
    nav(page, "Today")
    still(page, "today-light")
    page.get_by_role("button", name="Toggle dark mode").click()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    still(page, "today-dark")
    nav(page, "Calendar")
    page.get_by_role("button", name="week", exact=True).click()
    expect(page.locator(".time-grid.week")).to_be_visible()
    still(page, "calendar-dark")
    page.get_by_role("button", name="Toggle dark mode").click()
    still(page, "calendar-light")
    nav(page, "Tasks")
    still(page, "assignments-light", height=600)
    nav(page, "Study")
    page.get_by_label("Planning date").fill((TODAY + timedelta(days=1)).isoformat())
    page.get_by_label("Practice graph problems").check()
    still(page, "study-light")
    frames = [screenshot(page)]
    page.get_by_role("button", name="Preview study plan").click()
    expect(page.get_by_role("heading", name="Review your study plan")).to_be_visible()
    frames.append(screenshot(page))
    page.get_by_role("button", name="Confirm and add").click()
    expect(page.get_by_text("2 study blocks added.")).to_be_visible()
    frames.append(screenshot(page))
    nav(page, "Calendar")
    frames.append(screenshot(page))
    animation("study-workflow", frames)
    page.get_by_text("2 study blocks added.").wait_for(state="hidden")
    nav(page, "Study")
    page.get_by_role("button", name="Exam prep", exact=True).click()
    page.get_by_label("Calendar exam").select_option(index=1)
    page.get_by_label("Topic 1", exact=True).fill("Indexing and joins")
    page.get_by_role("button", name="Add topic").click()
    page.get_by_label("Topic 2", exact=True).fill("Query optimisation")
    still(page, "exam-light", height=600)
    frames = [screenshot(page)]
    page.get_by_role("button", name="Preview revision plan").click()
    expect(page.get_by_role("heading", name="Review your study plan")).to_be_visible()
    frames.append(screenshot(page))
    page.get_by_role("button", name="Confirm and add").click()
    expect(page.get_by_text("4 study blocks added.")).to_be_visible()
    frames.append(screenshot(page))
    animation("exam-workflow", frames)
    page.get_by_text("4 study blocks added.").wait_for(state="hidden")
    page.get_by_role("button", name="Attendance", exact=True).click()
    page.get_by_label("Subject", exact=True).select_option("CSE201")
    expect(page.get_by_text("87.5%", exact=True)).to_be_visible()
    page.get_by_role("button", name="Toggle dark mode").click()
    still(page, "attendance-dark", height=730)
    context.close()

    for theme in ("light", "dark"):
        phone = browser.new_context(viewport={"width": 390, "height": 844},
                                    is_mobile=True, has_touch=True,
                                    color_scheme=theme, device_scale_factor=1)
        mobile = phone.new_page()
        mobile.goto(url)
        mobile.get_by_role("button", name="Open calendar", exact=True).click()
        # The workspace already contains the sample data.
        expect(mobile.get_by_role("heading", name="Calendar", exact=True)).to_be_visible()
        nav(mobile, "Today")
        still(mobile, f"mobile-{theme}")
        phone.close()


if __name__ == "__main__":
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            with serve() as url:
                capture(browser, url)
        finally:
            browser.close()
