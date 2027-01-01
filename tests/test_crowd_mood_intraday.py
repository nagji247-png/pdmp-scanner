import unittest
from crowd_mood_intraday import classify_mood, update_archive


class CrowdMoodArchiveTests(unittest.TestCase):
    def test_extreme_directional_share(self):
        mood, share = classify_mood({"ok": True, "stale": False, "today_basis": "now_1d",
            "bull_score_pct": 18, "bear_score_pct": 2, "neutral_score_pct": 80})
        self.assertEqual((mood, share), ("EXTREME_BULLISH", 90.0))

    def test_stale_and_seven_day_data_are_excluded(self):
        for stale, basis in ((True, "now_1d"), (False, "now_7d")):
            self.assertEqual(classify_mood({"ok": True, "stale": stale, "today_basis": basis,
                "bull_score_pct": 90, "bear_score_pct": 10, "neutral_score_pct": 0}), (None, None))

    def test_one_daily_event_despite_repeated_scans(self):
        row = {"updated": "2026-11-12T04:00:00Z", "trends": {"ok": True, "stale": False,
            "today_basis": "now_1d", "source_data_time": "2026-11-12T03:55:00Z",
            "bull_score_pct": 80, "bear_score_pct": 10, "neutral_score_pct": 10}, "instruments": {}}
        archive = update_archive({}, row)
        archive = update_archive(archive, dict(row, updated="2026-11-12T04:30:00Z"))
        self.assertEqual(len(archive["events"]), 1)
        self.assertEqual(len(archive["price_snapshots"]), 6)

    def test_legacy_daily_event_is_backfilled_but_not_intraday_eligible(self):
        row = {"updated": "2026-11-12T04:00:00Z", "trends": {}, "instruments": {},
            "crowd_stats": {"events": [{"date": "2026-11-11", "direction": "bull",
                "crowd_pct": 76.2, "next_change": None, "outcome": None}]}}
        archive = update_archive({}, row)
        event = archive["events"][0]
        self.assertEqual(event["market_date"], "2026-11-11")
        self.assertEqual(event["mood"], "EXTREME_BULLISH")
        self.assertEqual(event["mood_source"], "legacy_crowd_stats")
        self.assertFalse(event["intraday_event_eligible"])
        self.assertIsNone(event["trends_source_timestamp_utc"])

    def test_quote_market_date_is_not_scan_date(self):
        row = {"updated": "2026-11-12T04:00:00Z", "trends": {}, "instruments": {
            "NIFTY": {"price": 25255.05, "price_as_of": "11/11/2026",
                "price_time": "03:30 PM IST", "price_source": "NSE India · पिछला बंद भाव"}}}
        archive = update_archive({}, row)
        nifty = next(x for x in archive["price_snapshots"] if x["index"] == "NIFTY")
        self.assertEqual(nifty["market_date"], "2026-11-11")
        self.assertEqual(nifty["scan_market_date"], "2026-11-12")
        self.assertEqual(nifty["quote_kind"], "closing")
        self.assertFalse(nifty["intraday_eligible"])

    def test_last_close_is_not_intraday_quote(self):
        row = {"updated": "2026-11-12T04:00:00Z", "trends": {}, "instruments": {
            "NIFTY": {"price": 25000, "price_as_of": "2026-11-12", "price_time": "09:30",
                      "price_source": "Yahoo Finance · LAST CLOSING PRICE"}}}
        archive = update_archive({}, row)
        nifty = next(x for x in archive["price_snapshots"] if x["index"] == "NIFTY")
        self.assertFalse(nifty["intraday_eligible"])


    def test_all_fresh_classes_are_archived_without_extra_rows_for_same_source(self):
        base = {"updated": "2026-11-12T04:00:00Z", "instruments": {}}
        cases = [
            (20, 80, 0, "EXTREME_BEARISH"),
            (50, 50, 0, "NON_EXTREME"),
            (80, 20, 0, "EXTREME_BULLISH"),
        ]
        for i, (bull, bear, neutral, expected) in enumerate(cases):
            row = dict(base, updated=f"2026-11-12T0{4+i}:01:00Z", trends={"ok": True, "stale": False, "today_basis": "now_1d",
                "source_data_time": f"2026-11-12T0{4+i}:00:00Z",
                "bull_score_pct": bull, "bear_score_pct": bear, "neutral_score_pct": neutral})
            archive = update_archive({}, row)
            readings = archive["trend_readings"]
            self.assertEqual(len(readings), 1)
            self.assertEqual(readings[0]["mood"], expected)
            self.assertTrue(readings[0]["research_only"])
            self.assertEqual(archive["schema_version"], 2)

    def test_distinct_source_timestamps_are_retained_and_same_source_is_deduplicated(self):
        row = {"updated": "2026-11-12T04:00:00Z", "trends": {"ok": True, "stale": False,
            "today_basis": "now_1d", "source_data_time": "2026-11-12T03:55:00Z",
            "bull_score_pct": 50, "bear_score_pct": 50, "neutral_score_pct": 0}, "instruments": {}}
        archive = update_archive({}, row)
        archive = update_archive(archive, dict(row, updated="2026-11-12T04:15:00Z"))
        later = dict(row, updated="2026-11-12T04:30:00Z",
            trends=dict(row["trends"], source_data_time="2026-11-12T04:25:00Z"))
        archive = update_archive(archive, later)
        self.assertEqual(len(archive["trend_readings"]), 2)
        self.assertEqual([x["mood"] for x in archive["trend_readings"]], ["NON_EXTREME", "NON_EXTREME"])

    def test_invalid_trends_are_not_misclassified_as_non_extreme(self):
        invalid = [
            {"ok": False, "stale": False, "today_basis": "now_1d",
             "bull_score_pct": 50, "bear_score_pct": 50, "neutral_score_pct": 0},
            {"ok": True, "stale": True, "today_basis": "now_1d",
             "bull_score_pct": 50, "bear_score_pct": 50, "neutral_score_pct": 0},
            {"ok": True, "stale": False, "today_basis": "now_7d",
             "bull_score_pct": 50, "bear_score_pct": 50, "neutral_score_pct": 0},
        ]
        for trends in invalid:
            row = {"updated": "2026-11-12T04:00:00Z",
                "trends": dict(trends, source_data_time="2026-11-12T03:55:00Z"), "instruments": {}}
            self.assertEqual(update_archive({}, row).get("trend_readings", []), [])


    def test_future_trends_source_timestamp_is_not_archived(self):
        row = {"updated": "2026-11-12T04:00:00Z", "trends": {"ok": True, "stale": False,
            "today_basis": "now_1d", "source_data_time": "2026-11-12T04:05:00Z",
            "bull_score_pct": 80, "bear_score_pct": 20, "neutral_score_pct": 0}, "instruments": {}}
        archive = update_archive({}, row)
        self.assertEqual(archive.get("trend_readings", []), [])
        self.assertEqual(archive.get("events", []), [])



    def test_alignment_accepts_only_bars_after_source_and_reports_horizons(self):
        from crowd_mood_intraday import validate_trend_bar_alignment
        reading = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-12T03:50:00Z"}
        bars = [
            {"index": "NIFTY", "start": "2026-11-12T03:45:00Z", "end": "2026-11-12T04:15:00Z"},
            {"index": "NIFTY", "start": "2026-11-12T04:15:00Z", "end": "2026-11-12T04:45:00Z"},
            {"index": "NIFTY", "start": "2026-11-12T04:45:00Z", "end": "2026-11-12T05:15:00Z"},
            {"index": "NIFTY", "start": "2026-11-12T05:15:00Z", "end": "2026-11-12T05:45:00Z"},
            {"index": "NIFTY", "start": "2026-11-12T05:45:00Z", "end": "2026-11-12T06:15:00Z"},
        ]
        result = validate_trend_bar_alignment(reading, bars)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["reason"], "eligible")
        self.assertEqual(result["delay_minutes"], 25)
        self.assertEqual(result["horizon_coverage"], {"30": True, "60": True, "120": True, "240": False})

    def test_alignment_rejects_after_hours_source_and_market_date_mismatch(self):
        from crowd_mood_intraday import validate_trend_bar_alignment
        bars = [{"index": "NIFTY", "start": "2026-11-12T03:45:00Z", "end": "2026-11-12T04:15:00Z"}]
        after_hours = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-12T10:05:00Z"}
        mismatch = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-11T04:00:00Z"}
        self.assertEqual(validate_trend_bar_alignment(after_hours, bars)["reason"], "source_outside_session")
        self.assertEqual(validate_trend_bar_alignment(mismatch, bars)["reason"], "market_date_mismatch")

    def test_alignment_rejects_reading_before_first_bar_and_irregular_cadence(self):
        from crowd_mood_intraday import validate_trend_bar_alignment
        reading = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-12T03:45:00Z"}
        delayed = [{"index": "NIFTY", "start": "2026-11-12T04:30:00Z", "end": "2026-11-12T05:00:00Z"}]
        irregular = [
            {"index": "NIFTY", "start": "2026-11-12T03:45:00Z", "end": "2026-11-12T04:15:00Z"},
            {"index": "NIFTY", "start": "2026-11-12T04:30:00Z", "end": "2026-11-12T05:00:00Z"},
        ]
        self.assertEqual(validate_trend_bar_alignment(reading, delayed)["reason"], "first_bar_delay_exceeded")
        self.assertEqual(validate_trend_bar_alignment(reading, irregular)["reason"], "irregular_cadence")

    def test_alignment_rejects_non_30_minute_bar_duration(self):
        from crowd_mood_intraday import validate_trend_bar_alignment
        reading = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-12T03:45:00Z"}
        bars = [{"index": "NIFTY", "start": "2026-11-12T03:45:00Z", "end": "2026-11-12T04:00:00Z"}]
        self.assertEqual(validate_trend_bar_alignment(reading, bars)["reason"], "bar_duration_not_30m")



    def test_horizon_windows_start_at_first_eligible_bar_not_trends_timestamp(self):
        from crowd_mood_intraday import validate_trend_bar_alignment
        reading = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-12T03:50:00Z"}
        bars = [
            {"index": "NIFTY", "start": "2026-11-12T04:15:00Z", "end": "2026-11-12T04:45:00Z"},
            {"index": "NIFTY", "start": "2026-11-12T04:45:00Z", "end": "2026-11-12T05:15:00Z"},
        ]
        result = validate_trend_bar_alignment(reading, bars)
        self.assertTrue(result["eligible"])
        self.assertEqual(result["horizon_coverage"], {"30": True, "60": True, "120": False, "240": False})



    def test_alignment_rejects_naive_and_future_source_timestamps(self):
        from crowd_mood_intraday import validate_trend_bar_alignment
        bars = [{"index": "NIFTY", "start": "2026-11-12T03:45:00Z", "end": "2026-11-12T04:15:00Z"}]
        naive = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-12T03:45:00"}
        future = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-12T04:00:00Z", "captured_at_utc": "2026-11-12T03:55:00Z"}
        self.assertEqual(validate_trend_bar_alignment(naive, bars)["reason"], "invalid_source_timestamp")
        self.assertEqual(validate_trend_bar_alignment(future, bars)["reason"], "source_after_capture_timestamp")

    def test_alignment_rejects_naive_capture_timestamp(self):
        from crowd_mood_intraday import validate_trend_bar_alignment
        reading = {"market_date": "2026-11-12", "trends_source_timestamp_utc": "2026-11-12T03:45:00Z", "captured_at_utc": "2026-11-12T03:50:00"}
        bars = [{"index": "NIFTY", "start": "2026-11-12T03:45:00Z", "end": "2026-11-12T04:15:00Z"}]
        self.assertEqual(validate_trend_bar_alignment(reading, bars)["reason"], "invalid_capture_timestamp")


if __name__ == "__main__":
    unittest.main()
