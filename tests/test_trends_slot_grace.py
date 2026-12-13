import datetime as dt
import unittest

from fetch_and_score import (compact_trends_slot_evidence, crowd_trends_within_freshness, expire_pending_trends_slots, record_trends_slot_result, select_current_trends_slot, trends_slot_is_on_time, trends_within_freshness)


class TrendsSlotGraceTests(unittest.TestCase):
    IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
    LABELS = {"0730": "07:30", "0930": "09:30", "1130": "11:30", "1330": "13:30", "2030": "20:30"}

    def test_manual_run_selects_latest_current_ist_slot(self):
        cases = (
            (dt.datetime(2026, 11, 30, 8, 15, tzinfo=self.IST), "0730"),
            (dt.datetime(2026, 11, 30, 10, 5, tzinfo=self.IST), "0930"),
            (dt.datetime(2026, 11, 30, 12, 45, tzinfo=self.IST), "1130"),
            (dt.datetime(2026, 11, 30, 17, 0, tzinfo=self.IST), "1330"),
            (dt.datetime(2026, 11, 30, 22, 0, tzinfo=self.IST), "2030"),
        )
        for now, expected in cases:
            with self.subTest(now=now):
                self.assertEqual(select_current_trends_slot(now, self.LABELS), expected)

    def test_manual_run_before_first_daily_slot_does_not_claim_future_slot(self):
        now = dt.datetime(2026, 11, 30, 6, 45, tzinfo=self.IST)
        self.assertIsNone(select_current_trends_slot(now, self.LABELS))

    def test_slot_at_scheduled_time_is_accepted(self):
        now = dt.datetime(2026, 11, 30, 7, 30, tzinfo=self.IST)
        self.assertTrue(trends_slot_is_on_time("0730", now, self.LABELS))

    def test_slot_remains_valid_until_next_scheduled_slot(self):
        now = dt.datetime(2026, 11, 30, 9, 0, tzinfo=self.IST)
        self.assertTrue(trends_slot_is_on_time("0730", now, self.LABELS))

    def test_wrong_time_scheduled_event_is_rejected_for_its_named_slot(self):
        # A cron label for 20:30 must not trigger a Trends fetch at 13:01 IST.
        now = dt.datetime(2026, 11, 30, 13, 1, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("2030", now, self.LABELS))

    def test_previous_slot_expires_only_when_next_slot_begins(self):
        now = dt.datetime(2026, 11, 30, 9, 30, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("0730", now, self.LABELS))

    def test_delayed_evening_slot_is_missed(self):
        now = dt.datetime(2026, 11, 30, 17, 53, tzinfo=self.IST)
        self.assertFalse(trends_slot_is_on_time("0730", now, self.LABELS))

    def test_google_trends_readings_do_not_expire_by_minute_age_or_valid_until(self):
        now = dt.datetime(2026, 11, 30, 12, 0, tzinfo=dt.timezone.utc)
        old_stamp = (now - dt.timedelta(hours=8)).isoformat()
        trends = {"ok": True, "as_of": old_stamp}
        crowd = {
            "ok": True, "stale": False, "source_data_time": old_stamp,
            "valid_until_utc": (now - dt.timedelta(hours=1)).isoformat(),
        }
        self.assertTrue(trends_within_freshness(trends, now))
        self.assertTrue(crowd_trends_within_freshness(crowd, now))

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
                if slot_id == "2030":
                    self.assertNotIn(slot_id, result["slots"])
                    continue
                self.assertEqual(result["slots"][slot_id]["status"], "missed")
                self.assertEqual(result["slots"][slot_id]["time"], label)
                self.assertTrue(result["slots"][slot_id].get("checked_at"))
                self.assertIn("अगला निर्धारित", result["slots"][slot_id]["error"])

    def test_expired_slot_becomes_missed_even_if_record_was_pending(self):
        now = dt.datetime(2026, 11, 30, 10, 1, tzinfo=self.IST)
        state = {"date": "2026-11-30", "slots": {"0730": {"status": "pending"}}}
        result = expire_pending_trends_slots(state, now, self.LABELS)
        self.assertEqual(result["slots"]["0730"]["status"], "missed")

    def test_early_scheduled_event_does_not_mark_future_slot_missed(self):
        # Reproduces the 20:30 cron being delivered at 13:01 IST.
        now = dt.datetime(2026, 11, 30, 13, 1, tzinfo=self.IST)
        state = {"date": "2026-11-30", "slots": {}}
        result = expire_pending_trends_slots(state, now, self.LABELS)
        self.assertNotIn("2030", result["slots"])
        self.assertFalse(trends_slot_is_on_time("2030", now, self.LABELS))

    def test_early_scheduled_event_does_not_write_missed_slot(self):
        # Reproduces the 20:30 cron being delivered at 13:01 IST.
        now = dt.datetime(2026, 11, 30, 13, 1, tzinfo=self.IST)
        state = {"date": "2026-11-30", "slots": {}}
        result = record_trends_slot_result(
            state, "2030", now, self.LABELS, {"ok": False, "error": "early event"}
        )
        self.assertNotIn("2030", result["slots"])

    def test_valid_slot_records_success_or_failure(self):
        now = dt.datetime(2026, 11, 30, 20, 35, tzinfo=self.IST)
        success = {
            "ok": True, "source_data_time": "2026-11-30T20:35:00+05:30",
            "bull_score_pct": 40, "bear_score_pct": 35, "neutral_score_pct": 25,
        }
        state = {"date": "2026-11-30", "slots": {}}
        result = record_trends_slot_result(state, "2030", now, self.LABELS, success)
        self.assertEqual(result["slots"]["2030"]["status"], "success")
        failed = record_trends_slot_result(
            {"date": "2026-11-30", "slots": {}}, "2030", now, self.LABELS,
            {"ok": False, "error": "fetch failed"}
        )
        self.assertEqual(failed["slots"]["2030"]["status"], "failed")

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

    def test_other_day_state_is_not_modified(self):
        now = dt.datetime(2026, 11, 30, 21, 30, tzinfo=self.IST)
        state = {"date": "2026-11-29", "slots": {}}
        result = expire_pending_trends_slots(state, now, self.LABELS)
        self.assertEqual(result["slots"], {})

    def test_missed_slot_is_preserved_in_compact_archive(self):
        checked_at = "2026-11-30T10:02:00+05:30"
        reason = "अगला निर्धारित Trends स्लॉट शुरू हो गया; पिछली सफल Reading अगले सफल स्कैन तक बनी रहेगी"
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
