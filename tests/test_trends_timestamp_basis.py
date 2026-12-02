import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import fetch_and_score


class TrendsTimestampBasisTests(unittest.TestCase):
    def test_hourly_trends_marks_validated_timestamp_as_source_observation(self):
        observed_at = pd.Timestamp("2026-11-11T04:00:00Z")

        class FakeTrendReq:
            def __init__(self, **kwargs):
                pass

            def build_payload(self, terms, **kwargs):
                pass

            def interest_over_time(self):
                return pd.DataFrame(
                    {
                        "nifty": [100],
                        "sensex": [100],
                    },
                    index=pd.DatetimeIndex([observed_at]),
                )

        request_module = types.ModuleType("pytrends.request")
        request_module.TrendReq = FakeTrendReq
        package_module = types.ModuleType("pytrends")
        package_module.request = request_module

        def fake_trends_request(_py, terms, timeframe="now 7-d"):
            return pd.DataFrame(
                {fetch_and_score.ANCHOR: [100], **{term: [25] for term in terms}},
                index=pd.DatetimeIndex([observed_at]),
            )

        with patch.dict(sys.modules, {
            "pytrends": package_module,
            "pytrends.request": request_module,
        }), patch(
            "fetch_and_score._trends_observation_time",
            return_value=observed_at.to_pydatetime(),
        ), patch(
            "fetch_and_score._trends_request",
            side_effect=fake_trends_request,
        ), patch(
            "fetch_and_score._ratio",
            return_value=(1.0, 1.0),
        ), patch(
            "fetch_and_score._period_ratio",
            return_value=2.5,
        ):
            result = fetch_and_score._trends_once(
                timeframe="now 1-d",
                recent_points=24,
            )

        self.assertTrue(result["ok"])
        self.assertEqual(result["timestamp_basis"], "source_observation")
        self.assertEqual(result["source_data_time"], observed_at.isoformat())
        self.assertIsNone(result["retrieved_at"])
        self.assertEqual(result["average_label"], "24-घंटे औसत")
        self.assertTrue(result["today_date_ist"])
        self.assertTrue(result["yesterday_date_ist"])
        self.assertEqual(result["crowd_terms"][0]["today_pct"], 2.5)
        self.assertEqual(result["crowd_terms"][0]["yesterday_pct"], 2.5)


    def test_12_hour_evidence_is_derived_from_same_hourly_payload_without_new_requests(self):
        observed_at = pd.Timestamp.now(tz="UTC").floor("h")

        class FakeTrendReq:
            def __init__(self, **kwargs):
                pass

            def build_payload(self, terms, **kwargs):
                pass

            def interest_over_time(self):
                return pd.DataFrame(
                    {"nifty": [100] * 24, "sensex": [100] * 24},
                    index=pd.date_range(end=observed_at, periods=24, freq="h"),
                )

        request_module = types.ModuleType("pytrends.request")
        request_module.TrendReq = FakeTrendReq
        package_module = types.ModuleType("pytrends")
        package_module.request = request_module

        request_calls = []
        def fake_trends_request(_py, terms, timeframe="now 7-d"):
            request_calls.append((tuple(terms), timeframe))
            return pd.DataFrame(
                {fetch_and_score.ANCHOR: [100] * 24, **{term: [20] * 24 for term in terms}},
                index=pd.date_range(end=observed_at, periods=24, freq="h"),
            )

        def fake_ratio(_df, term, recent_points=24):
            if recent_points == 12:
                return ((2.0, 1.0) if term == "market rally" else (1.0, 1.0))
            return (0.5, 1.0)

        with patch.dict(sys.modules, {
            "pytrends": package_module,
            "pytrends.request": request_module,
        }), patch(
            "fetch_and_score._trends_observation_time",
            return_value=observed_at.to_pydatetime(),
        ), patch(
            "fetch_and_score._trends_request",
            side_effect=fake_trends_request,
        ), patch(
            "fetch_and_score._ratio",
            side_effect=fake_ratio,
        ), patch(
            "fetch_and_score._period_ratio",
            return_value=2.5,
        ), patch.object(fetch_and_score, "BULL_TERMS", ["market rally"]), patch.object(
            fetch_and_score, "BEAR_TERMS", ["market fall"]
        ), patch.object(fetch_and_score, "NEUTRAL_TERMS", ["market today"]):
            result = fetch_and_score._trends_once(timeframe="now 1-d", recent_points=24)

        self.assertTrue(result["ok"])
        self.assertEqual(len(request_calls), 3)
        self.assertEqual(result["source_timeframe"], "now 1-d")
        self.assertTrue(result["last_12h"]["available"])
        self.assertTrue(result["last_12h"]["diagnostic_only"])
        self.assertEqual(result["last_12h"]["basis"], "last_12_hourly_observations")
        self.assertEqual(result["last_12h"]["bull_points"], 200.0)
        self.assertEqual(result["last_12h"]["bear_points"], 100.0)
        self.assertEqual(result["last_12h"]["crowd_bull_pct"], 66.7)

    def test_12_hour_evidence_rejects_irregular_hourly_cadence(self):
        observed_at = pd.Timestamp.now(tz="UTC").floor("h")
        offsets = [0, 1, 2, 4, 5, 6, 7, 8, 9, 10, 10.5, 11.5]
        irregular_index = pd.DatetimeIndex([
            observed_at - pd.Timedelta(hours=(11.5 - offset))
            for offset in offsets
        ])

        class FakeTrendReq:
            def __init__(self, **kwargs):
                pass

            def build_payload(self, terms, **kwargs):
                pass

            def interest_over_time(self):
                return pd.DataFrame(
                    {"nifty": [100] * 12, "sensex": [100] * 12},
                    index=irregular_index,
                )

        request_module = types.ModuleType("pytrends.request")
        request_module.TrendReq = FakeTrendReq
        package_module = types.ModuleType("pytrends")
        package_module.request = request_module

        ratio_windows = []
        def fake_trends_request(_py, terms, timeframe="now 7-d"):
            return pd.DataFrame(
                {fetch_and_score.ANCHOR: [100] * 12, **{term: [20] * 12 for term in terms}},
                index=irregular_index,
            )

        def fake_ratio(_df, _term, recent_points=24):
            ratio_windows.append(recent_points)
            return (1.0, 1.0)

        with patch.dict(sys.modules, {
            "pytrends": package_module,
            "pytrends.request": request_module,
        }), patch(
            "fetch_and_score._trends_observation_time",
            return_value=observed_at.to_pydatetime(),
        ), patch(
            "fetch_and_score._trends_request",
            side_effect=fake_trends_request,
        ), patch(
            "fetch_and_score._ratio",
            side_effect=fake_ratio,
        ), patch(
            "fetch_and_score._period_ratio",
            return_value=2.5,
        ), patch.object(fetch_and_score, "BULL_TERMS", ["market rally"]), patch.object(
            fetch_and_score, "BEAR_TERMS", ["market fall"]
        ), patch.object(fetch_and_score, "NEUTRAL_TERMS", ["market today"]):
            result = fetch_and_score._trends_once(timeframe="now 1-d", recent_points=24)

        self.assertTrue(result["ok"])
        self.assertIsNone(result["last_12h"])
        self.assertNotIn(12, ratio_windows)

    def test_12_hour_evidence_is_unavailable_when_hourly_window_is_incomplete(self):
        observed_at = pd.Timestamp.now(tz="UTC").floor("s")

        class FakeTrendReq:
            def __init__(self, **kwargs):
                pass

            def build_payload(self, terms, **kwargs):
                pass

            def interest_over_time(self):
                return pd.DataFrame(
                    {"nifty": [100], "sensex": [100]},
                    index=pd.DatetimeIndex([observed_at]),
                )

        request_module = types.ModuleType("pytrends.request")
        request_module.TrendReq = FakeTrendReq
        package_module = types.ModuleType("pytrends")
        package_module.request = request_module

        def fake_trends_request(_py, terms, timeframe="now 7-d"):
            return pd.DataFrame(
                {fetch_and_score.ANCHOR: [100], **{term: [20] for term in terms}},
                index=pd.DatetimeIndex([observed_at]),
            )

        with patch.dict(sys.modules, {
            "pytrends": package_module,
            "pytrends.request": request_module,
        }), patch(
            "fetch_and_score._trends_observation_time",
            return_value=observed_at.to_pydatetime(),
        ), patch(
            "fetch_and_score._trends_request",
            side_effect=fake_trends_request,
        ), patch(
            "fetch_and_score._ratio",
            return_value=(1.0, 1.0),
        ), patch(
            "fetch_and_score._period_ratio",
            return_value=2.5,
        ), patch.object(fetch_and_score, "BULL_TERMS", ["market rally"]), patch.object(
            fetch_and_score, "BEAR_TERMS", ["market fall"]
        ), patch.object(fetch_and_score, "NEUTRAL_TERMS", ["market today"]):
            result = fetch_and_score._trends_once(timeframe="now 1-d", recent_points=24)

        self.assertTrue(result["ok"])
        self.assertIsNone(result["last_12h"])

    def test_tiny_raw_directional_sample_is_rejected_before_percent_normalization(self):
        observed_at = pd.Timestamp("2026-11-11T04:00:00Z")

        class FakeTrendReq:
            def __init__(self, **kwargs):
                pass

            def build_payload(self, terms, **kwargs):
                pass

            def interest_over_time(self):
                return pd.DataFrame(
                    {"nifty": [100], "sensex": [100]},
                    index=pd.DatetimeIndex([observed_at]),
                )

        request_module = types.ModuleType("pytrends.request")
        request_module.TrendReq = FakeTrendReq
        package_module = types.ModuleType("pytrends")
        package_module.request = request_module

        def fake_trends_request(_py, terms, timeframe="now 7-d"):
            return pd.DataFrame(
                {fetch_and_score.ANCHOR: [100], **{term: [1] for term in terms}},
                index=pd.DatetimeIndex([observed_at]),
            )

        with patch.dict(sys.modules, {
            "pytrends": package_module,
            "pytrends.request": request_module,
        }), patch(
            "fetch_and_score._trends_observation_time",
            return_value=observed_at.to_pydatetime(),
        ), patch(
            "fetch_and_score._trends_request",
            side_effect=fake_trends_request,
        ), patch(
            "fetch_and_score._ratio",
            return_value=(0.0001, 0.0001),
        ), patch(
            "fetch_and_score._period_ratio",
            return_value=None,
        ), patch.object(fetch_and_score, "BULL_TERMS", ["nifty rally"]), patch.object(
            fetch_and_score, "BEAR_TERMS", ["nifty fall"]
        ), patch.object(fetch_and_score, "NEUTRAL_TERMS", []):
            result = fetch_and_score._trends_once(timeframe="now 1-d", recent_points=24)

        self.assertTrue(result["ok"])
        self.assertEqual(result["sentiment_label"], "NO DATA")
        self.assertIsNone(result["crowd_bull_pct"])
        self.assertIn("दिशात्मक खोज-रुचि अपर्याप्त", result["crowd_label"])
        self.assertEqual(result["bull_sum_pct"], 0.01)
        self.assertEqual(result["bear_sum_pct"], 0.01)


    def test_directional_phrase_history_is_kept_when_related_queries_are_invalid(self):
        observed_at = pd.Timestamp.now(tz="UTC").floor("s")
        diagnostic = {
            "available": True,
            "diagnostic_only": True,
            "source_data_time": observed_at.isoformat(),
            "phrase_interest_pct": {"nifty rally": 12.5},
        }
        instruments = {"NIFTY": {}}
        fresh_results = {
            "NIFTY": {
                "valid": False,
                "reason": "related queries under-covered",
                "directional_query_diagnostic": diagnostic,
            }
        }

        fetch_and_score.attach_asset_search_snapshots(
            instruments,
            {},
            observed_at.to_pydatetime(),
            fresh_results=fresh_results,
        )

        saved = instruments["NIFTY"]["index_search_shadow"]
        self.assertFalse(saved["valid"])
        self.assertEqual(
            saved["directional_query_diagnostic"]["phrase_history_days"], 1
        )
        self.assertEqual(
            saved["directional_query_diagnostic"]["phrase_history"][0]["interest_pct"],
            {"nifty rally": 12.5},
        )


    def test_index_asset_summary_keeps_ath_separate_from_bull_bear_mix(self):
        observed_at = pd.Timestamp("2026-11-11T04:00:00Z")
        base = fetch_and_score.ASSET_DIRECTIONAL_TRENDS_QUERIES["NIFTY"]
        spec = dict(base)
        spec["bull_terms"] = base["bull_terms"][:2]
        spec["bear_terms"] = base["bear_terms"][:2]
        spec["ath_terms"] = base["ath_terms"][:2]
        spec["neutral_terms"] = base["neutral_terms"][:1]
        values = {"nifty": [100] * 24}
        for term, value in zip(spec["bull_terms"], [20, 40]):
            values[term] = [value] * 24
        for term, value in zip(spec["bear_terms"], [10, 30]):
            values[term] = [value] * 24
        for term, value in zip(spec["ath_terms"], [50, 70]):
            values[term] = [value] * 24
        values[spec["neutral_terms"][0]] = [20] * 24
        frame = pd.DataFrame(
            values,
            index=pd.date_range(observed_at, periods=24, freq="h"),
        )
        with patch(
            "fetch_and_score._trends_observation_time",
            return_value=observed_at.to_pydatetime(),
        ):
            result = fetch_and_score._summarize_asset_directional_trends(
                frame, "NIFTY", spec
            )

        self.assertTrue(result["available"])
        self.assertTrue(result["diagnostic_only"])
        self.assertEqual(result["anchor_relative_interest_pct"]["bull"], 30.0)
        self.assertEqual(result["anchor_relative_interest_pct"]["bear"], 20.0)
        self.assertEqual(result["anchor_relative_interest_pct"]["ath"], 60.0)
        self.assertEqual(result["query_terms"]["ath"], spec["ath_terms"])
        self.assertLessEqual(
            abs(sum(result["query_interest_mix_pct"].values()) - 100.0), 0.2
        )
        self.assertNotIn("ath", result["query_interest_mix_pct"])



    def test_dashboard_shows_valid_12_hour_diagnostic_without_24_hour_fear_greed(self):
        dashboard = (Path(__file__).resolve().parents[1] / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            "const fearGreedDetails = (hasFearGreed || last12hNumbersValid)",
            dashboard,
        )
        self.assertIn(
            't.last_12h.diagnostic_only === true',
            dashboard,
        )
        self.assertIn(
            "यह 12-hour reading केवल सहायक जाँच है; Production Crowd Score में शामिल नहीं होती।",
            dashboard,
        )


    def test_dashboard_rejects_invalid_daily_crowd_percentages(self):
        dashboard = (Path(__file__).resolve().parents[1] / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("const validCrowdPct = value => value != null && value !== \"\"", dashboard)
        self.assertIn("Number.isFinite(Number(value)) && Number(value) >= 0 && Number(value) <= 100", dashboard)
        self.assertIn("failed || !validCrowdPct(t.today_bull_pct)", dashboard)
        self.assertIn("failed || !validCrowdPct(t.yesterday_bull_pct)", dashboard)


    def test_dashboard_rejects_null_12_hour_numeric_fields(self):
        dashboard = (Path(__file__).resolve().parents[1] / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn('last12h[key] != null && last12h[key] !== ""', dashboard)
        self.assertIn('Number.isFinite(Number(last12h[key]))', dashboard)


    def test_dashboard_hides_invalid_optional_12_hour_bullish_percentage(self):
        dashboard = (Path(__file__).resolve().parents[1] / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("last12h && validCrowdPct(last12h.crowd_bull_pct)", dashboard)
        self.assertIn("Number(value) >= 0 && Number(value) <= 100", dashboard)
        self.assertIn("last12hBullPct.toFixed(1)", dashboard)
        self.assertIn("last12hBullPct == null ? \"\" :", dashboard)


    def test_dashboard_rejects_negative_12_hour_point_counts(self):
        dashboard = (Path(__file__).resolve().parents[1] / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn('Number(last12h[key]) >= 0', dashboard)

    def test_dashboard_rejects_inconsistent_12_hour_directional_total(self):
        dashboard = (Path(__file__).resolve().parents[1] / "dashboard.html").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            'Math.abs(last12hValues[3] - last12hValues[0] - last12hValues[1]) < 0.02',
            dashboard,
        )

    def test_12_hour_diagnostic_survives_result_json_and_dashboard_data_path(self):
        import json

        diagnostic = {
            "available": True,
            "diagnostic_only": True,
            "basis": "last_12_hourly_observations",
            "bull_points": 3.0,
            "bear_points": 1.0,
            "neutral_points": 2.0,
            "directional_points": 4.0,
            "sentiment": "BULLISH",
        }
        result = {"trends": {"ok": True, "last_12h": diagnostic}}
        persisted = json.loads(json.dumps(result, allow_nan=False))
        self.assertEqual(
            persisted["trends"]["last_12h"]["basis"],
            "last_12_hourly_observations",
        )
        self.assertEqual(
            persisted["trends"]["last_12h"]["bull_points"],
            3.0,
        )

        root = Path(__file__).resolve().parents[1]
        backend = (root / "fetch_and_score.py").read_text(encoding="utf-8")
        dashboard = (root / "dashboard.html").read_text(encoding="utf-8")
        self.assertIn('result["trends"] = trends', backend)
        self.assertIn('json.dump(result, f, ensure_ascii=False, indent=2, allow_nan=False)', backend)
        self.assertIn("renderTrends(data.trends)", dashboard)
        self.assertIn("const last12h = t.last_12h", dashboard)


if __name__ == "__main__":
    unittest.main()
