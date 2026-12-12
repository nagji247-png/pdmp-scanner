import unittest

from index_oi_forward_validation import validate


class IndexOIFowardValidationTests(unittest.TestCase):
    def setUp(self):
        self.oi = {"records": [
            {"date": "2026-01-05", "index_futures": {"NIFTY": {"by_expiry": {
                "2026-01-29": {"open_interest": 100, "close": 100}
            }}}},
            {"date": "2026-01-06", "index_futures": {"NIFTY": {"by_expiry": {
                "2026-01-29": {"open_interest": 120, "close": 102}
            }}}},
            {"date": "2026-01-07", "index_futures": {"NIFTY": {"by_expiry": {
                "2026-01-29": {"open_interest": 140, "close": 104}
            }}}},
            {"date": "2026-01-08", "index_futures": {"NIFTY": {"by_expiry": {
                "2026-01-29": {"open_interest": 160, "close": 106}
            }}}},
        ]}
        self.closes = {"records": [
            {"date": "2026-01-05", "indices": {"NIFTY 50": 1000}},
            {"date": "2026-01-06", "indices": {"NIFTY 50": 1010}},
            {"date": "2026-01-07", "indices": {"NIFTY 50": 1020}},
            {"date": "2026-01-08", "indices": {"NIFTY 50": 1010}},
            {"date": "2026-01-09", "indices": {"NIFTY 50": 1000}},
        ]}

    def test_outcome_is_next_available_close_not_signal_session_return(self):
        result = validate(self.oi, self.closes, min_holdout_samples=1)
        rows = result["indices"]["NIFTY"]["observations"]
        self.assertEqual(rows[0]["signal_date"], "2026-01-06")
        self.assertEqual(rows[0]["next_session"], "2026-01-07")
        self.assertAlmostEqual(rows[0]["next_session_return_pct"], (1020 / 1010 - 1) * 100, places=4)

    def test_one_observation_per_session_avoids_expiry_pseudoreplication(self):
        self.oi["records"][1]["index_futures"]["NIFTY"]["by_expiry"]["2026-02-26"] = {
            "open_interest": 50, "close": 101
        }
        self.oi["records"][0]["index_futures"]["NIFTY"]["by_expiry"]["2026-02-26"] = {
            "open_interest": 40, "close": 100
        }
        result = validate(self.oi, self.closes, min_holdout_samples=1)
        dates = [row["signal_date"] for row in result["indices"]["NIFTY"]["observations"]]
        self.assertEqual(len(dates), len(set(dates)))

    def test_report_never_promotes_a_score(self):
        result = validate(self.oi, self.closes, min_holdout_samples=1)
        self.assertFalse(result["score_eligible"])
        self.assertFalse(result["indices"]["NIFTY"]["score_eligible"])

    def test_insufficient_holdout_is_explicit(self):
        result = validate(self.oi, self.closes, min_holdout_samples=60)
        self.assertEqual(result["indices"]["NIFTY"]["status"], "insufficient_holdout_samples")


if __name__ == "__main__":
    unittest.main()
