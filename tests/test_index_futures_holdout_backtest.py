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

    def test_sixty_prospective_sessions_and_both_directions_can_pass_research_gate(self):
        from datetime import date, timedelta
        trading_days = []
        day = date(2026, 1, 5)
        while len(trading_days) < 62:
            if day.weekday() < 5:
                trading_days.append(day)
            day += timedelta(days=1)
        records = []
        close_by_symbol = {"NIFTY": 1000.0, "BANKNIFTY": 2000.0}
        for index, session in enumerate(trading_days):
            block = (index // 4) % 2
            daily_return = 1.0 if block == 0 else -1.0
            for symbol in close_by_symbol:
                close_by_symbol[symbol] *= 1.0 + daily_return / 100.0
            records.append({
                "date": session.isoformat(),
                "contracts": [
                    {"symbol": symbol, "instrument_type": "FUTIDX",
                     "expiry": "2027-12-30", "open_interest": 100000,
                     "change_in_oi": 500, "close": close_by_symbol[symbol]}
                    for symbol in close_by_symbol
                ],
            })
        calendar = {"calendar_year": 2026, "holidays": [], "special_sessions": {}}
        report = build_report({"records": records}, calendar)
        self.assertEqual(report["sample_sessions"], 60)
        self.assertGreaterEqual(report["bullish_samples"], 15)
        self.assertGreaterEqual(report["bearish_samples"], 15)
        self.assertEqual(report["status"], "VALIDATED")
        self.assertFalse(report["score_eligible"])
        self.assertFalse(report["production_score_changed"])

    def test_empty_archive_is_pending_and_never_score_eligible(self):
        report = build_report({"records": []}, self.calendar)
        self.assertEqual(report["status"], "VALIDATION_PENDING")
        self.assertEqual(report["sample_sessions"], 0)
        self.assertFalse(report["score_eligible"])
        self.assertFalse(report["production_score_changed"])

    def test_duplicate_exact_contract_fails_closed(self):
        duplicate = {"date": "2026-11-25", "contracts": [
            {"symbol": "NIFTY", "instrument_type": "FUTIDX", "expiry": "2026-12-29",
             "open_interest": 100, "change_in_oi": 10, "close": 100},
            {"symbol": "NIFTY", "instrument_type": "FUTIDX", "expiry": "2026-12-29",
             "open_interest": 100, "change_in_oi": 10, "close": 100},
        ]}
        with self.assertRaisesRegex(ValueError, "duplicate exact FUTIDX"):
            build_report({"records": [duplicate]}, self.calendar)

    def test_non_session_archive_date_is_rejected(self):
        archive = {"records": [{"date": "2026-11-26", "contracts": []}]}
        with self.assertRaisesRegex(ValueError, "not listed as an NSE session"):
            build_report(archive, self.calendar)

    def test_duplicate_archive_session_date_is_rejected(self):
        record = {"date": "2026-11-25", "contracts": []}
        archive = {"records": [record, record]}
        with self.assertRaisesRegex(ValueError, "duplicate NSE archive session date"):
            build_report(archive, self.calendar)

    def test_invalid_archive_session_record_is_rejected(self):
        archive = {"records": ["2026-11-25"]}
        with self.assertRaisesRegex(ValueError, "must be an object"):
            build_report(archive, self.calendar)


if __name__ == "__main__":
    unittest.main()
