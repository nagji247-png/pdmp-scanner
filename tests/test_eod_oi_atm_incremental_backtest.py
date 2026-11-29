import unittest

from eod_oi_atm_incremental_backtest import eod_oi_signal, _paired_exact_test, _metrics


class EodOiAtmIncrementalTests(unittest.TestCase):
    def record(self, date="2026-11-20"):
        return {
            "date": date,
            "symbols": {"NIFTY": {"by_expiry": {
                "2026-11-24": {
                    "CE": {"change_in_oi": 100, "contracts": 10},
                    "PE": {"change_in_oi": 300, "contracts": 10},
                },
                "2026-12-01": {
                    "CE": {"change_in_oi": 0, "contracts": 10},
                    "PE": {"change_in_oi": 900, "contracts": 10},
                },
            }}},
        }

    def test_uses_nearest_unexpired_expiry_only(self):
        result = eod_oi_signal(self.record(), "NIFTY")
        self.assertTrue(result["available"])
        self.assertEqual(result["expiry"], "2026-11-24")
        self.assertEqual(result["net_pe_minus_ce_change"], 200)
        self.assertEqual(result["signal"], "BULLISH")

    def test_skips_expired_expiry(self):
        row = self.record("2026-11-25")
        result = eod_oi_signal(row, "NIFTY")
        self.assertEqual(result["expiry"], "2026-12-01")
        self.assertEqual(result["signal"], "BULLISH")

    def test_exact_expiry_request_does_not_fall_forward(self):
        result = eod_oi_signal(self.record(), "NIFTY", "2026-11-25")
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "no_valid_common_nearest_expiry")

    def test_equal_ce_pe_change_is_no_call(self):
        row = self.record()
        row["symbols"]["NIFTY"]["by_expiry"]["2026-11-24"]["PE"]["change_in_oi"] = 100
        result = eod_oi_signal(row, "NIFTY")
        self.assertFalse(result["available"])
        self.assertEqual(result["reason"], "equal_ce_pe_oi_change")

    def test_missing_side_fails_closed(self):
        row = self.record()
        del row["symbols"]["NIFTY"]["by_expiry"]["2026-11-24"]["PE"]
        del row["symbols"]["NIFTY"]["by_expiry"]["2026-12-01"]["PE"]
        result = eod_oi_signal(row, "NIFTY")
        self.assertFalse(result["available"])

    def test_paired_exact_test_counts_only_discordant_correctness(self):
        rows = [
            {"actual": "UP", "left": "BULLISH", "right": "BEARISH"},
            {"actual": "DOWN", "left": "BULLISH", "right": "BEARISH"},
            {"actual": "UP", "left": "BULLISH", "right": "BULLISH"},
        ]
        result = _paired_exact_test(rows, "left", "right")
        self.assertEqual(result["left_only_correct"], 1)
        self.assertEqual(result["right_only_correct"], 1)
        self.assertEqual(result["discordant_pairs"], 2)
        self.assertEqual(result["exact_two_sided_p_value"], 1.0)

    def test_metrics_reports_coverage_and_confidence_interval(self):
        rows = [
            {"actual": "UP", "signal": "BULLISH"},
            {"actual": "DOWN", "signal": "BEARISH"},
            {"actual": "UP", "signal": None},
        ]
        result = _metrics(rows, "signal")
        self.assertEqual(result["directional_calls"], 2)
        self.assertEqual(result["correct"], 2)
        self.assertEqual(result["coverage_pct"], 66.67)
        self.assertIsNotNone(result["wilson_95_ci_pct"])


if __name__ == "__main__":
    unittest.main()
