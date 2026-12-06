import pathlib
import re
import unittest


class WorkflowTrendsEventGateTests(unittest.TestCase):
    def test_trends_requests_are_limited_to_manual_and_four_schedule_slots(self):
        workflow = pathlib.Path(".github/workflows/scan.yml").read_text(encoding="utf-8")
        scan_values = re.findall(r"^\s*TRENDS_SCAN:\s*(.+)$", workflow, re.MULTILINE)
        slot_values = re.findall(r"^\s*TRENDS_SLOT:\s*(.+)$", workflow, re.MULTILINE)

        self.assertEqual(len(scan_values), 2)
        self.assertEqual(len(slot_values), 2)
        for expression in scan_values:
            self.assertIn("github.event_name == 'workflow_dispatch'", expression)
            self.assertIn("github.event_name == 'schedule'", expression)
            self.assertNotIn("repository_dispatch", expression)
            self.assertNotIn("workflow_run", expression)
            self.assertNotIn("push", expression)
            self.assertNotIn("pull_request", expression)

        for expression in slot_values:
            self.assertNotIn("repository_dispatch", expression)
            self.assertIn("'0915'", expression)
            self.assertIn("'1100'", expression)
            self.assertIn("'1300'", expression)
            self.assertIn("'1900'", expression)

    def test_non_trends_repository_dispatch_trigger_is_preserved(self):
        workflow = pathlib.Path(".github/workflows/scan.yml").read_text(encoding="utf-8")
        self.assertIn("repository_dispatch:", workflow)
        self.assertIn("types: [scan-watchdog, trends-slot-recovery]", workflow)


if __name__ == "__main__":
    unittest.main()
