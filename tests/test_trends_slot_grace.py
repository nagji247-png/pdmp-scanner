import datetime as dt
import unittest

from fetch_and_score import compact_trends_slot_evidence, trends_slot_is_on_time


class TrendsSlotGraceTests(unittest.TestCase):
    IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
    LABELS = {"0915": "09:15", "1100": "11:00", "1300": "13:00", "1900": "19:00"}

    def test_slot_at_scheduled_time_is_accepted(self):
        now = dt.datetime(2026, 11, 30, 9, 15, tzinfo=self.IST)
        self.assertTrue(trends_slot_is_on_time("0915", now, self.LABELS))

    def test_slot_within_45_minute_grace_is_accepted(self):
        now = dt.datetime(2026, 11, 30, 10, 0, tzinfo=self.IST)
        self.assertTrue(trends_slot_is_on_time("0915", now, self.LABELS))

    def test_slot_after_45_minute_grace_is_missed(self):
        now = dt.datetime(2026, 11, 30, 10, 0, 1, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("0915", now, self.LABELS))

    def test_delayed_evening_slot_is_missed(self):
        now = dt.datetime(2026, 11, 30, 17, 53, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("0915", now, self.LABELS))

    def test_unknown_slot_is_rejected(self):
        now = dt.datetime(2026, 11, 30, 9, 15, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("1234", now, self.LABELS))

    def test_missed_slot_is_preserved_in_compact_archive(self):
        checked_at = "2026-11-30T10:02:00+05:30"
        reason = "निर्धारित समय के 45 मिनट बाद रन शुरू हुआ; यह स्लॉट दैनिक औसत में शामिल नहीं होगा"
        result = compact_trends_slot_evidence({
            "daily_slots": {
                "date": "2026-11-30",
                "slots": {
                    "0915": {"time": "09:15", "status": "missed", "checked_at": checked_at, "error": reason}
                }
            }
        })
        slot = next(item for item in result["slots"] if item["id"] == "0915")
        self.assertEqual(slot["status"], "missed")
        self.assertEqual(slot["checked_at"], checked_at)
        self.assertEqual(slot["error"], reason)

    def test_pending_slot_remains_pending_in_compact_archive(self):
        result = compact_trends_slot_evidence({
            "daily_slots": {"date": "2026-11-30", "slots": {"0915": {"status": "pending"}}}
        })
        slot = next(item for item in result["slots"] if item["id"] == "0915")
        self.assertEqual(slot["status"], "pending")


if __name__ == "__main__":
    unittest.main()
