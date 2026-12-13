import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from signal_performance import collect_signals, evaluate_pending, make_event, summarize

IST = ZoneInfo("Asia/Kolkata")


class SignalPerformanceTests(unittest.TestCase):
    def test_stock_signal_scores_only_after_next_session_close(self):
        event = make_event(
            "LATEST ACTIVITY ALERTS", "RELIANCE", "BULLISH",
            datetime(2026, 11, 24, 10, 0, tzinfo=IST).date(),
            datetime(2026, 11, 24, 10, 0, tzinfo=IST),
            price=100, source="test"
        )
        data = {
            "updated": "2026-11-25T10:00:00+05:30",
            "instruments": {"RELIANCE": {"price": 105, "price_as_of": "25/11/2026"}},
        }
        evaluate_pending([event], data, datetime(2026, 11, 25, 10, 0, tzinfo=IST))
        self.assertEqual(event["status"], "PENDING")
        data["updated"] = "2026-11-25T20:10:00+05:30"
        evaluate_pending([event], data, datetime(2026, 11, 25, 20, 10, tzinfo=IST))
        self.assertEqual(event["status"], "CORRECT")
        self.assertAlmostEqual(event["signed_return_pct"], 5.0, places=3)

    def test_bearish_return_is_direction_adjusted(self):
        event = make_event(
            "DAILY STOCK BUYING ACTIVITY", "SBIN", "BEARISH",
            datetime(2026, 11, 24, 10, 0, tzinfo=IST).date(),
            datetime(2026, 11, 24, 10, 0, tzinfo=IST),
            price=100, source="test"
        )
        data = {
            "updated": "2026-11-25T20:10:00+05:30",
            "instruments": {"SBIN": {"price": 95, "price_as_of": "25/11/2026"}},
        }
        evaluate_pending([event], data, datetime(2026, 11, 25, 20, 10, tzinfo=IST))
        self.assertEqual(event["status"], "CORRECT")
        self.assertAlmostEqual(event["signed_return_pct"], 5.0, places=3)

    def test_sector_requires_minimum_coverage(self):
        event = make_event(
            "SECTOR ACTIVITY", "BANKS", "BULLISH",
            datetime(2026, 11, 24, 10, 0, tzinfo=IST).date(),
            datetime(2026, 11, 24, 10, 0, tzinfo=IST),
            members={"A": 100, "B": 100, "C": 100, "D": 100, "E": 100},
            source="test"
        )
        data = {
            "updated": "2026-11-25T20:10:00+05:30",
            "instruments": {
                "A": {"price": 101, "price_as_of": "25/11/2026"},
                "B": {"price": 102, "price_as_of": "25/11/2026"},
            },
        }
        evaluate_pending([event], data, datetime(2026, 11, 25, 20, 10, tzinfo=IST))
        self.assertEqual(event["status"], "UNVERIFIED")

    def test_next_session_reversal_uses_opposite_extreme_score_direction(self):
        stamp = datetime(2026, 11, 25, 10, 0, tzinfo=IST)
        data = {
            "updated": stamp.isoformat(),
            "instruments": {
                "NIFTY": {"type": "index", "price": 26000, "price_as_of": "25/11/2026"}
            },
        }
        events = collect_signals(
            data, {"stocks": {}}, {},
            [{"event_time_utc": "2026-11-25T04:30:00Z", "instrument": "NIFTY", "score": 6.5}],
            {}, stamp
        )
        reversal = next(e for e in events if e["department"] == "NEXT-SESSION REVERSAL")
        self.assertEqual(reversal["direction"], "BEARISH")
        data["instruments"]["SENSEX"] = {"type": "index", "price": 84000, "price_as_of": "25/11/2026"}
        events = collect_signals(
            data, {"stocks": {}}, {},
            [{"event_time_utc": "2026-11-25T04:30:00Z", "instrument": "SENSEX", "score": -6.5}],
            {}, stamp
        )
        reversal = next(e for e in events if e["department"] == "NEXT-SESSION REVERSAL")
        self.assertEqual(reversal["direction"], "BULLISH")

    def test_historical_ledger_removes_noneligible_stocks_and_trims_sector_members(self):
        from signal_performance import filter_ledger_events

        events = [
            {"department": "DAILY STOCK BUYING ACTIVITY", "instrument": "LOWCAP"},
            {"department": "LATEST ACTIVITY ALERTS", "instrument": "LOWCAP",
             "details": {"kind": "watch"}},
            {"department": "NEXT-SESSION REVERSAL", "instrument": "LOWCAP"},
            {"department": "NEXT-SESSION REVERSAL", "instrument": "NIFTY"},
            {"department": "SECTOR ACTIVITY", "instrument": "Industrials",
             "member_prices": {"ABC": 100, "LOWCAP": 50}},
            {"department": "MARKET ACTIVITY RADAR", "instrument": "Energy",
             "member_prices": {"LOWCAP": 50}},
        ]
        filtered = filter_ledger_events(events, {"ABC", "LOWCAP"}, {"ABC"})
        self.assertEqual(
            [(event["department"], event["instrument"]) for event in filtered],
            [("NEXT-SESSION REVERSAL", "NIFTY"), ("SECTOR ACTIVITY", "Industrials")]
        )
        self.assertEqual(filtered[1]["member_prices"], {"ABC": 100})

    def test_summary_keeps_unverified_out_of_accuracy(self):
        events = [
            {"department": "MARKET ACTIVITY RADAR", "status": "CORRECT", "signed_return_pct": 2.0},
            {"department": "MARKET ACTIVITY RADAR", "status": "INCORRECT", "signed_return_pct": -1.0},
            {"department": "MARKET ACTIVITY RADAR", "status": "UNVERIFIED", "signed_return_pct": None},
        ]
        row = summarize(events)["MARKET ACTIVITY RADAR"]
        self.assertEqual(row["accuracy_pct"], 50.0)
        self.assertEqual(row["sample_size"], 2)
        self.assertEqual(row["unverified"], 1)



    def test_collect_signals_uses_only_eligible_stock_symbols(self):
        stamp = datetime(2026, 11, 25, 10, 0, tzinfo=IST)
        data = {
            "updated": stamp.isoformat(),
            "instruments": {
                "ABC": {"type": "stock", "price": 100, "change_pct": 2.5, "price_as_of": "25/11/2026"},
                "LOWCAP": {"type": "stock", "price": 100, "change_pct": -2.5, "price_as_of": "25/11/2026"},
            },
        }
        events = collect_signals(
            data, {"stocks": {"ABC": {"sector": "Industrials"}, "LOWCAP": {"sector": "Industrials"}}},
            {}, [], {}, stamp, eligible_symbols={"ABC"}
        )
        self.assertTrue(events)
        self.assertTrue(all(event["instrument"] != "LOWCAP" for event in events))
        sector_events = [event for event in events if event["department"] == "SECTOR ACTIVITY"]
        self.assertEqual(len(sector_events), 1)
        self.assertEqual(set(sector_events[0]["member_prices"]), {"ABC"})

if __name__ == "__main__":
    unittest.main()
