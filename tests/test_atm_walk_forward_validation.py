import unittest
from atm_walk_forward_validation import evaluate


def make_report(rows):
    observations = []
    for day, signal, actual in rows:
        observations.append({"signal_date": day, "next_session_date": day,
            "actual_direction": actual,
            "windows": {"atm_plus_minus_5": {"available": True, "signal": signal},
                        "atm_plus_minus_10": {"available": True, "signal": signal}}})
    return {"by_asset": {"NIFTY": {"observations": observations},
                          "BANKNIFTY": {"observations": observations}}}


class WalkForwardTests(unittest.TestCase):
    def test_cutoff_rows_are_warmup_only_and_first_forward_uses_prior_history(self):
        rows = [(f"2026-11-{i:02d}", "BULLISH", "UP") for i in range(1, 22)]
        rows += [("2026-11-28", "BEARISH", "UP")]
        result = evaluate(make_report(rows), "2026-11-27", 20)
        group = result["by_asset"]["NIFTY"]["atm_plus_minus_5"]
        self.assertEqual(group["forward_observations_after_warmup"], 1)
        self.assertEqual(group["rows"][0]["policy"], "CROWD_FOLLOW")
        self.assertEqual(group["rows"][0]["selected_correct"], 0)

    def test_forward_rows_accumulate_when_cutoff_history_is_shorter_than_lookback(self):
        rows = [(f"2026-11-{i:02d}", "BULLISH", "UP") for i in range(1, 6)]
        rows += [(f"2026-12-{i:02d}", "BULLISH", "UP") for i in range(1, 16)]
        rows += [("2026-12-16", "BEARISH", "UP")]
        result = evaluate(make_report(rows), "2026-11-27", 20)
        group = result["by_asset"]["NIFTY"]["atm_plus_minus_5"]
        self.assertEqual(group["forward_observations_after_warmup"], 1)
        self.assertEqual(group["rows"][0]["signal_date"], "2026-12-16")
        self.assertEqual(group["rows"][0]["prior20_follow_hits"], 20)
        self.assertEqual(group["rows"][0]["policy"], "CROWD_FOLLOW")

    def test_tie_abstains_and_is_not_counted_as_selected_trade(self):
        rows = [(f"2026-11-{i:02d}", "BULLISH", "UP" if i % 2 else "DOWN") for i in range(1, 21)]
        rows += [("2026-11-28", "BULLISH", "UP")]
        result = evaluate(make_report(rows), "2026-11-27", 20)
        group = result["by_asset"]["NIFTY"]["atm_plus_minus_5"]
        self.assertEqual(group["rows"][0]["policy"], "ABSTAIN_TIE")
        self.assertEqual(group["acted_observations"], 0)
        self.assertEqual(group["abstentions"], 1)

    def test_no_forward_dates_means_zero_not_relabelled_historical_results(self):
        rows = [(f"2026-11-{i:02d}", "BULLISH", "UP") for i in range(1, 27)]
        result = evaluate(make_report(rows), "2026-11-27", 20)
        group = result["by_asset"]["NIFTY"]["atm_plus_minus_5"]
        self.assertEqual(group["forward_observations_after_warmup"], 0)
        self.assertIsNone(group["selected_policy"]["accuracy_pct"])

    def test_requires_positive_lookback(self):
        with self.assertRaises(ValueError):
            evaluate(make_report([]), lookback=0)


if __name__ == "__main__":
    unittest.main()
