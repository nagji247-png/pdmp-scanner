import unittest
from pathlib import Path


class WatchdogWorkflowConfigTests(unittest.TestCase):
    def test_watchdog_resolves_pdmp_scan_by_workflow_file_path(self):
        watchdog = Path(".github/workflows/scan-watchdog.yml").read_text(encoding="utf-8")
        self.assertIn('/actions/workflows/scan.yml', watchdog)
        self.assertIn('scan_workflow.get("id")', watchdog)
        self.assertNotIn("workflow_id=389470309", watchdog)

    def test_watchdog_recovery_event_is_accepted_by_pdmp_scan(self):
        watchdog = Path(".github/workflows/scan-watchdog.yml").read_text(encoding="utf-8")
        scan = Path(".github/workflows/scan.yml").read_text(encoding="utf-8")
        self.assertIn('event_type": "scan-watchdog"', watchdog)
        self.assertIn("repository_dispatch:", scan)
        self.assertIn("scan-watchdog", scan)
        self.assertNotIn("scheduled-trends-recovery", scan)
        # Legacy watchdog recovery must not trigger an extra Google Trends scan.
        self.assertNotIn("trends-slot-recovery", scan)

    def test_workflow_run_scan_checks_out_latest_main_not_archive_run_sha(self):
        scan = Path(".github/workflows/scan.yml").read_text(encoding="utf-8")
        self.assertIn("github.event_name == 'workflow_run' && 'main'", scan)
        self.assertIn("github.event_name == 'pull_request' && github.event.pull_request.head.sha", scan)
        self.assertIn("|| github.ref", scan)

    def test_watchdog_keeps_ten_minute_stale_data_check(self):
        watchdog = Path(".github/workflows/scan-watchdog.yml").read_text(encoding="utf-8")
        self.assertIn('cron: "*/5 3-10 * * 1-5"', watchdog)
        self.assertIn('cron: "0,5,10,15,20,25 11 * * 1-5"', watchdog)
        self.assertIn('cron: "3,18,33,48 18-23 * * 0"', watchdog)
        self.assertIn('cron: "3,18,33,48 0-2 * * 1-5"', watchdog)
        self.assertIn('cron: "3,18,33,48 11-23 * * 1-5"', watchdog)
        self.assertIn('cron: "8,23,38,53 18-23 * * 0"', watchdog)
        self.assertIn('cron: "8,23,38,53 0-2 * * 1-5"', watchdog)
        self.assertIn('cron: "8,23,38,53 11-23 * * 1-5"', watchdog)
        self.assertIn("age_minutes <= 35", watchdog)


if __name__ == "__main__":
    unittest.main()