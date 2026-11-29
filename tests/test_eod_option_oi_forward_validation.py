import unittest

from eod_option_oi_forward_validation import validate


def contract(expiry, side, oi):
    return {"expiry": expiry, "side": side, "strike": 100, "close": 10, "open_interest": oi}


class EODOptionOIForwardValidationTests(unittest.TestCase):
    def setUp(self):
        days = [f"2026-01-{day:02d}" for day in range(1, 9)]
        self.oi = {"records": []}
        self.closes = {"records": []}
        for i, day in enumerate(days):
            self.oi["records"].append({
                "date": day,
                "option_contracts": {"NIFTY": {"contracts": [
                    contract("2026-02-26", "CE", 100 + i),
                    contract("2026-02-26", "PE", 200 + i * 3),
                    contract("2026-01-20", "CE", 300 + i),
                    contract("2026-01-20", "PE", 600 + i * 2),
                ]}, "BANKNIFTY": {"contracts": [
                    contract("2026-02-26", "CE", 200 + i * 2),
                    contract("2026-02-26", "PE", 100 + i),
                ]}},
            })
            self.closes["records"].append({
                "date": day,
                "indices": {"Nifty 50": 10000 + i * 100, "Nifty Bank": 40000 - i * 100},
            })

    def test_next_session_holdout_and_separate_indices(self):
        report = validate(self.oi, self.closes, min_holdout_samples=1, lookback=3)
        self.assertEqual(report["indices"]["NIFTY"]["total_samples"], 5)
        self.assertEqual(report["indices"]["NIFTY"]["holdout"]["sample_count"], 2)
        self.assertEqual(report["indices"]["BANKNIFTY"]["holdout"]["sample_count"], 2)
        self.assertEqual(report["indices"]["NIFTY"]["observations"][0]["next_session"], "2026-01-04")

    def test_nearest_unexpired_expiry_selected(self):
        report = validate(self.oi, self.closes, min_holdout_samples=1, lookback=3)
        row = report["indices"]["NIFTY"]["observations"][0]
        self.assertEqual(row["expiry_dates_in_window"], ["2026-01-20"] * 3)

    def test_no_production_eligibility(self):
        report = validate(self.oi, self.closes, min_holdout_samples=1, lookback=3)
        self.assertFalse(report["score_eligible"])
        self.assertFalse(report["production_score_modified"])

    def test_duplicate_dates_rejected(self):
        self.oi["records"].append(self.oi["records"][0])
        with self.assertRaises(ValueError):
            validate(self.oi, self.closes, min_holdout_samples=1, lookback=3)


if __name__ == "__main__":
    unittest.main()
