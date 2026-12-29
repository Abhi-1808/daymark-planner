import csv
import io
import unittest
from datetime import date
from zoneinfo import ZoneInfo

from pydantic import ValidationError

from backend.models import Record
from backend.transfer import parse_csv, parse_ics, write_csv

ZONE = ZoneInfo("Asia/Kolkata")


def export_row(**fields):
    return {
        **Record(kind="task", title="Assignment").model_dump(),
        "source": "manual",
        **fields,
    }


class ExportSafetyTests(unittest.TestCase):
    def test_formula_prefixes_are_escaped_in_every_string_column(self):
        # These fields can also be loaded from records stored before validation.
        row = export_row(
            title="=2+3",
            notes="+4+5",
            course="-2",
            location="@room",
            parent="=parent",
            start="\t=unsafe",
            end="  +unsafe",
            due="＝2+3",
            repeat_until="\r@unsafe",
        )
        exported = next(csv.DictReader(io.StringIO(write_csv([row]))))
        for field, value in row.items():
            if field in ("title", "notes", "course", "location", "parent",
                         "start", "end", "due", "repeat_until"):
                self.assertEqual(exported[field], "'" + value, field)

    def test_csv_round_trip_preserves_text_and_parent_values(self):
        records = [
            export_row(title="=2+3", notes="'=original", course="-12",
                       location="Room 4, second floor", parent="=parent",
                       start="2026-12-29", end="2026-12-30",
                       due="2026-12-30", minutes=45),
            export_row(kind="event", title="Normal meeting",
                       notes="\n".join(("Line 1", "Line 2")),
                       start="2026-12-29T04:30:00.000+00:00",
                       end="2026-12-29T05:30:00.000+00:00",
                       parent="6d991b781f794d87ae8bb2c5e5d1d7a1"),
            export_row(title="''=two apostrophes", parent="'ordinary id"),
        ]
        data = write_csv(records).encode()
        imported = list(parse_csv(data, ZONE).values())
        expected = [Record.model_validate({key: val for key, val in row.items()
                                           if key != "source"}) for row in records]
        self.assertEqual(imported, expected)

    def test_invalid_optional_dates_are_rejected_for_all_non_event_records(self):
        for kind in ("task", "course", "attendance"):
            defaults = {"due": "2026-12-29", "course": "CS101"} if kind == "attendance" else {}
            for field in ("start", "end", "due", "repeat_until"):
                with self.subTest(kind=kind, field=field), self.assertRaises(ValidationError):
                    Record(kind=kind, title="Invalid dates",
                           **{**defaults, field: "=2+3"})
        with self.assertRaises(ValidationError):
            Record(kind="task", title="Bad time", start="2026-12-29T09:00:00")
        with self.assertRaises(ValidationError):
            Record(kind="task", title="Bad day", due="2026-02-30")
        with self.assertRaises(ValidationError):
            Record(kind="task", title="Overflow", end="0001-01-01T00:00:00+01:00")

    def test_valid_non_event_dates_and_empty_optional_values(self):
        task = Record(kind="task", title="Assignment", start="2026-12-29",
                      end="2026-12-29T10:00:00+05:30", due="", repeat_until="")
        self.assertEqual(task.start, "2026-12-29")
        self.assertEqual(task.end, "2026-12-29T04:30:00.000+00:00")
        self.assertIsNone(task.due)
        self.assertIsNone(task.repeat_until)
        course = Record(kind="course", title="CS101", start="", end="")
        self.assertIsNone(course.start)
        self.assertIsNone(course.end)

    def test_csv_invalid_task_date_reports_the_row(self):
        data = b"kind,title,start\ntask,Good,2026-12-29\ntask,Bad,=2+3\n"
        with self.assertRaisesRegex(ValueError, "CSV row 3"):
            parse_csv(data, ZONE)

    def test_csv_malformed_quoting_raises_a_validation_error(self):
        data = b'kind,title\ntask,"Unclosed quote\n'
        with self.assertRaisesRegex(ValueError, "CSV has malformed quoting"):
            parse_csv(data, ZONE)

    def test_ics_rejects_non_calendar_without_breaking_empty_feed(self):
        invalid = b"BEGIN:VJOURNAL\r\nUID:wrong\r\nEND:VJOURNAL\r\n"
        with self.assertRaisesRegex(ValueError, "VCALENDAR"):
            parse_ics(invalid, ZONE, "camu", date(2026, 12, 29))
        empty = b"BEGIN:VCALENDAR\r\nVERSION:2.0\r\nEND:VCALENDAR\r\n"
        self.assertEqual(parse_ics(empty, ZONE, "camu", date(2026, 12, 29)), {})
