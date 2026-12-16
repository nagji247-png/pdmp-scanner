import unittest
from pathlib import Path


class WatchdogWorkflowConfigTests(unittest.TestCase):
    def test_watchdog_resolves_pdmp_scan_by_workflow_file_path(self):
        watchdog = Path(".github/workflows/scan-watchdog.yml").read_text(encoding="utf-8")
        self.assertIn('/actions/workflows/scan.yml', watchdog)
        self.assertIn('scan_workflow.get("id")', watchdog)
        self.assertNotIn("workflow_id=389470309", watchdog)

    def test_watchdog_dispatch_runs_pdmp_without_trends_recovery(self):
        watchdog = Path(".github/workflows/scan-watchdog.yml").read_text(encoding="utf-8")
        scan = Path(".github/workflows/scan.yml").read_text(encoding="utf-8")
        self.assertIn('event_type": "scan-watchdog"', watchdog)
        self.assertIn("repository_dispatch:", scan)
        self.assertIn("scan-watchdog", scan)
        self.assertNotIn("scheduled-trends-recovery", scan)
        self.assertNotIn("trends-slot-recovery", scan)
        # Watchdog remains enabled, but it must never dispatch a Trends scan.

    def test_production_scans_use_current_branch_without_archive_completion_trigger(self):
        scan = Path(".github/workflows/scan.yml").read_text(encoding="utf-8")
        # Scheduled and watchdog scans run from the workflow's current branch;
        # PR validation checks out the PR head. Archive completion no longer
        # dispatches a second full PDMP scan.
        self.assertIn("github.event_name == 'pull_request' && github.event.pull_request.head.sha", scan)
        self.assertIn("|| github.ref", scan)
        self.assertNotIn("workflow_run:", scan)
        self.assertNotIn("NSE Index Option OI EOD Archive", scan)
        self.assertNotIn("NSE CM Cash Bhavcopy EOD Archive", scan)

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