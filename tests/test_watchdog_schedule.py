import pathlib
import unittest


WORKFLOW = pathlib.Path(__file__).resolve().parents[1] / ".github" / "workflows" / "scan-watchdog.yml"


class WatchdogScheduleTests(unittest.TestCase):
    def test_market_hours_keep_five_minute_weekday_coverage(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('- cron: "*/5 3-10 * * 1-5"', text)
        self.assertIn('- cron: "0,5,10,15,20,25 11 * * 1-5"', text)

    def test_monday_ist_early_hours_include_previous_utc_sunday(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        # 00:03 IST Monday = 18:33 UTC Sunday.
        self.assertIn('- cron: "33 18 * * 0"', text)
        # 00:33–05:03 IST Monday = 19:03–23:33 UTC Sunday.
        self.assertIn('- cron: "3,33 19-23 * * 0"', text)
        # 05:33–08:03 IST Monday = 00:03–02:33 UTC Monday.
        self.assertIn('- cron: "3,33 11-23,0-2 * * 1-5"', text)

    def test_outside_market_hours_have_staggered_backup_heartbeat(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('- cron: "4 18 * * 0"', text)
        self.assertIn('- cron: "4,34 19-23 * * 0"', text)
        self.assertIn('- cron: "4,34 11-23,0-2 * * 1-5"', text)

    def test_watchdog_remains_manual_dispatchable(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch:", text)


if __name__ == "__main__":
    unittest.main()
