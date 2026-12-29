import unittest

from eod_oi_atm_incremental_value import _metrics, _direction, _normalize_atm_signal


class IncrementalValueTests(unittest.TestCase):
    def test_metrics_report_accuracy_and_class_balance(self):
        rows = [
            {"actual": "UP", "sig": "UP"},
            {"actual": "UP", "sig": "DOWN"},
            {"actual": "DOWN", "sig": "DOWN"},
            {"actual": "DOWN", "sig": "DOWN"},
        ]
        result = _metrics(rows, "sig")
        self.assertEqual(result["samples"], 4)
        self.assertEqual(result["correct"], 3)
        self.assertEqual(result["accuracy_pct"], 75.0)
        self.assertEqual(result["balanced_accuracy_pct"], 75.0)

    def test_abstentions_are_not_counted_as_correct(self):
        rows = [{"actual": "UP", "sig": None}, {"actual": "DOWN", "sig": "DOWN"}]
        self.assertEqual(_metrics(rows, "sig")["samples"], 1)

    def test_atm_signal_vocabulary_maps_to_common_direction(self):
        self.assertEqual(_normalize_atm_signal("BULLISH"), "UP")
        self.assertEqual(_normalize_atm_signal("BEARISH"), "DOWN")
        self.assertIsNone(_normalize_atm_signal("NEUTRAL"))
        self.assertIsNone(_normalize_atm_signal(None))

    def test_flat_outcome_is_excluded(self):
        self.assertEqual(_direction(0), "FLAT")
        self.assertEqual(_metrics([{"actual": "FLAT", "sig": "UP"}], "sig")["samples"], 0)


if __name__ == "__main__":
    unittest.main()
