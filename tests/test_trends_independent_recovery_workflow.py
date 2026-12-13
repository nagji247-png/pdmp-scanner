import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN = ROOT / ".github" / "workflows" / "scan.yml"
INDEPENDENT = ROOT / ".github" / "workflows" / "trends-independent-recovery.yml"
WATCHDOG = ROOT / ".github" / "workflows" / "scan-watchdog.yml"
HEARTBEAT = ROOT / ".github" / "workflows" / "external-watchdog-heartbeat.yml"


class GoogleTrendsRunsInsidePDMPWorkflowTests(unittest.TestCase):
    def test_manual_pdmp_and_five_scheduled_slots_run_trends(self):
        text = SCAN.read_text(encoding="utf-8")
        expected = {
            "0 2 * * *": "0730",
            "0 4 * * *": "0930",
            "0 6 * * *": "1130",
            "0 8 * * *": "1330",
            "0 15 * * *": "2030",
        }
        for cron, slot in expected.items():
            self.assertEqual(text.count(f'cron: "{cron}"'), 1)
            self.assertIn(f'"{cron}") slot="{slot}"', text)
        self.assertIn('if [[ "$EVENT_NAME" == "workflow_dispatch" ]]', text)
        self.assertIn('echo "enabled=true" >> "$GITHUB_OUTPUT"', text)
        self.assertIn('echo "slot=manual" >> "$GITHUB_OUTPUT"', text)
        self.assertIn("steps.trends_slot_selection.outputs.enabled", text)
        self.assertIn("steps.trends_slot_selection.outputs.slot", text)
        self.assertIn("Report Google Trends slot selection", text)
        self.assertIn("Manual PDMP + Google Trends", text)
        self.assertIn("Watchdog data refresh", text)
        self.assertIn("Google Trends 13:30 IST", text)

    def test_no_extra_recovery_triggers_or_separate_trends_workflow(self):
        text = SCAN.read_text(encoding="utf-8")
        self.assertFalse(INDEPENDENT.exists())
        self.assertNotIn('cron: "10 2 * * *"', text)
        self.assertNotIn('cron: "10 4 * * *"', text)
        self.assertNotIn('cron: "10 6 * * *"', text)
        self.assertNotIn('cron: "10 8 * * *"', text)
        self.assertNotIn('cron: "10 15 * * *"', text)
        self.assertNotIn("scheduled-recovery", text.lower())
        self.assertNotIn("trends-independent-recovery.yml", text)

    def test_regular_pdmp_refresh_does_not_run_trends(self):
        text = SCAN.read_text(encoding="utf-8")
        self.assertIn('echo "enabled=false" >> "$GITHUB_OUTPUT"', text)
        self.assertIn("Regular PDMP refresh: Google Trends scan not requested.", text)
        self.assertIn('types: [scan-watchdog]', text)

    def test_existing_watchdog_and_external_heartbeat_are_preserved(self):
        watchdog = WATCHDOG.read_text(encoding="utf-8")
        heartbeat = HEARTBEAT.read_text(encoding="utf-8")
        self.assertIn("scan-watchdog", SCAN.read_text(encoding="utf-8"))
        self.assertIn("schedule:", watchdog)
        self.assertIn("external-watchdog-heartbeat", heartbeat)
        self.assertIn("cloudflare-cron", heartbeat)


if __name__ == "__main__":
    unittest.main()
