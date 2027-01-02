"""Isolated read-only COM worker for an already-running Classic Outlook profile.

Inputs/outputs are JSON over pipes. No message bodies, attachments, passwords,
Send/Save/SendAndReceive calls or security-setting changes are used.
"""

from datetime import datetime, timedelta, timezone
import json
import re
import sys

MAX_EVENTS = 5000
MAX_MESSAGES = 25
MAX_TASKS = 5000
DELIVERY_TIME = "http://schemas.microsoft.com/mapi/proptag/0x0E060040"


class DesktopUnavailable(RuntimeError):
    def __init__(self, message, error_kind="invalid_response"):
        super().__init__(message)
        self.error_kind = error_kind


MK_E_UNAVAILABLE = -2147221021  # 0x800401E3: COM object not running / registered in ROT


def bennett_address(value):
    value = str(value or "").strip().lower()
    return value if re.fullmatch(r"[^\s@]+@(?:[a-z0-9-]+\.)*bennett\.edu\.in", value) else ""


def utc_value(value):
    # Outlook's UTC properties carry UTC wall-clock values. A COM DATE has no
    # timezone; ignore any timezone wrapper attached by the Python COM library.
    if not isinstance(value, datetime) or not 1900 <= value.year <= 9998:
        raise DesktopUnavailable("Outlook returned an invalid timestamp; the previous snapshot was kept.")
    return value.replace(tzinfo=timezone.utc)


def select_account(session, requested=""):
    requested = bennett_address(requested) if requested else ""
    matches = []
    for account in session.Accounts:
        address = bennett_address(account.SmtpAddress)
        if address and (not requested or address == requested):
            matches.append((address, account))
    if len(matches) == 0:
        raise DesktopUnavailable(
            "No matching Bennett account was found in Classic Outlook. Open Classic Outlook with your Bennett account and try again.",
            error_kind="desktop_unavailable",
        )
    if len(matches) > 1:
        raise DesktopUnavailable(
            "Multiple Bennett accounts are open in Classic Outlook. Enter the exact Bennett email address in Daymark.",
            error_kind="desktop_unavailable",
        )
    return matches[0]


def collect_calendar(folder, start, end, format_date):
    # Native Windows date formatting matches Outlook's regional date parser.
    # Pad the Jet filter for differing display zones; final inclusion is UTC.
    low = (start - timedelta(days=2)).astimezone().replace(tzinfo=None)
    high = (end + timedelta(days=2)).astimezone().replace(tzinfo=None)
    items = folder.Items
    items.Sort("[Start]")
    items.IncludeRecurrences = True
    bounded = items.Restrict(f"[Start] < '{format_date(high)}' AND [End] > '{format_date(low)}'")
    rows, visited = [], 0
    item = bounded.GetFirst()
    while item is not None:
        visited += 1
        if visited > MAX_EVENTS:
            raise DesktopUnavailable("Classic Outlook calendar exceeded the read limit; existing records were kept.")
        if item.Class == 26:
            begins, finishes = utc_value(item.StartUTC), utc_value(item.EndUTC)
            if finishes < begins:
                raise DesktopUnavailable("Outlook returned a reversed appointment time.")
            if begins < end and (finishes > start or finishes == begins and begins >= start):
                entry_id = str(item.EntryID)
                if not entry_id:
                    raise DesktopUnavailable("Classic Outlook returned an appointment without an identifier.")
                # Recurrence instances can share an EntryID. Include their UTC
                # start in the identity.
                identifier = entry_id + ":" + begins.isoformat() if item.IsRecurring else entry_id
                rows.append({"id": identifier,
                             "subject": str(item.Subject or "Outlook meeting")[:300],
                             "start": {"dateTime": begins.isoformat()}, "end": {"dateTime": finishes.isoformat()},
                             "isAllDay": bool(item.AllDayEvent), "localStart": item.Start.date().isoformat(),
                             "localEnd": item.End.date().isoformat(), "showAs": "free" if item.BusyStatus == 0 else "busy",
                             "location": {"displayName": str(item.Location or "")[:300]},
                             "isCancelled": int(item.MeetingStatus) in (5, 7)})
        item = bounded.GetNext()
    return rows


