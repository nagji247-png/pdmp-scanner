"""Regression tests for low-request Google Trends fetch ordering."""
import sys
import unittest
from types import ModuleType
from unittest.mock import patch

import fetch_and_score


class TrendsFetchPriorityTests(unittest.TestCase):
    def test_related_queries_is_tried_before_large_hourly_phrase_batch(self):
        related_result = {
            "ok": True,
            "crowd_bull_pct": 58.0,
            "today_basis": "now_1d_related_queries",
        }
        with patch.dict(sys.modules, {"pytrends": ModuleType("pytrends")}):
            with patch.object(
                fetch_and_score, "_trends_related_queries",
                return_value=related_result,
            ) as related, patch.object(fetch_and_score, "_trends_once") as hourly:
                result = fetch_and_score.fetch_trends()

        related.assert_called_once_with(timeframe="now 1-d")
        hourly.assert_not_called()
        self.assertTrue(result["ok"])
        self.assertEqual(result["source_timeframe"], "now 1-d related queries")
        self.assertEqual(result["today_basis"], "now_1d_related_queries")
        self.assertFalse(result["fallback_used"])
        self.assertIsNone(result["fallback_source"])

    def test_hourly_one_day_remains_fallback_when_related_is_insufficient(self):
        hourly_result = {
            "ok": True,
            "crowd_bull_pct": 52.0,
            "today_basis": "now_1d_anchor_relative",
        }
        with patch.dict(sys.modules, {"pytrends": ModuleType("pytrends")}):
            with patch.object(
                fetch_and_score, "_trends_related_queries",
                side_effect=ValueError("not enough classified related searches"),
            ) as related, patch.object(
                fetch_and_score, "_trends_once", return_value=hourly_result
            ) as hourly:
                result = fetch_and_score.fetch_trends()

        related.assert_called_once_with(timeframe="now 1-d")
        hourly.assert_called_once_with(timeframe="now 1-d", recent_points=24)
        self.assertTrue(result["ok"])
        self.assertEqual(result["source_timeframe"], "now 1-d")
        self.assertTrue(result["fallback_used"])
        self.assertEqual(result["fallback_source"], "Google Trends hourly interest_over_time")

    def test_rate_limit_on_first_source_stops_all_fallback_requests(self):
        with patch.dict(sys.modules, {"pytrends": ModuleType("pytrends")}):
            with patch.object(
                fetch_and_score, "_trends_related_queries",
                side_effect=RuntimeError("HTTP 429 Too Many Requests"),
            ) as related, patch.object(fetch_and_score, "_trends_once") as hourly:
                result = fetch_and_score.fetch_trends()

        related.assert_called_once_with(timeframe="now 1-d")
        hourly.assert_not_called()
        self.assertFalse(result["ok"])
        self.assertIn("429", result["error"])


if __name__ == "__main__":
    unittest.main()
