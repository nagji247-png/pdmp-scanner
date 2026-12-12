import unittest

from atm_option_window_holdout_validation import build_report


def row(day, actual, signal5="BULLISH", signal10="BEARISH"):
    return {
        "signal_date": day,
        "actual_direction": actual,
        "windows": {
            "atm_plus_minus_5": {"available": True, "signal": signal5},
            "atm_plus_minus_10": {"available": True, "signal": signal10},
        },
    }


class ATMWindowHoldoutTests(unittest.TestCase):
    def setUp(self):
        self.source = {
            "oi_archive_sessions": 81,
            "oi_archive_first_date": "2026-07-31",
            "oi_archive_last_date": "2026-11-27",
            "by_asset": {
                "NIFTY": {"observations": [
                    row("2026-01-01", "UP"), row("2026-01-02", "DOWN"),
                    row("2026-01-03", "UP"), row("2026-01-04", "DOWN"),
                    row("2026-01-05", "UP"),
                ]},
                "BANKNIFTY": {"observations": [
                    row("2026-01-01", "DOWN"), row("2026-01-02", "DOWN"),
                    row("2026-01-03", "UP"), row("2026-01-04", "UP"),
                    row("2026-01-05", "DOWN"),
                ]},
            },
        }

    def test_chronological_60_40_split(self):
        report = build_report(self.source, min_holdout_samples=1)
        result = report["by_asset"]["NIFTY"]
        self.assertEqual(result["training_observations"], 3)
        self.assertEqual(result["holdout_observations"], 2)
        self.assertEqual(result["holdout_first_date"], "2026-01-04")

    def test_both_directions_and_baseline_reported(self):
        report = build_report(self.source, min_holdout_samples=1)
        hold = report["by_asset"]["NIFTY"]["windows"]["atm_plus_minus_5"]["holdout"]
        self.assertEqual(hold["sample_count"], 2)
        self.assertEqual(hold["actual_up_samples"], 1)
        self.assertEqual(hold["actual_down_samples"], 1)
        self.assertEqual(hold["majority_direction_baseline_accuracy_pct"], 50.0)

    def test_never_eligible_and_shared_source_warning(self):
        report = build_report(self.source, min_holdout_samples=1)
        self.assertFalse(report["score_eligible"])
        self.assertIn("same underlying", report["shared_source_warning"])

    def test_insufficient_holdout_is_explicit(self):
        report = build_report(self.source, min_holdout_samples=30)
        self.assertEqual(
            report["by_asset"]["NIFTY"]["windows"]["atm_plus_minus_5"]["status"],
            "insufficient_holdout_samples",
        )

    def test_duplicate_dates_rejected(self):
        self.source["by_asset"]["NIFTY"]["observations"].append(row("2026-01-05", "UP"))
        with self.assertRaises(ValueError):
            build_report(self.source)


if __name__ == "__main__":
    unittest.main()