def collect_messages(folder, cutoff):
    # Sorting plus a UTC cutoff avoids locale-dependent inbox date filters and
    # reads only the recent bounded prefix of the collection.
    items = folder.Items
    items.Sort("[ReceivedTime]", True)
    rows, visited = [], 0
    item = items.GetFirst()
    while item is not None and len(rows) < MAX_MESSAGES:
        visited += 1
        if visited > 1000:
            raise DesktopUnavailable("The Outlook inbox exceeded the safe read limit.")
        kind = int(item.Class)
        if kind in (43, 53, 54, 55, 56, 57):
            received = utc_value(item.PropertyAccessor.GetProperty(DELIVERY_TIME))
            if received < cutoff:
                break
            if received >= cutoff:
                entry_id = str(item.EntryID or "")
                if not entry_id:
                    raise DesktopUnavailable("Classic Outlook returned a message without an identifier.")
                rows.append({"id": entry_id, "subject": str(item.Subject or "Untitled email")[:300],
                             "from": {"emailAddress": {"name": str(item.SenderName or "Unknown sender")[:320]}},
                             "receivedDateTime": received.isoformat(), "isRead": not bool(item.UnRead),
                             "@odata.type": "#microsoft.graph.eventMessageRequest" if kind == 53 else "#microsoft.graph.message",
                             "webLink": "https://outlook.office.com/mail/"})
        item = items.GetNext()
    return rows


def collect_tasks(folder):
    items = folder.Items
    rows = []
    item = items.GetFirst()
    visited = 0
    while item is not None:
        visited += 1
        if visited > MAX_TASKS:
            raise DesktopUnavailable("Classic Outlook Tasks exceeded the read limit.")
        if int(item.Class) == 48:
            identifier = str(item.EntryID or "")
            if not identifier:
                raise DesktopUnavailable("Classic Outlook returned a task without an identifier.")
            due = item.DueDate
            due_date = due.date().isoformat() if isinstance(due, datetime) and 1900 <= due.year < 4500 else None
            rows.append({"id": identifier, "title": str(item.Subject or "Untitled task")[:200],
                         "due": due_date, "done": bool(item.Complete)})
        item = items.GetNext()
    return rows


def handle_request(application, request, format_date):
    requested = request.get("account") or ""
    if requested and not bennett_address(requested):
        raise DesktopUnavailable("Choose a Bennett email address.")
    address, account = select_account(application.Session, requested)
    store = account.DeliveryStore
    action = request.get("action")
    if action == "mail":
        cutoff = datetime.fromisoformat(request["mail_from"]).astimezone(timezone.utc)
        return {"account": address, "messages": collect_messages(store.GetDefaultFolder(6), cutoff)}
    if action != "read":
        raise DesktopUnavailable("Unsupported Outlook desktop action.")
    start = datetime.fromisoformat(request["start"]).astimezone(timezone.utc)
    end = datetime.fromisoformat(request["end"]).astimezone(timezone.utc)
    if not timedelta(0) < end - start <= timedelta(days=430):
        raise DesktopUnavailable("Choose a bounded Outlook calendar window.")
    events = collect_calendar(store.GetDefaultFolder(9), start, end, format_date)
    try:
        task_folder = store.GetDefaultFolder(13)
    except Exception:
        task_folder = None
    tasks = collect_tasks(task_folder) if task_folder is not None else None
    return {"account": address, "offline": bool(application.Session.Offline),
            "events": events, "tasks": tasks}


def main():
    try:
        if sys.platform != "win32":
            raise DesktopUnavailable("Classic Outlook syncing requires Windows.", error_kind="desktop_unavailable")
        import pythoncom
        import win32api
        import win32com.client
        request = json.loads(sys.stdin.read(20000))
        def format_date(value):
            # Windows NLS: LOCALE_USER_DEFAULT, DATE_SHORTDATE, TIME_NOSECONDS.
            return (win32api.GetDateFormat(0x0400, 0x0001, value, None)
                    + " " + win32api.GetTimeFormat(0x0400, 0x0002, value, None))
        pythoncom.CoInitialize()
        try:
            try:
                application = win32com.client.GetActiveObject("Outlook.Application")
            except pythoncom.com_error as error:
                if getattr(error, "hresult", None) == MK_E_UNAVAILABLE:
                    raise DesktopUnavailable(
                        "Daymark could not connect to Classic Outlook. Open Classic Outlook with the intended account, wait for it to finish starting, and retry.",
                        error_kind="desktop_unavailable",
                    ) from None
                raise
            result = handle_request(application, request, format_date)
            del application
        finally:
            pythoncom.CoUninitialize()
        print(json.dumps(result, ensure_ascii=True))
    except DesktopUnavailable as error:
        print(json.dumps({"error": str(error), "error_kind": error.error_kind})); return 1
    except ImportError:
        print(json.dumps({"error": "Install Daymark's desktop requirements to enable Classic Outlook.", "error_kind": "desktop_unavailable"})); return 1
    except Exception:
        print(json.dumps({"error": "Classic Outlook could not be read. Open Classic Outlook with your Bennett account and check for an Outlook permission prompt.", "error_kind": "desktop_unavailable"}))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
