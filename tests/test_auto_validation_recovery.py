import datetime as dt
import unittest

from auto_validation_recovery import choose_recovery_target, COOLDOWN_MINUTES

UTC = dt.timezone.utc
NOW = dt.datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


class RecoveryTargetTests(unittest.TestCase):
    def test_only_one_stale_snapshot_is_selected_per_cycle(self):
        checks = {
            "sector-analysis.json": {"status": "INCOMPLETE"},
            "index_constituent_rosters.json": {"status": "STALE"},
            "mcx_bhavcopy_archive.json": {"status": "STALE"},
        }
        workflow, filename = choose_recovery_target(checks, {}, NOW)
        self.assertEqual(workflow, "sector-analysis.yml")
        self.assertEqual(filename, "sector-analysis.json")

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


if __name__ == "__main__":
    unittest.main()
