import unittest

from data_only_market_diagnostics import (
    build_atm_ce_pe_research_component,
    build_index_futures_research_component,
)


class DataOnlyMarketDiagnosticsTests(unittest.TestCase):
    def test_atm_ce_pe_score_uses_bullish_and_bearish_side_quantities(self):
        diagnostic = {
            "available": True,
            "source_date": "2026-12-30",
            "source": "NSE UDiFF",
            "matched_contracts": 20,
            "classified_contracts": 8,
            "categories": {
                "long_build_up": {"ce_oi_quantity": 200, "pe_oi_quantity": 100},
                "short_covering": {"ce_oi_quantity": 100, "pe_oi_quantity": 50},
                "short_build_up": {"ce_oi_quantity": 50, "pe_oi_quantity": 200},
                "long_unwinding": {"ce_oi_quantity": 50, "pe_oi_quantity": 50},
            },
        }
        result = build_atm_ce_pe_research_component(diagnostic)
        # Bullish = CE long/cover + PE short/unwind = 400.
        # Bearish = CE short/unwind + PE long/cover = 250.
        self.assertEqual(result["score"], 2.62)
        self.assertEqual(result["bullish_oi_quantity"], 400)
        self.assertEqual(result["bearish_oi_quantity"], 250)
        self.assertEqual(result["observations"], 8)
        self.assertEqual(result["validation_status"], "VALIDATION_PENDING")

    def test_atm_ce_pe_requires_available_classified_diagnostic(self):
        self.assertIsNone(build_atm_ce_pe_research_component({"available": False}))

    def test_index_futures_compares_same_nearest_expiry_only(self):
        archive = {"records": [
            {"date": "2026-12-29", "contracts": [
                {"symbol": "NIFTY", "instrument_type": "IDF", "expiry": "2026-12-29",
                 "open_interest": 500, "close": 101},
                {"symbol": "NIFTY", "instrument_type": "IDF", "expiry": "2027-01-25",
                 "open_interest": 1000, "close": 100},
            ]},
            {"date": "2026-12-30", "contracts": [
                {"symbol": "NIFTY", "instrument_type": "IDF", "expiry": "2027-01-25",
                 "open_interest": 1050, "close": 99},
                {"symbol": "NIFTY", "instrument_type": "IDF", "expiry": "2027-02-23",
                 "open_interest": 100, "close": 98},
            ]},
        ]}
        result = build_index_futures_research_component(
            archive, "NIFTY", "2026-12-31", expected_source_date="2026-12-30"
        )
        self.assertTrue(result["available"])
        self.assertEqual(result["expiry"], "2027-01-25")
        self.assertEqual(result["regime"], "SHORT_BUILD_UP")
        self.assertEqual(result["score"], -5.0)
        self.assertEqual(result["previous_source_date"], "2026-12-29")
        self.assertEqual(result["source_date"], "2026-12-30")

    def test_index_futures_does_not_invent_sensex_contract(self):
        archive = {"records": [
            {"date": "2026-12-29", "contracts": [
                {"symbol": "NIFTY", "instrument_type": "IDF", "expiry": "2027-01-25",
                 "open_interest": 1000, "close": 100},
            ]},
            {"date": "2026-12-30", "contracts": [
                {"symbol": "NIFTY", "instrument_type": "IDF", "expiry": "2027-01-25",
                 "open_interest": 1050, "close": 99},
            ]},
        ]}
        result = build_index_futures_research_component(
            archive, "SENSEX", "2026-12-31"
        )
        self.assertFalse(result["available"])
        self.assertIsNone(result.get("score"))


if __name__ == "__main__":
    unittest.main()
