import sys
import types
import unittest
from unittest.mock import patch

import pandas as pd

import fetch_and_score


class DirectionalCrowdMoodTests(unittest.TestCase):
    def test_directional_bias_is_not_overridden_by_information_searches(self):
        mood, _ = fetch_and_score.three_way_crowd_mood(1.4, 0.4, 98.2)
        self.assertEqual(mood, "BULLISH")
        self.assertAlmostEqual(
            fetch_and_score.three_way_crowd_component(1.4, 0.4, 98.2),
            5.6,
            places=1,
        )

    def test_neutral_only_queries_remain_neutral_without_a_directional_score(self):
        mood, _ = fetch_and_score.three_way_crowd_mood(0, 0, 100)
        self.assertEqual(mood, "NEUTRAL")
        self.assertIsNone(fetch_and_score.three_way_crowd_component(0, 0, 100))

    def test_weak_directional_interest_is_not_enough_to_set_mood(self):
        mood, _ = fetch_and_score.three_way_crowd_mood(0.4, 0.3, 99.3)
        self.assertEqual(mood, "NEUTRAL")
        self.assertIsNone(fetch_and_score.three_way_crowd_component(0.4, 0.3, 99.3))

    def test_balanced_directional_queries_are_neutral(self):
        mood, _ = fetch_and_score.three_way_crowd_mood(35, 35, 30)
        self.assertEqual(mood, "NEUTRAL")
        self.assertEqual(fetch_and_score.three_way_crowd_component(35, 35, 30), 0.0)

    def test_market_check_information_terms_count_as_neutral(self):
        self.assertEqual(fetch_and_score.tq_dir("nifty today"), "neutral")
        self.assertEqual(fetch_and_score.tq_dir("option chain"), "neutral")
        self.assertEqual(fetch_and_score.tq_dir("price"), "neutral")
        self.assertEqual(fetch_and_score.tq_dir("nifty sideways"), "neutral")

        result = fetch_and_score.tq_aggregate({
            "bull": {"term": "nifty rally", "weight": 2.0},
            "bear": {"term": "nifty fall", "weight": 1.0},
            "info": {"term": "nifty today", "weight": 90.0},
            "flat": {"term": "nifty sideways", "weight": 1.0},
        })
        self.assertAlmostEqual(result["bull_score_pct"], 2.1, places=1)
        self.assertAlmostEqual(result["bear_score_pct"], 1.1, places=1)
        self.assertAlmostEqual(result["neutral_score_pct"], 96.8, places=1)
        self.assertEqual(result["informational_queries"], 0)
        self.assertAlmostEqual(result["informational_weight"], 0.0, places=1)

    def test_single_directional_side_is_not_discarded_or_fabricated(self):
        result = fetch_and_score.tq_aggregate({
            "bull": {"term": "nifty rally", "weight": 3.0},
            "neutral": {"term": "nifty today", "weight": 1.0},
        })
        self.assertAlmostEqual(result["bull_score_pct"], 75.0, places=1)
        self.assertAlmostEqual(result["bear_score_pct"], 0.0, places=1)
        self.assertAlmostEqual(result["neutral_score_pct"], 25.0, places=1)
        self.assertAlmostEqual(result["crowd_bull_pct"], 100.0, places=1)

    def test_related_queries_keep_one_sided_data_without_fabricating_50_percent(self):
        class FakeTrendReq:
            terms = []

            def __init__(self, **kwargs):
                pass

            def build_payload(self, seeds, timeframe, geo):
                self.seeds = list(seeds)

            def related_queries(self):
                return {
                    seed: {
                        "top": pd.DataFrame([
                            {"query": term, "value": value}
                            for term, value in self.terms
                        ]),
                    }
                    for seed in self.seeds[:3]
                }

            def interest_over_time(self):
                return pd.DataFrame(
                    {"nifty": [10]},
                    index=pd.DatetimeIndex([pd.Timestamp.now(tz="UTC")]),
                )

        request_module = types.ModuleType("pytrends.request")
        request_module.TrendReq = FakeTrendReq
        package_module = types.ModuleType("pytrends")
        package_module.request = request_module

        FakeTrendReq.terms = [
            ("market rally", 30),
            ("market recovery", 20),
            ("market surge", 10),
        ]
        with patch.dict(sys.modules, {
            "pytrends": package_module,
            "pytrends.request": request_module,
        }):
            bullish = fetch_and_score._trends_related_queries()
        self.assertEqual(bullish["bull_score_pct"], 100.0)
        self.assertEqual(bullish["bear_score_pct"], 0.0)
        self.assertEqual(bullish["neutral_score_pct"], 0.0)
        self.assertEqual(bullish["crowd_bull_pct"], 100)

        FakeTrendReq.terms = [
            ("market today", 30),
            ("market live", 20),
            ("market price", 10),
        ]
        with patch.dict(sys.modules, {
            "pytrends": package_module,
            "pytrends.request": request_module,
        }):
            neutral = fetch_and_score._trends_related_queries()
        self.assertEqual(neutral["bull_score_pct"], 0.0)
        self.assertEqual(neutral["bear_score_pct"], 0.0)
        self.assertEqual(neutral["neutral_score_pct"], 100.0)
        self.assertIsNone(neutral["crowd_bull_pct"])

    def test_invalid_percentages_fail_closed(self):
        mood, _ = fetch_and_score.three_way_crowd_mood(80, 10, 30)
        self.assertEqual(mood, "NO DATA")
        self.assertIsNone(fetch_and_score.three_way_crowd_component(80, 10, 30))


    def _external_phone_payload(self):
        return {
            "status": "COMPLETE",
            "source": "Termux pytrends",
            "timeframe": "now 1-d",
            "captured_at_utc": "2026-12-06T12:00:00Z",
            "requests_completed": 10,
            "validation": {
                "passed": True, "group_count": 10, "keyword_count": 35,
                "term_lists_match": True, "time_alignment_ok": True,
                "both_directional_groups_nonzero": True,
            },
            "trends": {
                "ok": True, "stale": False,
                "today_basis": "now_1d_anchor_relative",
                "source_timeframe": "now 1-d",
                "today_bull_pct": 80.2,
                "bull_score_pct": 9.7,
                "bear_score_pct": 2.4,
                "neutral_score_pct": 88.0,
                "as_of": "2026-12-06T12:00:00Z",
            },
        }

    def test_external_24h_reading_is_normalized_for_main_score(self):
        now = fetch_and_score.dt.datetime(2026, 12, 6, 13, 0, tzinfo=fetch_and_score.dt.timezone.utc)
        normalized = fetch_and_score.normalize_external_crowd_mood(
            self._external_phone_payload(), now
        )
        self.assertIsNotNone(normalized)
        self.assertTrue(normalized["external_source_valid"])
        self.assertEqual(normalized["source_timeframe"], "now 1-d")
        self.assertAlmostEqual(normalized["crowd_bull_pct"], 80.2, places=1)
        self.assertAlmostEqual(
            fetch_and_score.three_way_crowd_component(
                normalized["bull_score_pct"],
                normalized["bear_score_pct"],
                normalized["neutral_score_pct"],
            ),
            6.0,
            places=1,
        )

    def test_external_reading_is_valid_until_a_new_scheduled_scan_succeeds(self):
        captured = fetch_and_score.dt.datetime(2026, 12, 6, 12, 0, tzinfo=fetch_and_score.dt.timezone.utc)
        for age_minutes in (119, 120, 121, 360, 1440):
            with self.subTest(age_minutes=age_minutes):
                now = captured + fetch_and_score.dt.timedelta(minutes=age_minutes)
                normalized = fetch_and_score.normalize_external_crowd_mood(
                    self._external_phone_payload(), now
                )
                self.assertIsNotNone(normalized)

    def test_external_reading_remains_visible_after_publisher_valid_until(self):
        payload = self._external_phone_payload()
        payload["valid_until_utc"] = "2026-12-06T12:30:00Z"
        after_expiry = fetch_and_score.dt.datetime(2026, 12, 6, 18, 30, tzinfo=fetch_and_score.dt.timezone.utc)
        self.assertIsNotNone(fetch_and_score.normalize_external_crowd_mood(payload, after_expiry))

    def test_internal_crowd_reading_has_no_fixed_minute_limit(self):
        captured = fetch_and_score.dt.datetime(2026, 12, 6, 12, 0, tzinfo=fetch_and_score.dt.timezone.utc)
        for age_minutes in (119, 120, 121, 360, 1440):
            with self.subTest(age_minutes=age_minutes):
                now = captured + fetch_and_score.dt.timedelta(minutes=age_minutes)
                data = {"ok": True, "stale": False, "as_of": captured.isoformat()}
                self.assertTrue(fetch_and_score.crowd_trends_within_freshness(data, now))

    def test_external_reading_rejects_invalid_validation_and_non_24h_timeframe(self):
        now = fetch_and_score.dt.datetime(2026, 12, 6, 18, 0, tzinfo=fetch_and_score.dt.timezone.utc)
        invalid_validation = self._external_phone_payload()
        invalid_validation["validation"]["passed"] = False
        self.assertIsNone(fetch_and_score.normalize_external_crowd_mood(invalid_validation, now))

        wrong_timeframe = self._external_phone_payload()
        wrong_timeframe["timeframe"] = "now 7-d"
        self.assertIsNone(fetch_and_score.normalize_external_crowd_mood(wrong_timeframe, now))

    def test_external_reading_rejects_future_timestamp_and_bad_percentages(self):
        now = fetch_and_score.dt.datetime(2026, 12, 6, 12, 0, tzinfo=fetch_and_score.dt.timezone.utc)
        future = self._external_phone_payload()
        future["captured_at_utc"] = "2026-12-06T12:10:00Z"
        self.assertIsNone(fetch_and_score.normalize_external_crowd_mood(future, now))

        bad_percentages = self._external_phone_payload()
        bad_percentages["trends"]["neutral_score_pct"] = 60
        self.assertIsNone(fetch_and_score.normalize_external_crowd_mood(bad_percentages, now))


    def test_primary_trends_source_has_exact_16_16_3_phrase_split(self):
        self.assertEqual(len(fetch_and_score.BULL_TERMS), 16)
        self.assertEqual(len(fetch_and_score.BEAR_TERMS), 16)
        self.assertEqual(len(fetch_and_score.NEUTRAL_TERMS), 3)
        self.assertEqual(
            len(fetch_and_score.BULL_TERMS + fetch_and_score.BEAR_TERMS + fetch_and_score.NEUTRAL_TERMS),
            35,
        )

    def test_primary_scan_accepts_zero_interest_on_one_directional_side(self):
        class FakeTrendReq:
            _trinetra_response_probe = None

            def build_payload(self, payload, timeframe, geo):
                self.payload = list(payload)
                self.asserted_timeframe = timeframe
                self.asserted_geo = geo

            def interest_over_time(self):
                now = pd.Timestamp.now(tz="UTC")
                values = {}
                for term in self.payload:
                    if term == "nifty" or term == "sensex":
                        values[term] = [10, 10]
                    elif term in fetch_and_score.BULL_TERMS:
                        values[term] = [5, 5]
                    elif term in fetch_and_score.BEAR_TERMS:
                        values[term] = [0, 0]
                    else:
                        values[term] = [2, 2]
                return pd.DataFrame(values, index=pd.DatetimeIndex([now - pd.Timedelta(minutes=1), now]))

        with patch.object(fetch_and_score, "_trinetra_trendreq", return_value=FakeTrendReq()):
            result = fetch_and_score._google_trends_24h_scan()

        self.assertTrue(result["ok"])
        self.assertEqual(result["search_groups"]["groups"], 10)
        self.assertEqual(result["search_groups"]["requests_completed"], 10)
        self.assertEqual(result["bear_score_pct"], 0.0)
        self.assertEqual(result["crowd_bull_pct"], 100.0)
        self.assertEqual(result["source_timeframe"], "now 1-d")


if __name__ == "__main__":
    unittest.main()
