import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN = ROOT / ".github" / "workflows" / "scan.yml"
INDEPENDENT = ROOT / ".github" / "workflows" / "trends-independent-recovery.yml"
WATCHDOG = ROOT / ".github" / "workflows" / "scan-watchdog.yml"
HEARTBEAT = ROOT / ".github" / "workflows" / "external-watchdog-heartbeat.yml"


class GoogleTrendsRunsInsidePDMPWorkflowTests(unittest.TestCase):
    def test_manual_pdmp_and_five_scheduled_slots_run_trends(self):
        text = SCAN.read_text(encoding="utf-8")
        expected_crons = (
            "0 2 * * *",
            "0 4 * * *",
            "0 6 * * *",
            "0 8 * * *",
            "0 15 * * *",
        )
        for cron in expected_crons:
            self.assertEqual(text.count(f'cron: "{cron}"'), 1)
            self.assertIn(f'"{cron}"', text)

        # Slot identity is based on the actual workflow start in IST, not the
        # potentially misleading github.event.schedule label.
        self.assertIn("WORKFLOW_STARTED_AT: ${{ steps.workflow_start.outputs.started_at }}", text)
        self.assertIn('actual_ist="$(TZ=Asia/Kolkata date -d "$WORKFLOW_STARTED_AT" +%H%M)"', text)
        # Each GitHub cron is bound to one exact IST slot. Delayed events
        # must be rejected rather than reassigned to a later slot.
        expected_slot_cases = (
            '"0 2 * * *")  slot="0730"',
            '"0 4 * * *")  slot="0930"',
            '"0 6 * * *")  slot="1130"',
            '"0 8 * * *")  slot="1330"',
            '"0 15 * * *") slot="2030"',
        )
        for case in expected_slot_cases:
            self.assertIn(case, text)
        self.assertIn("actual_minutes < slot_start || actual_minutes >= slot_end", text)
        self.assertNotIn("slot_window", text)

        self.assertIn('if [[ "$EVENT_NAME" == "workflow_dispatch" ]]', text)
        self.assertIn('echo "enabled=true" >> "$GITHUB_OUTPUT"', text)
        self.assertIn('echo "slot=manual" >> "$GITHUB_OUTPUT"', text)
        self.assertIn("steps.trends_slot_selection.outputs.enabled", text)
        self.assertIn("steps.trends_slot_selection.outputs.slot", text)
        self.assertIn("Report Google Trends slot selection", text)
        self.assertIn("Manual PDMP + Google Trends", text)
        self.assertIn("Watchdog data refresh", text)
        self.assertIn("Scheduled PDMP scan (slot verified from actual start time)", text)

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

    def test_pdmp_is_hourly_without_archive_completion_duplicates(self):
        text = SCAN.read_text(encoding="utf-8")
        # The UTC :37 cron is the hourly IST :07 scan. Archive workflows have
        # their own frequent schedules; their completion must not launch
        # additional PDMP scans outside this cadence.
        self.assertIn('cron: "37 * * * *"', text)
        self.assertNotIn("workflow_run:", text)
        self.assertNotIn("NSE Index Option OI EOD Archive", text)
        self.assertNotIn("NSE CM Cash Bhavcopy EOD Archive", text)

    def test_regular_pdmp_refresh_does_not_run_trends(self):
        text = SCAN.read_text(encoding="utf-8")
        self.assertIn('echo "enabled=false" >> "$GITHUB_OUTPUT"', text)
        self.assertIn("Google Trends not requested: unknown cron or delayed event outside its own slot;", text)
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
