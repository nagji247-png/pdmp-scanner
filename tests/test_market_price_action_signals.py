import unittest
from datetime import datetime, timedelta, timezone

from market_price_action_signals import build_price_action_signals, validate_archive


NOW = datetime(2026, 12, 25, 12, 0, tzinfo=timezone.utc)


def candle(minute, o, h, low, close):
    stamp = NOW - timedelta(minutes=5 * (15 - minute))
    return {"time": stamp.isoformat().replace("+00:00", "Z"),
            "open": o, "high": h, "low": low, "close": close}


def archive(rows):
    return {"status": "ok", "symbol": "^NSEI", "interval": "5m",
            "fetched_at": NOW.isoformat().replace("+00:00", "Z"),
            "last_candle_at": rows[-1]["time"], "candles": rows}


class PriceActionSignalTests(unittest.TestCase):
    def test_false_breakout_rejection(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        rows[-1] = candle(13, 100, 103, 99.5, 100.5)
        result = build_price_action_signals(archive(rows), now=NOW)
        self.assertIn("FALSE_BREAKOUT", [x["name"] for x in result["signals"]])
        self.assertEqual(result["status"], "OK")

    def test_rolling_lookback_does_not_cross_trading_sessions(self):
        rows = []
        start = datetime(2026, 12, 24, 8, 0, tzinfo=timezone.utc)
        for i in range(12):
            stamp = start + timedelta(minutes=5 * i)
            rows.append({"time": stamp.isoformat().replace("+00:00", "Z"),
                         "open": 100, "high": 101, "low": 99, "close": 100})
        # New IST session: only two bars exist. Prior-day range must not qualify.
        for i, values in enumerate(((100, 103, 99.5, 100.5), (100.5, 103, 99, 100))):
            stamp = datetime(2026, 12, 25, 3, 45 + 5 * i, tzinfo=timezone.utc)
            o, h, low, close = values
            rows.append({"time": stamp.isoformat().replace("+00:00", "Z"),
                         "open": o, "high": h, "low": low, "close": close})
        result = build_price_action_signals(archive(rows), now=NOW)
        self.assertEqual(result["status"], "OK")
        self.assertNotIn("FALSE_BREAKOUT", [x["name"] for x in result["signals"]])

    def test_breakout_retest_requires_close_back_outward(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        rows[-1] = candle(13, 101, 103, 100.5, 102.5)
        rows.append(candle(14, 102.5, 103, 101, 102))
        # retest sequence within tolerance and closing above the breakout level
        result = build_price_action_signals(archive(rows), now=NOW)
        self.assertIn("BREAKOUT_RETEST", [x["name"] for x in result["signals"]])

    def test_touch_without_rejection_is_not_previous_day_signal(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        rows[-1] = candle(13, 100, 102, 99.5, 100)
        refs = {"previous_day": {"high": 102, "for_session_date": "2026-12-25"}}
        result = build_price_action_signals(archive(rows), references=refs, now=NOW)
        self.assertNotIn("PREVIOUS_DAY_REJECTION", [x["name"] for x in result["signals"]])

    def test_verified_previous_day_high_rejection_is_bearish(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        rows[-1] = candle(13, 102.3, 102.5, 100.5, 101.5)
        session = rows[-1]["time"][:10]
        refs = {"previous_day": {"high": 102, "for_session_date": session}}
        result = build_price_action_signals(archive(rows), references=refs, now=NOW)
        signals = [x for x in result["signals"] if x["name"] == "PREVIOUS_DAY_REJECTION"]
        self.assertTrue(signals)
        self.assertEqual(signals[0]["direction"], "BEARISH")

    def test_previous_day_high_breakout_is_not_rejection(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        rows[-1] = candle(13, 101, 102.5, 100.5, 102.2)
        session = rows[-1]["time"][:10]
        refs = {"previous_day": {"high": 102, "for_session_date": session}}
        result = build_price_action_signals(archive(rows), references=refs, now=NOW)
        self.assertNotIn("PREVIOUS_DAY_REJECTION", [x["name"] for x in result["signals"]])

    def test_verified_previous_day_low_rejection_is_bullish(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        rows[-1] = candle(13, 99.5, 100.5, 98.5, 100.2)
        session = rows[-1]["time"][:10]
        refs = {"previous_day": {"low": 99, "for_session_date": session}}
        result = build_price_action_signals(archive(rows), references=refs, now=NOW)
        signals = [x for x in result["signals"] if x["name"] == "PREVIOUS_DAY_REJECTION"]
        self.assertTrue(signals)
        self.assertEqual(signals[0]["direction"], "BULLISH")

    def test_stale_archive_rejected(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        old = dict(archive(rows), fetched_at=(NOW - timedelta(hours=3)).isoformat())
        checked, errors = validate_archive(old, now=NOW)
        self.assertEqual(checked, [])
        self.assertIn("archive_stale_or_future", errors)

    def test_duplicate_timestamp_rejected(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        rows[-1] = dict(rows[-2])
        checked, errors = validate_archive(archive(rows), now=NOW)
        self.assertEqual(checked, [])
        self.assertIn("timestamps_not_strictly_increasing", errors)

    def test_malformed_ohlc_rejected(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        rows[-1]["high"] = 98
        checked, errors = validate_archive(archive(rows), now=NOW)
        self.assertEqual(checked, [])
        self.assertIn("ohlc_relationship_invalid", errors)

    def test_wrong_symbol_rejected(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        bad = archive(rows)
        bad["symbol"] = "^BSESN"
        self.assertEqual(build_price_action_signals(bad, now=NOW)["status"], "INSUFFICIENT_DATA")

    def test_missing_reference_does_not_infer_previous_day_levels(self):
        rows = [candle(i, 100, 101, 99, 100) for i in range(14)]
        result = build_price_action_signals(archive(rows), now=NOW)
        self.assertNotIn("PREVIOUS_DAY_REJECTION", [x["name"] for x in result["signals"]])
        self.assertNotIn("PIVOT_REVERSAL", [x["name"] for x in result["signals"]])

    def test_reference_without_target_session_date_is_ignored(self):
        rows = [candle(i, 101, 102.5, 100.5, 102.2) for i in range(14)]
        refs = {
            "previous_day": {"high": 102},
            "pivots": [{"label": "R1", "level": 102}],
        }
        result = build_price_action_signals(archive(rows), references=refs, now=NOW)
        names = [x["name"] for x in result["signals"]]
        self.assertNotIn("PREVIOUS_DAY_REJECTION", names)
        self.assertNotIn("PIVOT_REVERSAL", names)

    def test_gap_trap_requires_actual_first_three_opening_candles(self):
        rows = []
        start = datetime(2026, 12, 25, 9, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
        for i in range(14):
            stamp = start + timedelta(minutes=5 * i)
            rows.append({"time": stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                         "open": 100.5, "high": 102, "low": 99, "close": 99.5})
        refs = {"gap": {"previous_close": 100, "session_open": 101,
                        "session_date": "2026-12-25"}}
        result = build_price_action_signals(archive(rows), references=refs, now=NOW)
        self.assertNotIn("GAP_TRAP", [x["name"] for x in result["signals"]])

    def test_gap_trap_uses_verified_first_three_opening_candles(self):
        rows = []
        start = datetime(2026, 12, 25, 9, 15, tzinfo=timezone(timedelta(hours=5, minutes=30)))
        for i in range(14):
            stamp = start + timedelta(minutes=5 * i)
            close = 99.5 if i == 2 else 100.5
            rows.append({"time": stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
                         "open": 100.5, "high": 102, "low": 99, "close": close})
        refs = {"gap": {"previous_close": 100, "session_open": 101,
                        "session_date": "2026-12-25"}}
        result = build_price_action_signals(archive(rows), references=refs, now=NOW)
        self.assertIn("GAP_TRAP", [x["name"] for x in result["signals"]])


if __name__ == "__main__":
    unittest.main()
