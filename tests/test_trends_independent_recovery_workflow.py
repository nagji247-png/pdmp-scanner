import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN = ROOT / '.github' / 'workflows' / 'scan.yml'
RECOVERY = ROOT / '.github' / 'workflows' / 'trends-independent-recovery.yml'
CROWD_REFRESH = ROOT / '.github' / 'workflows' / 'crowd-mood-v2-refresh.yml'
WATCHDOG = ROOT / '.github' / 'workflows' / 'scan-watchdog.yml'

EXPECTED_RECOVERY_CRONS = (
    '3 8 * * *',
    '23 2 * * *',
    '23 4 * * *',
    '23 6 * * *',
    '23 8 * * *',
    '23 15 * * *',
)


class ScheduledOnlyGoogleTrendsWorkflowTests(unittest.TestCase):
    def test_manual_and_five_fixed_ist_schedule_runs_enable_google_trends(self):
        text = SCAN.read_text(encoding='utf-8')
        for cron in ('3 2 * * *', '3 4 * * *', '3 6 * * *', '3 15 * * *'):
            self.assertGreaterEqual(text.count(cron), 3)
        self.assertNotIn('cron: "0 8 * * *"', text)
        self.assertIn("github.event.action == 'scheduled-trends-recovery'", text)
        self.assertEqual(text.count('TRENDS_SCAN:'), 2)
        self.assertIn("github.event_name == 'workflow_dispatch'", text)
        self.assertIn("github.event.action == 'scheduled-trends-recovery'", text)

    def test_recovery_has_one_check_23_minutes_after_each_slot(self):
        text = RECOVERY.read_text(encoding='utf-8')
        self.assertIn('schedule:', text)
        for cron in EXPECTED_RECOVERY_CRONS:
            self.assertEqual(text.count(f'cron: "{cron}"'), 1)
        self.assertEqual(len(re.findall(r'^\s+- cron:', text, re.MULTILINE)), 6)
        self.assertIn('"3 8 * * *": "1330"', text)
        self.assertNotIn('*/5', text)
        self.assertNotIn('*/20', text)
        self.assertIn('minutesAfterSlot < (isPrimaryTrigger ? 0 : 20)', text)
        self.assertIn('minutesUntilNextSlot <= 0', text)
        self.assertNotIn('> 45', text)
        self.assertIn('isPrimaryTrigger', text)
        self.assertIn('getWorkflowRun', text)
        self.assertIn('run_started_at', text)
        self.assertIn('getWorkflowRun', text)
        self.assertNotIn('workflow_run:', text)
        self.assertNotIn('repository_dispatch:', text)
        self.assertNotIn('workflow_dispatch:', text)

    def test_recovery_checks_slot_publication_and_active_original_run(self):
        text = RECOVERY.read_text(encoding='utf-8')
        self.assertIn('listWorkflowRuns', text)
        self.assertIn('display_title', text)
        self.assertIn('daily_slots', text)
        self.assertIn('publishedStatus === "success"', text)
        self.assertIn('original-or-recovery-run-still-active', text)
        self.assertIn('event: "repository_dispatch"', text)
        self.assertIn('createDispatchEvent', text)
        self.assertIn('scheduled-trends-recovery', text)
        self.assertIn('scheduled-trends-recovery', text)

    def test_recovery_dispatch_is_the_only_nonmanual_non_schedule_trends_path(self):
        text = SCAN.read_text(encoding='utf-8')
        self.assertIn('types: [scan-watchdog, scheduled-trends-recovery]', text)
        self.assertNotIn("github.event.action == 'scan-watchdog'", text)
        self.assertIn("github.event_name == 'repository_dispatch' && github.event.action == 'scheduled-trends-recovery'", text)
        self.assertIn('github.event.client_payload.slot_id', text)
        self.assertIn("github.event_name == 'workflow_dispatch'", text)
        self.assertIn('run-name: PDMP Scan -', text)

    def test_crowd_mood_runs_in_original_recovery_and_manual_trends_runs(self):
        text = SCAN.read_text(encoding='utf-8')
        self.assertIn('name: Refresh Crowd Mood in the same scheduled/manual Trends run', text)
        self.assertIn('run: python crowd_mood_v2.py', text)
        mood_start = text.index('name: Refresh Crowd Mood in the same scheduled/manual Trends run')
        mood_end = text.find('\n      - name:', mood_start)
        mood_step = text[mood_start:mood_end if mood_end >= 0 else None]
        self.assertNotIn('continue-on-error:', mood_step)
        self.assertIn("github.event.action == 'scheduled-trends-recovery'", text)
        self.assertIn("github.event_name == 'workflow_dispatch'", text)
        self.assertFalse(CROWD_REFRESH.exists())

    def test_legacy_watchdog_has_no_google_trends_recovery_or_dispatch(self):
        text = WATCHDOG.read_text(encoding='utf-8')
        self.assertNotIn('trends_slot_recovery_eligible', text)
        self.assertNotIn('trends-slot-recovery', text)
        self.assertNotIn('TRENDS_SCAN', text)
        self.assertNotIn('Google Trends slot', text)

    def test_watchdog_and_normal_pdmp_scans_do_not_request_trends(self):
        text = SCAN.read_text(encoding='utf-8')
        self.assertIn('types: [scan-watchdog, scheduled-trends-recovery]', text)
        self.assertIn("github.event_name == 'workflow_dispatch'", text)
        for line in text.splitlines():
            if 'TRENDS_SCAN:' in line:
                self.assertNotIn('scan-watchdog', line)


if __name__ == '__main__':
    unittest.main()
