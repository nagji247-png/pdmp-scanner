import sys
import types
import unittest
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


    def test_index_asset_summary_keeps_ath_separate_from_bull_bear_mix(self):
        observed_at = pd.Timestamp("2026-11-11T04:00:00Z")
        spec = fetch_and_score.ASSET_DIRECTIONAL_TRENDS_QUERIES["NIFTY"]
        frame = pd.DataFrame(
            {
                "nifty": [100] * 24,
                "nifty rally": [20] * 24,
                "nifty 50 rally": [40] * 24,
                "nifty crash": [10] * 24,
                "nifty 50 crash": [30] * 24,
                "nifty all time high": [50] * 24,
                "nifty 50 all time high": [70] * 24,
                "nifty sideways": [20] * 24,
            },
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
        self.assertAlmostEqual(
            sum(result["query_interest_mix_pct"].values()), 100.0, places=1
        )
        self.assertNotIn("ath", result["query_interest_mix_pct"])



if __name__ == "__main__":
    unittest.main()
