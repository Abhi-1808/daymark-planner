"""Synthetic characterization of the disabled MyCamu timetable parser."""

import unittest

from backend.connectors.camo import CamuError, parse_timetable


class CamuTimetableCharacterizationTests(unittest.TestCase):
    def test_offset_events_are_normalized_to_utc_records(self):
        records = parse_timetable([[
            {
                "_id": "event-1",
                "title": "Database Systems",
                "start": "2026-10-27T10:00:00+05:30",
                "end": "2026-10-27T11:00:00+05:30",
                "SubCd": "CS201",
                "Location": "Block A",
            },
        ]], "student-1")

        record = next(iter(records.values()))
        self.assertEqual((record.title, record.course, record.location),
                         ("Database Systems", "CS201", "Block A"))
        self.assertEqual((record.start, record.end),
                         ("2026-10-27T04:30:00.000+00:00", "2026-10-27T05:30:00.000+00:00"))

    def test_all_day_and_cancelled_rows_are_filtered_by_current_parser(self):
        records = parse_timetable([[
            {"_id": "class", "title": "Class", "start": "2026-10-27T04:30:00Z",
             "end": "2026-10-27T05:30:00Z"},
            {"_id": "cancelled", "title": "Cancelled", "start": "2026-10-27T06:00:00Z",
             "end": "2026-10-27T07:00:00Z", "StF1": "C"},
            {"_id": "all-day", "title": "Holiday", "start": "2026-10-27T00:00:00Z",
             "end": "2026-10-28T00:00:00Z", "allDay": True},
        ]], "student-1")

        self.assertEqual(len(records), 1)
        self.assertEqual(next(iter(records.values())).title, "Class")

    def test_missing_end_is_rejected_without_returning_a_partial_result(self):
        rows = [[
            {"_id": "valid", "title": "Class", "start": "2026-10-27T04:30:00Z",
             "end": "2026-10-27T05:30:00Z"},
            {"_id": "missing-end", "title": "Incomplete", "start": "2026-10-27T06:00:00Z"},
        ]]

        with self.assertRaisesRegex(CamuError, "invalid timetable time range"):
            parse_timetable(rows, "student-1")

    def test_malformed_groups_and_rows_are_rejected(self):
        for groups in (["not-a-group"], [[{"title": "Missing start"}]]):
            with self.subTest(groups=groups), self.assertRaises(CamuError):
                parse_timetable(groups, "student-1")

    def test_provider_ids_are_deduplicated_and_stable_for_same_student_and_date(self):
        first = {
            "_id": "provider-event-1",
            "title": "Database Systems",
            "start": "2026-10-27T04:30:00Z",
            "end": "2026-10-27T05:30:00Z",
        }
        changed = {**first, "title": "Updated title", "start": "2026-10-27T06:00:00Z",
                   "end": "2026-10-27T07:00:00Z"}
        first_result = parse_timetable([[first, first]], "student-1")
        changed_result = parse_timetable([[changed]], "student-1")
        other_student_result = parse_timetable([[first]], "student-2")

        self.assertEqual(len(first_result), 1)
        self.assertEqual(set(first_result), set(changed_result))
        self.assertNotEqual(set(first_result), set(other_student_result))


if __name__ == "__main__":
    unittest.main()
