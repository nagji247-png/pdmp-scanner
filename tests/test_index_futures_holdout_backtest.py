import unittest
from datetime import date, timedelta

from index_futures_holdout_backtest import build_report, next_exchange_session


class IndexFuturesHoldoutTests(unittest.TestCase):
    def setUp(self):
        self.calendar = {
            "calendar_year": 2026,
            "holidays": [{"date": "2026-11-26"}],
            "special_sessions": {"2026-11-28": {"name": "Special Saturday"}},
        }

    def test_next_session_respects_holiday_and_special_session(self):
        self.assertEqual(next_exchange_session(date(2026, 11, 25), self.calendar), date(2026, 11, 27))
        self.assertEqual(next_exchange_session(date(2026, 11, 27), self.calendar), date(2026, 11, 28))

    def test_exact_expiry_matching_and_positive_oi_only(self):
        def row(symbol, expiry, oi_change, close):
            return {"symbol": symbol, "instrument_type": "FUTIDX", "expiry": expiry,
                    "open_interest": 1000, "change_in_oi": oi_change, "close": close}
        archive = {"records": [
            {"date": "2026-11-24", "contracts": [
                row("NIFTY", "2026-12-29", 100, 100),
                row("BANKNIFTY", "2026-12-29", 100, 200),
            ]},
            {"date": "2026-11-25", "contracts": [
                row("NIFTY", "2026-12-29", 100, 101),
                row("BANKNIFTY", "2026-12-29", 100, 202),
            ]},
            {"date": "2026-11-27", "contracts": [
                row("NIFTY", "2026-12-29", 100, 102),
                row("BANKNIFTY", "2026-12-29", 100, 204),
            ]},
        ]}
        report = build_report(archive, self.calendar)
        self.assertEqual(report["sample_sessions"], 1)
        self.assertEqual(report["observations"][0]["signal_date"], "2026-11-25")
        self.assertEqual(report["observations"][0]["next_session"], "2026-11-27")
        self.assertEqual(report["observations"][0]["forecast_direction"], "BULLISH")
        self.assertEqual(report["observations"][0]["actual_direction"], "BULLISH")
        self.assertFalse(report["score_eligible"])
        self.assertEqual(report["status"], "VALIDATION_PENDING")

    def test_missing_exact_expiry_next_session_is_not_substituted(self):
        def row(symbol, expiry, close):
            return {"symbol": symbol, "instrument_type": "FUTIDX", "expiry": expiry,
                    "open_interest": 1000, "change_in_oi": 100, "close": close}
        archive = {"records": [
            {"date": "2026-11-24", "contracts": [
                row("NIFTY", "2026-12-29", 100), row("BANKNIFTY", "2026-12-29", 200)]},
            {"date": "2026-11-25", "contracts": [
                row("NIFTY", "2026-12-29", 101), row("BANKNIFTY", "2026-12-29", 202)]},
            {"date": "2026-11-27", "contracts": [
                row("NIFTY", "2027-01-28", 103), row("BANKNIFTY", "2027-01-28", 206)]},
        ]}
        report = build_report(archive, self.calendar)
        self.assertEqual(report["sample_sessions"], 0)

    def test_duplicate_exact_contract_fails_closed(self):
        duplicate = {"date": "2026-11-25", "contracts": [
            {"symbol": "NIFTY", "instrument_type": "FUTIDX", "expiry": "2026-12-29",
             "open_interest": 100, "change_in_oi": 10, "close": 100},
            {"symbol": "NIFTY", "instrument_type": "FUTIDX", "expiry": "2026-12-29",
             "open_interest": 100, "change_in_oi": 10, "close": 100},
        ]}
        with self.assertRaisesRegex(ValueError, "duplicate exact FUTIDX"):
            build_report({"records": [duplicate]}, self.calendar)


if __name__ == "__main__":
    unittest.main()
