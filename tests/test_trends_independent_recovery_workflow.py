import pathlib
import unittest


WORKFLOW = pathlib.Path(__file__).resolve().parents[1] / ".github" / "workflows" / "trends-independent-recovery.yml"


class IndependentTrendsRecoveryWorkflowTests(unittest.TestCase):
    def test_backup_checks_run_after_all_five_ist_slots(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('- cron: "5,15,30,40 2,4,6,8,15 * * *"', text)

    def test_recovery_is_dispatch_only_and_does_not_call_google_directly(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn('event_type": "trends-slot-recovery"', text)
        self.assertIn("raw.githubusercontent.com", text)
        self.assertNotIn("trends.google.com", text)
        self.assertNotIn("pytrends", text)

    def test_duplicate_and_invalid_recovery_is_guarded(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("if valid_success(record):", text)
        self.assertIn("if active:", text)
        self.assertIn("len(recent_recoveries) >= 3", text)
        self.assertIn("8 * 60", text)

    def test_only_allowlisted_slots_can_be_recovered(self):
        text = WORKFLOW.read_text(encoding="utf-8")
        for slot in ('"0730"', '"0930"', '"1130"', '"1330"', '"2030"'):
            self.assertIn(slot, text)
        self.assertNotIn('"1500"', text)


if __name__ == "__main__":
    unittest.main()
