import unittest

from fetch_and_score import trends_slot_average_compatible


class TrendsSlotAverageCompatibilityTests(unittest.TestCase):
    REQUIRED = ("0915", "1100", "1300", "1900")

    def records(self, basis="now_1d_anchor_relative", timeframe="now 1-d"):
        return {
            key: {
                "status": "success",
                "basis": basis,
                "timeframe": timeframe,
            }
            for key in self.REQUIRED
        }

    def test_same_basis_and_timeframe_are_compatible(self):
        self.assertTrue(trends_slot_average_compatible(
            self.records(), self.REQUIRED
        ))

    def test_mixed_basis_is_rejected(self):
        records = self.records()
        records["1900"]["basis"] = "now_1d_related_queries"
        self.assertFalse(trends_slot_average_compatible(records, self.REQUIRED))

    def test_mixed_timeframe_is_rejected(self):
        records = self.records()
        records["1300"]["timeframe"] = "now 7-d"
        self.assertFalse(trends_slot_average_compatible(records, self.REQUIRED))

    def test_missing_basis_or_timeframe_is_rejected(self):
        records = self.records()
        records["1100"]["timeframe"] = None
        self.assertFalse(trends_slot_average_compatible(records, self.REQUIRED))

    def test_missing_or_failed_slot_is_rejected(self):
        records = self.records()
        records["1300"]["status"] = "failed"
        self.assertFalse(trends_slot_average_compatible(records, self.REQUIRED))


if __name__ == "__main__":
    unittest.main()
