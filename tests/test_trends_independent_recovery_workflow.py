import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN = ROOT / ".github" / "workflows" / "scan.yml"
INDEPENDENT = ROOT / ".github" / "workflows" / "trends-independent-recovery.yml"
WATCHDOG = ROOT / ".github" / "workflows" / "scan-watchdog.yml"


class IndependentGoogleTrendsWorkflowTests(unittest.TestCase):
    def test_independent_workflow_has_exact_five_ist_schedule_and_manual_trigger(self):
        text = INDEPENDENT.read_text(encoding="utf-8")
        expected = ("0 2 * * *", "0 4 * * *", "0 6 * * *", "0 8 * * *", "0 15 * * *")
        self.assertIn("workflow_dispatch:", text)
        recovery = ("10 2 * * *", "10 4 * * *", "10 6 * * *", "10 8 * * *", "10 15 * * *")
        self.assertEqual(len(re.findall(r'^\s+- cron:', text, re.MULTILINE)), 10)
        for cron in expected + recovery:
            self.assertEqual(text.count(f'cron: "{cron}"'), 1)
        self.assertIn("slot-aligned safety trigger (+10 min)", text)
        self.assertNotIn("repository_dispatch:", text)
        self.assertNotIn("workflow_run:", text)
        self.assertNotIn("*/5", text)
        self.assertNotIn("*/20", text)
        self.assertNotIn("createDispatchEvent", text)
        self.assertIn("python trends_independent_scan.py", text)

    def test_manual_pdmp_run_restores_google_trends_but_scheduled_pdmp_does_not(self):
        text = SCAN.read_text(encoding="utf-8")
        self.assertIn('types: [scan-watchdog]', text)
        self.assertNotIn("scheduled-trends-recovery", text)
        self.assertNotIn("Refresh Crowd Mood in the same scheduled/manual Trends run", text)
        self.assertNotIn('cron: "3 2 * * *"', text)
        self.assertNotIn('cron: "3 4 * * *"', text)
        self.assertNotIn('cron: "3 6 * * *"', text)
        self.assertNotIn('cron: "3 15 * * *"', text)
        self.assertIn("github.event_name == 'workflow_dispatch' && 'true' || 'false'", text)
        self.assertIn("Report Google Trends slot selection", text)
        self.assertIn("steps.trends_slot_selection.outputs.slot", text)
        self.assertIn('echo "slot=auto" >> "$GITHUB_OUTPUT"', text)
        self.assertIn("Run PDMP scan", text)
        self.assertIn("scan-watchdog", text)

    def test_watchdog_and_pdmp_data_commits_preserve_latest_trends_fields(self):
        scan = SCAN.read_text(encoding="utf-8")
        self.assertIn('("trends", "crowd_mood", "crowd_mood_seed")', scan)
        watchdog = WATCHDOG.read_text(encoding="utf-8")
        self.assertNotIn("scheduled-trends-recovery", watchdog)
        self.assertNotIn("TRENDS_SCAN", watchdog)

    def test_independent_publisher_merges_into_latest_pdmp_snapshot_without_refetch(self):
        text = INDEPENDENT.read_text(encoding="utf-8")
        self.assertIn("git show origin/main:data.json", text)
        self.assertIn('("trends", "crowd_mood", "crowd_mood_seed")', text)
        self.assertIn("no Trends refetch", text)
        self.assertIn("cancel-in-progress: false", text)

    def test_independent_script_has_no_pdmp_main_or_recovery_dispatch(self):
        script = (ROOT / "trends_independent_scan.py").read_text(encoding="utf-8")
        self.assertIn("fas.fetch_trends()", script)
        self.assertIn("crowd_mood_v2.refresh_data_file(DATA_PATH)", script)
        self.assertIn("delay_minutes > 25", script)
        self.assertIn("slot_already_attempted", script)
        self.assertIn("scheduled_recovery", script)
        self.assertNotIn('TRENDS_NO_RETRY: "1"', INDEPENDENT.read_text(encoding="utf-8"))
        self.assertNotIn("fas.main()", script)
        self.assertNotIn("createDispatchEvent", script)
        self.assertNotIn("time.sleep", script)


if __name__ == "__main__":
    unittest.main()
