import datetime as dt
import unittest

from fetch_and_score import hide_expired_crowd_mood


class CrowdMoodNextSlotExpiryTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 12, 11, 16, 0, tzinfo=dt.timezone.utc)

    def test_expired_reading_is_hidden(self):
        reading = {
            "ok": True,
            "stale": False,
            "valid_until_utc": "2026-12-11T10:53:00+00:00",
            "question_highlights": {"ok": True, "items": [1, 2]},
            "trap_combined_bullish_pct": 75,
        }
        result = hide_expired_crowd_mood(reading, self.now)
        self.assertIs(result["ok"], False)
        self.assertNotIn("question_highlights", result)
        self.assertNotIn("trap_combined_bullish_pct", result)

    def test_reading_remains_until_next_scheduled_slot(self):
        reading = {"ok": True, "stale": False, "valid_until_utc": "2026-12-11T20:30:00+00:00"}
        self.assertIs(hide_expired_crowd_mood(reading, self.now), reading)

    def test_missing_or_invalid_expiry_fails_closed(self):
        for reading in ({"ok": True}, {"ok": True, "valid_until_utc": "not-a-time"}):
            with self.subTest(reading=reading):
                self.assertIs(hide_expired_crowd_mood(reading, self.now)["ok"], False)

    def test_already_unavailable_reading_stays_unavailable(self):
        reading = {"ok": False, "stale": False, "error": "already hidden"}
        self.assertIs(hide_expired_crowd_mood(reading, self.now), reading)


if __name__ == "__main__":
    unittest.main()
