import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN = ROOT / ".github" / "workflows" / "scan.yml"
RECOVERY = ROOT / ".github" / "workflows" / "trends-independent-recovery.yml"
CROWD_REFRESH = ROOT / ".github" / "workflows" / "crowd-mood-v2-refresh.yml"


class ScheduledOnlyGoogleTrendsWorkflowTests(unittest.TestCase):
    def test_only_the_five_fixed_ist_schedule_crons_enable_google_trends(self):
        text = SCAN.read_text(encoding="utf-8")
        for cron in (
            'github.event.schedule == \'0 2 * * *\'',
            'github.event.schedule == \'0 4 * * *\'',
            'github.event.schedule == \'0 6 * * *\'',
            'github.event.schedule == \'0 8 * * *\'',
            'github.event.schedule == \'0 15 * * *\'',
        ):
            self.assertGreaterEqual(text.count(cron), 3)
        self.assertNotIn("trends-slot-recovery", text)
        self.assertNotIn("TRENDS_SCAN: ${{ github.event_name == 'workflow_dispatch'", text)

    def test_crowd_mood_runs_inside_the_same_five_scheduled_pdmp_runs(self):
        text = SCAN.read_text(encoding="utf-8")
        self.assertIn("name: Refresh Crowd Mood in the same scheduled Trends run", text)
        self.assertIn("run: python crowd_mood_v2.py", text)
        self.assertIn("continue-on-error: true", text)
        self.assertIn("github.event_name == 'schedule' &&", text)

    def test_extra_polling_and_recovery_workflows_are_removed(self):
        self.assertFalse(RECOVERY.exists())
        self.assertFalse(CROWD_REFRESH.exists())

    def test_watchdog_and_manual_pdmp_runs_remain_non_trends_runs(self):
        text = SCAN.read_text(encoding="utf-8")
        self.assertIn("types: [scan-watchdog]", text)
        self.assertNotIn("TRENDS_SCAN: ${{ github.event_name == 'workflow_dispatch'", text)
        self.assertNotIn("trends-slot-recovery", text)


if __name__ == "__main__":
    unittest.main()
