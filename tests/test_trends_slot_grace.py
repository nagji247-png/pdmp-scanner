import datetime as dt
import unittest

from fetch_and_score import compact_trends_slot_evidence, expire_pending_trends_slots, trends_slot_is_on_time


class TrendsSlotGraceTests(unittest.TestCase):
    IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
    LABELS = {"0730": "07:30", "0930": "09:30", "1130": "11:30", "1330": "13:30", "2030": "20:30"}

    def test_slot_at_scheduled_time_is_accepted(self):
        now = dt.datetime(2026, 11, 30, 7, 30, tzinfo=self.IST)
        self.assertTrue(trends_slot_is_on_time("0730", now, self.LABELS))

    def test_slot_within_45_minute_grace_is_accepted(self):
        now = dt.datetime(2026, 11, 30, 8, 15, tzinfo=self.IST)
        self.assertTrue(trends_slot_is_on_time("0730", now, self.LABELS))

    def test_slot_after_45_minute_grace_is_missed(self):
        now = dt.datetime(2026, 11, 30, 8, 15, 1, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("0730", now, self.LABELS))

    def test_delayed_evening_slot_is_missed(self):
        now = dt.datetime(2026, 11, 30, 17, 53, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("0730", now, self.LABELS))

    def test_removed_1500_slot_is_rejected(self):
        now = dt.datetime(2026, 11, 30, 15, 0, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("1500", now, self.LABELS))

    def test_unknown_slot_is_rejected(self):
        now = dt.datetime(2026, 11, 30, 7, 30, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("1234", now, self.LABELS))

    def test_each_expired_slot_is_marked_missed_on_regular_scan(self):
        now = dt.datetime(2026, 11, 30, 21, 30, tzinfo=self.IST)
        state = {"date": "2026-11-30", "slots": {}}
        result = expire_pending_trends_slots(state, now, self.LABELS)
        for slot_id, label in self.LABELS.items():
            with self.subTest(slot=slot_id):
                self.assertEqual(result["slots"][slot_id]["status"], "missed")
                self.assertEqual(result["slots"][slot_id]["time"], label)
                self.assertTrue(result["slots"][slot_id].get("checked_at"))
                self.assertIn("45 मिनट", result["slots"][slot_id]["error"])

    def test_expired_slot_becomes_missed_even_if_record_was_pending(self):
        now = dt.datetime(2026, 11, 30, 10, 1, tzinfo=self.IST)
        state = {"date": "2026-11-30", "slots": {"0730": {"status": "pending"}}}
        result = expire_pending_trends_slots(state, now, self.LABELS)
        self.assertEqual(result["slots"]["0730"]["status"], "missed")

    def test_future_slot_stays_pending(self):
        now = dt.datetime(2026, 11, 30, 15, 30, tzinfo=self.IST)
        state = {"date": "2026-11-30", "slots": {"2030": {"status": "pending"}}}
        result = expire_pending_trends_slots(state, now, self.LABELS)
        self.assertEqual(result["slots"]["2030"]["status"], "pending")

    def test_existing_success_failed_and_missed_records_are_preserved(self):
        now = dt.datetime(2026, 11, 30, 21, 30, tzinfo=self.IST)
        state = {"date": "2026-11-30", "slots": {
            "0730": {"status": "success", "source_data_time": "2026-11-30T07:35:00+05:30"},
            "0930": {"status": "failed", "error": "original failure"},
            "1130": {"status": "missed", "error": "original missed"},
        }}
        result = expire_pending_trends_slots(state, now, self.LABELS)
        self.assertEqual(result["slots"]["0730"]["status"], "success")
        self.assertEqual(result["slots"]["0930"]["error"], "original failure")
        self.assertEqual(result["slots"]["1130"]["error"], "original missed")

    def test_late_run_preserves_existing_terminal_slot_results(self):
        from fetch_and_score import mark_trends_slot_missed_if_unrecorded

        now = dt.datetime(2026, 11, 30, 20, 0, tzinfo=self.IST)
        original = {
            "0915": {"status": "success", "source_data_time": "2026-11-30T09:20:00+05:30"},
            "1100": {"status": "failed", "error": "original failure"},
            "1300": {"status": "missed", "error": "original missed"},
        }
        state = {"date": "2026-11-30", "slots": {key: dict(value) for key, value in original.items()}}
        result = mark_trends_slot_missed_if_unrecorded(state, "0915", "09:15", now)
        result = mark_trends_slot_missed_if_unrecorded(result, "1100", "11:00", now)
        result = mark_trends_slot_missed_if_unrecorded(result, "1300", "13:00", now)
        self.assertEqual(result["slots"], original)

    def test_late_run_marks_only_missing_or_pending_slot_missed(self):
        from fetch_and_score import mark_trends_slot_missed_if_unrecorded

        now = dt.datetime(2026, 11, 30, 10, 1, tzinfo=self.IST)
        state = {"date": "2026-11-30", "slots": {"0915": {"status": "pending"}}}
        result = mark_trends_slot_missed_if_unrecorded(state, "0915", "09:15", now)
        self.assertEqual(result["slots"]["0915"]["status"], "missed")
        self.assertTrue(result["slots"]["0915"].get("checked_at"))

        empty = {"date": "2026-11-30", "slots": {}}
        result = mark_trends_slot_missed_if_unrecorded(empty, "0915", "09:15", now)
        self.assertEqual(result["slots"]["0915"]["status"], "missed")

    def test_other_day_state_is_not_modified(self):
        now = dt.datetime(2026, 11, 30, 21, 30, tzinfo=self.IST)
        state = {"date": "2026-11-29", "slots": {}}
        result = expire_pending_trends_slots(state, now, self.LABELS)
        self.assertEqual(result["slots"], {})

    def test_missed_slot_is_preserved_in_compact_archive(self):
        checked_at = "2026-11-30T10:02:00+05:30"
        reason = "निर्धारित समय के 45 मिनट बाद रन शुरू हुआ; यह स्लॉट दैनिक औसत में शामिल नहीं होगा"
        result = compact_trends_slot_evidence({
            "daily_slots": {
                "date": "2026-11-30",
                "slots": {
                    "0730": {"time": "07:30", "status": "missed", "checked_at": checked_at, "error": reason}
                }
            }
        })
        slot = next(item for item in result["slots"] if item["id"] == "0730")
        self.assertEqual(slot["status"], "missed")
        self.assertEqual(slot["checked_at"], checked_at)
        self.assertEqual(slot["error"], reason)

    def test_pending_slot_remains_pending_in_compact_archive(self):
        result = compact_trends_slot_evidence({
            "daily_slots": {"date": "2026-11-30", "slots": {"0730": {"status": "pending"}}}
        })
        slot = next(item for item in result["slots"] if item["id"] == "0730")
        self.assertEqual(slot["status"], "pending")


if __name__ == "__main__":
    unittest.main()
