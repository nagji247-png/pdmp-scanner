import datetime as dt
import unittest

from auto_validation_recovery import (choose_recovery_target, choose_trends_recovery_slot, COOLDOWN_MINUTES, AUTO_RETRY_COOLDOWN_MINUTES)

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class RecoveryTargetTests(unittest.TestCase):
    def test_only_one_stale_snapshot_is_selected_per_cycle(self):
        checks = {
            "daily_stock_buying_activity.json": {"status": "INCOMPLETE"},
            "sector-analysis.json": {"status": "INCOMPLETE"},
            "index_constituent_rosters.json": {"status": "STALE"},
            "mcx_bhavcopy_archive.json": {"status": "STALE"},
        }
        workflow, filename = choose_recovery_target(checks, {}, NOW)
        self.assertEqual(workflow, "refresh-daily-stock-buying-activity.yml")
        self.assertEqual(filename, "daily_stock_buying_activity.json")

    def test_active_workflow_is_never_dispatched_again(self):
        checks = {"sector-analysis.json": {"status": "INCOMPLETE"}}
        history = {"sector-analysis.json": [{"status": "in_progress", "event": "schedule"}]}
        workflow, reason = choose_recovery_target(checks, history, NOW)
        self.assertIsNone(workflow)
        self.assertIn("no eligible target", reason)

    def test_recent_manual_dispatch_obeys_six_hour_cooldown(self):
        checks = {"sector-analysis.json": {"status": "STALE"}}
        history = {"sector-analysis.json": [{
            "status": "completed", "event": "workflow_dispatch",
            "created_at": (NOW - dt.timedelta(minutes=COOLDOWN_MINUTES - 1)).isoformat(),
        }]}
        workflow, _ = choose_recovery_target(checks, history, NOW)
        self.assertIsNone(workflow)

    def test_elapsed_cooldown_allows_retry(self):
        checks = {"mcx_bhavcopy_archive.json": {"status": "STALE"}}
        history = {"mcx_bhavcopy_archive.json": [{
            "status": "completed", "event": "workflow_dispatch",
            "created_at": (NOW - dt.timedelta(minutes=COOLDOWN_MINUTES + 1)).isoformat(),
        }]}
        workflow, filename = choose_recovery_target(checks, history, NOW)
        self.assertEqual(workflow, "mcx-eod-archive.yml")
        self.assertEqual(filename, "mcx_bhavcopy_archive.json")

    def test_fresh_snapshots_are_not_dispatched(self):
        checks = {name: {"status": "FRESH"} for name in (
            "sector-analysis.json", "index_constituent_rosters.json", "mcx_bhavcopy_archive.json"
        )}
        workflow, _ = choose_recovery_target(checks, {}, NOW)
        self.assertIsNone(workflow)

    def test_recent_scheduled_attempt_uses_short_automatic_retry_cooldown(self):
        checks = {"daily_stock_buying_activity.json": {"status": "STALE"}}
        history = {"daily_stock_buying_activity.json": [{
            "status": "completed", "event": "schedule",
            "created_at": (NOW - dt.timedelta(minutes=AUTO_RETRY_COOLDOWN_MINUTES - 1)).isoformat(),
        }]}
        workflow, _ = choose_recovery_target(checks, history, NOW)
        self.assertIsNone(workflow)

    def test_scheduled_attempt_can_retry_after_short_cooldown(self):
        checks = {"daily_stock_buying_activity.json": {"status": "STALE"}}
        history = {"daily_stock_buying_activity.json": [{
            "status": "completed", "event": "schedule",
            "created_at": (NOW - dt.timedelta(minutes=AUTO_RETRY_COOLDOWN_MINUTES + 1)).isoformat(),
        }]}
        workflow, filename = choose_recovery_target(checks, history, NOW)
        self.assertEqual(workflow, "refresh-daily-stock-buying-activity.yml")
        self.assertEqual(filename, "daily_stock_buying_activity.json")

    def test_daily_stock_activity_target_is_recoverable(self):
        checks = {"daily_stock_buying_activity.json": {"status": "INCOMPLETE"}}
        workflow, filename = choose_recovery_target(checks, {}, NOW)
        self.assertEqual(workflow, "refresh-daily-stock-buying-activity.yml")
        self.assertEqual(filename, "daily_stock_buying_activity.json")


    def test_google_trends_is_a_recoverable_source(self):
        checks = {"google_trends": {"status": "INCOMPLETE"}}
        workflow, filename = choose_recovery_target(checks, {}, NOW)
        self.assertEqual(workflow, "repository_dispatch:trends-slot-recovery")
        self.assertEqual(filename, "google_trends")


    def test_late_recovery_selects_latest_missed_slot_after_all_windows(self):
        daily = {"date": "2026-12-01", "slots": {
            "0915": {"status": "missed", "checked_at": "2026-12-01T04:00:00Z"},
            "1100": {"status": "missed", "checked_at": "2026-12-01T05:45:00Z"},
            "1300": {"status": "missed", "checked_at": "2026-12-01T07:45:00Z"},
            "1900": {"status": "missed", "checked_at": "2026-12-01T13:45:00Z"},
        }}
        self.assertEqual(choose_trends_recovery_slot(daily, dt.datetime(2026, 12, 1, 17, 0, tzinfo=UTC)), "1900")

    def test_late_recovery_skips_latest_success_and_uses_prior_missed_slot(self):
        daily = {"date": "2026-12-01", "slots": {
            "0915": {"status": "missed"},
            "1100": {"status": "missed"},
            "1300": {"status": "missed"},
            "1900": {"status": "success", "source_data_time": (dt.datetime(2026, 12, 1, 17, 0, tzinfo=UTC) - dt.timedelta(minutes=20)).isoformat()},
        }}
        self.assertEqual(choose_trends_recovery_slot(daily, dt.datetime(2026, 12, 1, 17, 0, tzinfo=UTC)), "1300")

    def test_late_recovery_retries_success_with_stale_source_timestamp(self):
        now = dt.datetime(2026, 12, 1, 17, 0, tzinfo=UTC)
        daily = {"date": "2026-12-01", "slots": {
            "0915": {"status": "missed"},
            "1100": {"status": "success", "source_data_time": (now - dt.timedelta(minutes=200)).isoformat()},
            "1300": {"status": "success", "source_data_time": (now - dt.timedelta(minutes=20)).isoformat()},
        }}
        self.assertEqual(choose_trends_recovery_slot(daily, now), "1100")

    def test_late_recovery_retries_success_without_valid_source_timestamp(self):
        now = dt.datetime(2026, 12, 1, 17, 0, tzinfo=UTC)
        daily = {"date": "2026-12-01", "slots": {
            "0915": {"status": "missed"},
            "1100": {"status": "success"},
        }}
        self.assertEqual(choose_trends_recovery_slot(daily, now), "1100")

    def test_late_recovery_does_not_dispatch_before_first_slot(self):
        early = dt.datetime(2026, 12, 1, 3, 0, tzinfo=UTC)
        daily = {"date": "2026-12-01", "slots": {}}
        self.assertIsNone(choose_trends_recovery_slot(daily, early))

    def test_late_recovery_requires_same_ist_day(self):
        daily = {"date": "2026-11-30", "slots": {"1900": {"status": "missed"}}}
        self.assertIsNone(choose_trends_recovery_slot(daily, NOW))

if __name__ == "__main__":
    unittest.main()
