import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN = ROOT / '.github' / 'workflows' / 'scan.yml'
RECOVERY = ROOT / '.github' / 'workflows' / 'trends-independent-recovery.yml'
CROWD_REFRESH = ROOT / '.github' / 'workflows' / 'crowd-mood-v2-refresh.yml'

class ScheduledOnlyGoogleTrendsWorkflowTests(unittest.TestCase):
    def test_manual_and_five_fixed_ist_schedule_runs_enable_google_trends(self):
        text = SCAN.read_text(encoding='utf-8')
        for cron in ('0 2 * * *', '0 4 * * *', '0 6 * * *', '0 8 * * *', '0 15 * * *'):
            self.assertGreaterEqual(text.count(cron), 3)
        self.assertEqual(text.count("TRENDS_SCAN: ${{ github.event_name == 'workflow_dispatch' ||"), 2)

    def test_crowd_mood_runs_inside_the_same_five_scheduled_pdmp_runs(self):
        text = SCAN.read_text(encoding='utf-8')
        self.assertIn('name: Refresh Crowd Mood in the same scheduled Trends run', text)
        self.assertIn('run: python crowd_mood_v2.py', text)
        self.assertIn('continue-on-error: true', text)
        self.assertIn("github.event_name == 'schedule' &&", text)

    def test_extra_polling_and_recovery_workflows_are_removed(self):
        self.assertFalse(RECOVERY.exists())
        self.assertFalse(CROWD_REFRESH.exists())

    def test_watchdog_is_non_trends_but_manual_scan_is_allowed(self):
        text = SCAN.read_text(encoding='utf-8')
        self.assertIn('types: [scan-watchdog]', text)
        self.assertNotIn('trends-slot-recovery', text)
        self.assertIn("github.event_name == 'workflow_dispatch' ||", text)

if __name__ == '__main__':
    unittest.main()
