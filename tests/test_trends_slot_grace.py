import datetime as dt
import unittest

from fetch_and_score import trends_slot_is_on_time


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


if __name__ == "__main__":
    unittest.main()
