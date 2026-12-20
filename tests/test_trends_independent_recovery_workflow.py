import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCAN = ROOT / ".github" / "workflows" / "scan.yml"
INDEPENDENT = ROOT / ".github" / "workflows" / "trends-independent-recovery.yml"
WATCHDOG = ROOT / ".github" / "workflows" / "scan-watchdog.yml"
HEARTBEAT = ROOT / ".github" / "workflows" / "external-watchdog-heartbeat.yml"


class GoogleTrendsRunsInsidePDMPWorkflowTests(unittest.TestCase):
    def test_manual_pdmp_and_cloudflare_five_slots_run_trends(self):
        text = SCAN.read_text(encoding="utf-8")

        # GitHub no longer owns the five Trends cron triggers. Cloudflare
        # sends one authenticated repository_dispatch for each existing slot.
        for cron in ("0 2 * * *", "0 4 * * *", "0 6 * * *", "0 8 * * *", "0 15 * * *"):
            self.assertNotIn(f'cron: "{cron}"', text)

        self.assertIn("types: [scan-watchdog, google-trends-slot]", text)
        self.assertIn('github.event.action == \'google-trends-slot\'', text)
        self.assertIn('EVENT_SOURCE: ${{ github.event.client_payload.source }}', text)
        self.assertIn('EVENT_SLOT: ${{ github.event.client_payload.slot }}', text)
        self.assertIn('EVENT_SOURCE" == "cloudflare-google-trends"', text)
        for slot in ("0730", "0930", "1130", "1330", "2030"):
            self.assertIn(slot, text)

        self.assertIn('if [[ "$EVENT_NAME" == "workflow_dispatch" ]]', text)
        self.assertIn('echo "enabled=true" >> "$GITHUB_OUTPUT"', text)
        self.assertIn('echo "slot=manual" >> "$GITHUB_OUTPUT"', text)
        self.assertIn("steps.trends_slot_selection.outputs.enabled", text)
        self.assertIn("steps.trends_slot_selection.outputs.slot", text)
        self.assertIn("Report Google Trends slot selection", text)
        self.assertIn("Manual PDMP + Google Trends", text)
        self.assertIn("Watchdog data refresh", text)
        self.assertIn("Scheduled Google Trends slot (Cloudflare)", text)
        self.assertIn("format('trends-{0}'", text)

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
        self.assertIn("Google Trends not requested: event=$EVENT_NAME schedule=$EVENT_SCHEDULE.", text)
        self.assertIn('types: [scan-watchdog, google-trends-slot]', text)
        self.assertIn('EVENT_TYPE" == "google-trends-slot"', text)

    def test_existing_watchdog_and_external_heartbeat_are_preserved(self):
        watchdog = WATCHDOG.read_text(encoding="utf-8")
        heartbeat = HEARTBEAT.read_text(encoding="utf-8")
        self.assertIn("scan-watchdog", SCAN.read_text(encoding="utf-8"))
        self.assertIn("schedule:", watchdog)
        self.assertIn("external-watchdog-heartbeat", heartbeat)
        self.assertIn("cloudflare-cron", heartbeat)


if __name__ == "__main__":
    unittest.main()
