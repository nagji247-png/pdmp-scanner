import datetime as dt
import tempfile
import unittest
from pathlib import Path

from run_three_index_cash_basket import IST, append_diagnostic, latest_completed_session_date, load_json


class ThreeIndexDiagnosticArchiveTests(unittest.TestCase):
    def test_current_day_is_not_selected_before_eod_publication(self):
        before_eod = dt.datetime(2026, 11, 17, 19, 59, tzinfo=IST)
        at_eod = dt.datetime(2026, 11, 17, 20, 0, tzinfo=IST)
        self.assertEqual(latest_completed_session_date(before_eod), dt.date(2026, 11, 16))
        self.assertEqual(latest_completed_session_date(at_eod), dt.date(2026, 11, 17))

    def test_appends_dated_diagnostic_without_score_eligibility(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagnostics.json"
            result = {
                "date": "2026-11-09",
                "status": "withheld_incomplete",
                "indices": {},
                "all_three_complete": False,
                "score_eligible": False,
                "research_only": True,
            }
            self.assertTrue(append_diagnostic(path, result))
            saved = load_json(path, {})
            self.assertEqual(len(saved["records"]), 1)
            self.assertFalse(saved["score_eligible"])
            self.assertFalse(saved["records"][0]["all_three_complete"])

    def test_idempotent_same_date_record_is_not_duplicated(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagnostics.json"
            result = {"date": "2026-11-09", "status": "withheld_incomplete"}
            self.assertTrue(append_diagnostic(path, result))
            self.assertFalse(append_diagnostic(path, result))
            self.assertEqual(len(load_json(path, {})["records"]), 1)

    def test_same_completeness_retry_does_not_replace_existing_record(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagnostics.json"
            original = {"date": "2026-11-09", "status": "withheld_incomplete",
                        "reason": "first attempt"}
            append_diagnostic(path, original)
            retry = {"date": "2026-11-09", "status": "withheld_incomplete",
                     "reason": "retry"}
            self.assertFalse(append_diagnostic(path, retry))
            self.assertEqual(load_json(path, {})["records"][0]["reason"], "first attempt")

    def test_incomplete_same_day_record_can_be_upgraded_after_exchange_archive_arrives(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagnostics.json"
            withheld = {
                "date": "2026-11-09",
                "status": "withheld_incomplete",
                "all_three_complete": False,
                "indices": {
                    "NIFTY": {"status": "withheld_unverified", "matched": 0},
                    "SENSEX": {"status": "withheld_unverified", "matched": 0},
                    "BANKNIFTY": {"status": "withheld_unverified", "matched": 0},
                },
            }
            complete = {
                "date": "2026-11-09",
                "status": "complete_diagnostic",
                "all_three_complete": True,
                "indices": {
                    "NIFTY": {"status": "complete_diagnostic", "score": 2.0, "matched": 50},
                    "SENSEX": {"status": "complete_diagnostic", "score": 1.0, "matched": 30},
                    "BANKNIFTY": {"status": "complete_diagnostic", "score": -1.0, "matched": 14},
                },
            }
            self.assertTrue(append_diagnostic(path, withheld))
            self.assertTrue(append_diagnostic(path, complete))
            saved = load_json(path, {})
            self.assertEqual(len(saved["records"]), 1)
            self.assertTrue(saved["records"][0]["all_three_complete"])
            self.assertFalse(saved["score_eligible"])
            self.assertFalse(append_diagnostic(path, complete))

    def test_same_quality_retry_refreshes_update_time_without_changing_verified_values(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagnostics.json"
            original = {
                "date": "2026-11-09",
                "status": "complete_diagnostic",
                "diagnostic_updated_at_utc": "2026-11-09T15:00:00Z",
                "indices": {
                    "NIFTY": {"matched": 50, "score": 2.0},
                    "SENSEX": {"matched": 30, "score": 1.0},
                    "BANKNIFTY": {"matched": 14, "score": -1.0},
                },
            }
            append_diagnostic(path, original)
            retry = {
                **original,
                "diagnostic_updated_at_utc": "2026-11-10T15:00:00Z",
                "indices": {
                    "NIFTY": {"matched": 0, "score": None},
                    "SENSEX": {"matched": 0, "score": None},
                    "BANKNIFTY": {"matched": 0, "score": None},
                },
            }
            self.assertTrue(append_diagnostic(path, retry))
            saved = load_json(path, {})["records"][0]
            self.assertEqual(saved["diagnostic_updated_at_utc"], "2026-11-10T15:00:00Z")
            self.assertEqual(saved["indices"], original["indices"])
            self.assertEqual(len(load_json(path, {})["records"]), 1)

    def test_same_day_cash_basket_record_cannot_be_downgraded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "diagnostics.json"
            complete = {
                "date": "2026-11-09",
                "status": "complete_diagnostic",
                "all_three_complete": True,
                "indices": {
                    "NIFTY": {"status": "complete_diagnostic"},
                    "SENSEX": {"status": "complete_diagnostic"},
                    "BANKNIFTY": {"status": "complete_diagnostic"},
                },
            }
            withheld = {
                "date": "2026-11-09",
                "status": "withheld_incomplete",
                "all_three_complete": False,
                "indices": {
                    "NIFTY": {"status": "withheld_unverified"},
                    "SENSEX": {"status": "withheld_unverified"},
                    "BANKNIFTY": {"status": "withheld_unverified"},
                },
            }
            self.assertTrue(append_diagnostic(path, complete))
            self.assertFalse(append_diagnostic(path, withheld))
            self.assertTrue(load_json(path, {})["records"][0]["all_three_complete"])


    def test_future_requested_date_compares_iso_string_to_date_safely(self):
        from run_three_index_cash_basket import is_after_latest_completed_session
        latest = dt.date(2026, 11, 27)
        self.assertTrue(is_after_latest_completed_session("2026-11-30", latest))
        self.assertFalse(is_after_latest_completed_session("2026-11-27", latest))
        self.assertFalse(is_after_latest_completed_session("bad-date", latest))



if __name__ == "__main__":
    unittest.main()
