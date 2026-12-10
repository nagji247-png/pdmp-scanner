import datetime as dt
import unittest

from watchdog_trends_recovery import trends_slot_recovery_eligible


class TrendsWatchdogRecoveryTests(unittest.TestCase):
    IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
    SCHEDULED = dt.datetime(2026, 12, 2, 9, 15, tzinfo=IST)
    NOW = dt.datetime(2026, 12, 2, 9, 30, tzinfo=IST)

    def eligible(self, record, now=None):
        return trends_slot_recovery_eligible(
            slot_id="0915",
            now_ist=now or self.NOW,
            scheduled_ist=self.SCHEDULED,
            record=record,
        )

    def test_missing_slot_is_recovered_inside_grace(self):
        self.assertTrue(self.eligible(None))

    def test_missing_slot_retries_after_recent_cancelled_dispatch(self):
        recent = self.NOW - dt.timedelta(minutes=44)
        self.assertTrue(trends_slot_recovery_eligible(
            slot_id="0915", now_ist=self.NOW, scheduled_ist=self.SCHEDULED,
            record=None, last_recovery_dispatch_ist=recent,
        ))

    def test_failed_slot_can_retry_inside_grace_after_failed_attempt(self):
        record = {"status": "failed", "checked_at": "2026-12-02T03:48:00Z"}
        self.assertTrue(self.eligible(record))

    def test_failed_slot_retries_without_long_dispatch_cooldown(self):
        record = {"status": "failed", "checked_at": "2026-12-02T09:25:00+05:30"}
        self.assertTrue(self.eligible(record))

    def test_success_is_never_retried(self):
        record = {"status": "success", "source_data_time": "2026-12-02T09:20:00+05:30"}
        self.assertFalse(self.eligible(record))

    def test_pending_slot_is_recovered_when_no_recent_dispatch_exists(self):
        self.assertTrue(self.eligible({"status": "pending"}))

    def test_pending_slot_retries_after_recent_cancelled_dispatch(self):
        recent = self.NOW - dt.timedelta(minutes=44)
        self.assertTrue(trends_slot_recovery_eligible(
            slot_id="0915", now_ist=self.NOW, scheduled_ist=self.SCHEDULED,
            record={"status": "pending"}, last_recovery_dispatch_ist=recent,
        ))

    def test_pending_slot_remains_retryable_after_previous_dispatch(self):
        prior = self.NOW - dt.timedelta(minutes=46)
        self.assertTrue(trends_slot_recovery_eligible(
            slot_id="0915", now_ist=self.NOW, scheduled_ist=self.SCHEDULED,
            record={"status": "pending"}, last_recovery_dispatch_ist=prior,
        ))

    def test_missed_slot_is_not_retried(self):
        record = {"status": "missed", "checked_at": "2026-12-02T10:01:00+05:30"}
        self.assertFalse(self.eligible(record))

    def test_unknown_records_are_not_retried(self):
        self.assertFalse(self.eligible({"status": "unknown"}))

    def test_failed_without_valid_timestamp_is_not_retried(self):
        self.assertFalse(self.eligible({"status": "failed"}))
        self.assertFalse(self.eligible({"status": "failed", "checked_at": "bad"}))

    def test_slot_outside_grace_is_not_retried(self):
        late = dt.datetime(2026, 12, 2, 10, 0, 1, tzinfo=self.IST)
        self.assertFalse(self.eligible(None, now=late))

    def test_future_slot_is_not_retried_early(self):
        early = dt.datetime(2026, 12, 2, 9, 14, tzinfo=self.IST)
        self.assertFalse(self.eligible(None, now=early))

    def test_failed_record_from_another_day_is_not_retried(self):
        record = {"status": "failed", "checked_at": "2026-12-01T09:20:00+05:30"}
        self.assertFalse(self.eligible(record))


if __name__ == "__main__":
    unittest.main()
