from pathlib import Path
import unittest


WORKFLOW = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "refresh-daily-stock-buying-activity.yml"


class DailyStockBuyingActivityWorkflowTests(unittest.TestCase):
    def test_successful_oi_archive_catches_up_only_the_matching_cm_session(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        catchup = workflow.index("name: Catch up NSE CM Cash archive to latest successful OI session")
        freshness = workflow.index("name: Check whether the report is behind the latest OI archive")
        self.assertLess(catchup, freshness)
        section = workflow[catchup:freshness]
        self.assertIn("github.event.workflow_run.name == 'NSE Index Option OI EOD Archive'", section)
        self.assertIn("github.event_name == 'push'", section)
        self.assertIn("github.event_name == 'workflow_dispatch'", section)
        self.assertIn('target = oi_dates[-1] if oi_dates else None', section)
        self.assertIn('if not target or target in cm_dates:', section)
        self.assertIn('"nse_cm_bhavcopy_archive.py", "--date", target', section)
        self.assertIn("nse_delivery_archive.py", section)
        self.assertIn("nse_bulk_block_deals.py", section)

    def test_report_publication_still_requires_same_cash_and_oi_session(self):
        workflow = WORKFLOW.read_text(encoding="utf-8")
        self.assertIn("latest_cm_date == latest_oi_date", workflow)
        self.assertIn("report_cash_date == latest_cm_date", workflow)
        self.assertIn("report_oi_date == latest_cm_date", workflow)
        self.assertIn("Daily Stock Buying Activity is not aligned to the latest same-session NSE CM and OI archives", workflow)


if __name__ == "__main__":
    unittest.main()
