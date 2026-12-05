import datetime as dt
import unittest
from unittest.mock import patch

from auto_validation_recovery import (choose_recovery_target, choose_trends_recovery_slot, run_recovery, COOLDOWN_MINUTES, AUTO_RETRY_COOLDOWN_MINUTES, GOOGLE_TRENDS_RECOVERY_COOLDOWN_MINUTES)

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



    def test_google_trends_automatic_retry_uses_shared_45_minute_cooldown(self):
        checks = {"google_trends": {"status": "STALE"}}
        history = {"google_trends": [{
            "status": "completed", "event": "repository_dispatch",
            "created_at": (NOW - dt.timedelta(minutes=GOOGLE_TRENDS_RECOVERY_COOLDOWN_MINUTES - 1)).isoformat(),
        }]}
        workflow, _ = choose_recovery_target(checks, history, NOW)
        self.assertIsNone(workflow)

    def test_google_trends_retry_allowed_after_shared_45_minute_cooldown(self):
        checks = {"google_trends": {"status": "STALE"}}
        history = {"google_trends": [{
            "status": "completed", "event": "repository_dispatch",
            "created_at": (NOW - dt.timedelta(minutes=GOOGLE_TRENDS_RECOVERY_COOLDOWN_MINUTES + 1)).isoformat(),
        }]}
        workflow, filename = choose_recovery_target(checks, history, NOW)
        self.assertEqual(workflow, "repository_dispatch:trends-slot-recovery")
        self.assertEqual(filename, "google_trends")

    def test_google_trends_persisted_429_cooldown_blocks_recovery_dispatch(self):
        checks = {"google_trends": {"status": "STALE"}}
        cooldown_until = (NOW + dt.timedelta(minutes=60)).isoformat()
        workflow, reason = choose_recovery_target(
            checks, {}, NOW, trends_cooldown_until=cooldown_until
        )
        self.assertIsNone(workflow)
        self.assertIn("no eligible target", reason)

    def test_google_trends_recovery_resumes_after_persisted_429_cooldown(self):
        checks = {"google_trends": {"status": "STALE"}}
        cooldown_until = (NOW - dt.timedelta(minutes=1)).isoformat()
        workflow, filename = choose_recovery_target(
            checks, {}, NOW, trends_cooldown_until=cooldown_until
        )
        self.assertEqual(workflow, "repository_dispatch:trends-slot-recovery")
        self.assertEqual(filename, "google_trends")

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


    def test_run_recovery_passes_published_slot_ledger_and_dispatches_selected_slot(self):
        daily_slots = {
            "date": "2026-12-02",
            "slots": {"1900": {"status": "missed"}},
        }
        report = {
            "overall": "BLOCKED",
            "snapshot_file_checks": {
                "google_trends": {"status": "STALE"},
            },
            "google_trends": {"status": "STALE", "daily_slots": daily_slots},
        }
        calls = []

        def fake_github_request(url, token, method="GET", body=None):
            calls.append((url, method, body))
            return {"workflow_runs": []} if method == "GET" else {}

        with patch("auto_validation_recovery.github_request", side_effect=fake_github_request):
            with patch("auto_validation_recovery.choose_trends_recovery_slot", return_value="1900") as selector:
                result = run_recovery("owner/repo", "token", report)

        self.assertEqual(selector.call_args.args[0], daily_slots)
        self.assertEqual(result["status"], "DISPATCHED")
        self.assertEqual(result["snapshot_file"], "google_trends:1900")
        dispatches = [item for item in calls if item[1] == "POST"]
        self.assertEqual(len(dispatches), 1)
        self.assertEqual(dispatches[0][2]["event_type"], "trends-slot-recovery")
        self.assertEqual(dispatches[0][2]["client_payload"]["trends_slot"], "1900")

    def test_previous_day_missed_slots_trigger_latest_refresh_not_false_slot_completion(self):
        yesterday = (dt.datetime.now(UTC).date() - dt.timedelta(days=1)).isoformat()
        report = {
            "overall": "BLOCKED",
            "snapshot_file_checks": {"google_trends": {"status": "STALE"}},
            "google_trends": {
                "status": "STALE",
                "daily_slots": {"date": yesterday, "slots": {"1900": {"status": "missed"}}},
            },
        }
        calls = []

        def fake_github_request(url, token, method="GET", body=None):
            calls.append((url, method, body))
            return {"workflow_runs": []} if method == "GET" else {}

        with patch("auto_validation_recovery.github_request", side_effect=fake_github_request):
            with patch("auto_validation_recovery.choose_trends_recovery_slot", return_value=None):
                result = run_recovery("owner/repo", "token", report)

        self.assertEqual(result["status"], "DISPATCHED")
        self.assertEqual(result["snapshot_file"], "google_trends:latest-refresh")
        dispatches = [item for item in calls if item[1] == "POST"]
        self.assertEqual(len(dispatches), 1)
        self.assertIn("/actions/workflows/scan.yml/dispatches", dispatches[0][0])
        self.assertEqual(dispatches[0][2], {"ref": "main"})

    def test_current_day_without_elapsed_slot_does_not_dispatch_latest_refresh(self):
        today = dt.datetime.now(UTC).astimezone(
            dt.timezone(dt.timedelta(hours=5, minutes=30))
        ).date().isoformat()
        report = {
            "overall": "BLOCKED",
            "snapshot_file_checks": {"google_trends": {"status": "STALE"}},
            "google_trends": {
                "status": "STALE",
                "daily_slots": {"date": today, "slots": {}},
            },
        }
        calls = []

        def fake_github_request(url, token, method="GET", body=None):
            calls.append((url, method, body))
            return {"workflow_runs": []} if method == "GET" else {}

        with patch("auto_validation_recovery.github_request", side_effect=fake_github_request):
            with patch("auto_validation_recovery.choose_trends_recovery_slot", return_value=None):
                result = run_recovery("owner/repo", "token", report)

        self.assertEqual(result["status"], "SKIPPED")
        self.assertFalse(any(item[1] == "POST" for item in calls))

    def test_late_recovery_does_not_dispatch_before_first_slot(self):
        early = dt.datetime(2026, 12, 1, 3, 0, tzinfo=UTC)
        daily = {"date": "2026-12-01", "slots": {}}
        self.assertIsNone(choose_trends_recovery_slot(daily, early))

    def test_late_recovery_requires_same_ist_day(self):
        daily = {"date": "2026-11-30", "slots": {"1900": {"status": "missed"}}}
        self.assertIsNone(choose_trends_recovery_slot(daily, NOW))

if __name__ == "__main__":
    unittest.main()
