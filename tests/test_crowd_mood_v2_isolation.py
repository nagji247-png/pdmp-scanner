import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import crowd_mood_v2 as crowd


class CrowdMoodV2IsolationTests(unittest.TestCase):
    def test_related_query_direction_and_ambiguous_terms(self):
        self.assertEqual(crowd.trend_dir("Nifty rally today"), "bull")
        self.assertEqual(crowd.trend_dir("Sensex crash"), "bear")
        self.assertIsNone(crowd.trend_dir("nifty today"))
        self.assertIsNone(crowd.trend_dir("nifty rally after market fall"))

    def test_uploaded_file_directional_formula_and_minimum_side_weight(self):
        queries = {
            "nifty rally": {"term": "nifty rally", "weight": 80.0, "rising": False},
            "sensex rise": {"term": "sensex rise", "weight": 40.0, "rising": False},
            "nifty fall": {"term": "nifty fall", "weight": 60.0, "rising": False},
            "sensex crash": {"term": "sensex crash", "weight": 40.0, "rising": False},
            "nifty today": {"term": "nifty today", "weight": 100.0, "rising": False},
        }
        result = crowd._trend_aggregate(queries)
        self.assertEqual(result["crowd_bull_pct"], 55)
        self.assertEqual(result["bull_sum_pct"], 120.0)
        self.assertEqual(result["bear_sum_pct"], 100.0)
        self.assertEqual(result["crowd_label"], "सोच बँटी हुई")
        self.assertEqual(result["fear_greed"]["greed_pct"], 55)
        self.assertEqual(result["fear_greed"]["fear_pct"], 45)
        self.assertEqual(result["queries_total"], 5)

    def test_one_sided_or_low_weight_data_does_not_create_a_fake_percentage(self):
        queries = {
            "nifty rally": {"term": "nifty rally", "weight": 80.0, "rising": False},
            "nifty today": {"term": "nifty today", "weight": 100.0, "rising": False},
        }
        result = crowd._trend_aggregate(queries)
        self.assertIsNone(result["crowd_bull_pct"])
        self.assertEqual(result["crowd_label"], "पर्याप्त खोज डेटा नहीं")
        self.assertIsNone(result["fear_greed"]["fear_pct"])

    def test_breakout_related_query_value_uses_100_weight(self):
        self.assertEqual(crowd._trend_weight("Breakout"), 100.0)
        self.assertEqual(crowd._trend_weight(42), 42.0)

    def test_related_queries_fetch_uses_nifty_sensex_top_and_rising_for_seven_days(self):
        class FakeTrendReq:
            _trinetra_response_probe = {}
            payloads = []

            def __init__(self):
                self.terms = []

            def build_payload(self, terms, timeframe, geo):
                self.terms = list(terms)
                self.payloads.append((list(terms), timeframe, geo))

            def interest_over_time(self):
                stamp = pd.Timestamp.now(tz="UTC")
                index = [stamp - pd.Timedelta(hours=2), stamp - pd.Timedelta(hours=1), stamp]
                return pd.DataFrame(
                    {"nifty": [100, 100, 100], "sensex": [80, 80, 80]},
                    index=index,
                )

            def related_queries(self):
                keyword = self.terms[0]
                if keyword == "nifty":
                    return {
                        "nifty": {
                            "top": pd.DataFrame([
                                {"query": "nifty rally", "value": 60},
                                {"query": "nifty fall", "value": 40},
                            ]),
                            "rising": pd.DataFrame([
                                {"query": "nifty rally", "value": 80},
                            ]),
                        }
                    }
                return {
                    "sensex": {
                        "top": pd.DataFrame([
                            {"query": "sensex rise", "value": 40},
                            {"query": "sensex crash", "value": 60},
                        ]),
                        "rising": None,
                    }
                }

        FakeTrendReq.payloads = []
        with patch.object(crowd.fas, "_trinetra_trendreq", return_value=FakeTrendReq()):
            with patch.object(crowd.time, "sleep"):
                result = crowd._trends_once()
        self.assertEqual(result["source_timeframe"], "now 7-d")
        self.assertEqual(result["today_basis"], "now_7d_related_queries")
        self.assertEqual(result["queries_total"], 4)
        self.assertEqual(result["bull_sum_pct"], 120.0)
        self.assertEqual(result["bear_sum_pct"], 100.0)
        self.assertEqual(result["bullish_pct"], 55)
        self.assertEqual(result["bearish_pct"], 45)
        self.assertEqual(FakeTrendReq.payloads[0], (["nifty", "sensex"], "now 7-d", "IN"))
        self.assertEqual(FakeTrendReq.payloads[1][0], ["nifty"])
        self.assertEqual(FakeTrendReq.payloads[2][0], ["sensex"])
        self.assertTrue(all(item[1:] == ("now 7-d", "IN") for item in FakeTrendReq.payloads))

    def test_crowd_mood_expires_at_next_scheduled_ist_slot(self):
        before_morning = dt.datetime(2026, 12, 8, 2, 1, tzinfo=dt.timezone.utc)
        self.assertEqual(
            crowd.next_crowd_mood_slot_utc(before_morning),
            dt.datetime(2026, 12, 8, 4, 0, tzinfo=dt.timezone.utc),
        )
        after_last_slot = dt.datetime(2026, 12, 8, 15, 1, tzinfo=dt.timezone.utc)
        self.assertEqual(
            crowd.next_crowd_mood_slot_utc(after_last_slot),
            dt.datetime(2026, 12, 9, 2, 0, tzinfo=dt.timezone.utc),
        )

    def test_combined_score_preserves_neutral_and_blends_three_way_mix_50_50(self):
        legacy = {
            "ok": True, "today_bull_pct": 42.0, "today_basis": "now_1d_anchor_relative",
            "bull_score_pct": 0.5, "bear_score_pct": 0.6, "neutral_score_pct": 98.9,
        }
        highlights = {"ok": True, "items": [
            {"term": "kya share market girega", "direction": "bearish", "interest": 8.0},
            {"term": "kya share market upar jayega", "direction": "bullish", "interest": 10.0},
        ]}
        result = crowd._combined_question_score({}, highlights, legacy)
        self.assertTrue(result["combined_ok"])
        self.assertEqual(result["combined_neutral_pct"], 49.5)
        self.assertEqual(result["combined_bullish_pct"], 17.5)
        self.assertEqual(result["combined_bearish_pct"], 33.0)
        self.assertEqual(round(result["combined_bullish_pct"] + result["combined_bearish_pct"] + result["combined_neutral_pct"], 1), 100.0)
        self.assertEqual(result["combined_state"], "BEARISH")
        self.assertGreater(result["combined_directional_bearish_pct"], 50)
        self.assertLess(result["combined_directional_bearish_pct"], 70)

    def test_trap_detector_uses_direct_50_50_directional_average(self):
        legacy = {
            "ok": True, "today_bull_pct": 42.0, "today_basis": "now_1d_anchor_relative",
            "bull_score_pct": 42.2, "bear_score_pct": 57.8, "neutral_score_pct": 0.0,
        }
        highlights = {"ok": True, "items": [
            {"term": "kya share market girega", "direction": "bearish", "interest": 72},
            {"term": "kya share market upar jayega", "direction": "bullish", "interest": 38},
        ]}
        result = crowd._combined_question_score({}, highlights, legacy)
        self.assertTrue(result["combined_ok"])
        self.assertEqual(result["trap_main_directional_bearish_pct"], 57.8)
        self.assertEqual(result["trap_question_directional_bearish_pct"], 65.5)
        self.assertEqual(result["trap_combined_bearish_pct"], 61.6)
        self.assertEqual(result["trap_combined_bullish_pct"], 38.4)
        self.assertEqual(result["trap_state"], "BEARISH")
        self.assertEqual(result["combined_neutral_pct"], 0.0)
        self.assertEqual(result["combined_basis"], "equal_weight_three_way_search_mix_and_question_interest")
        self.assertEqual(result["trap_basis"], "equal_weight_main_directional_split_and_question_pair_directional_split")

    def test_combined_score_uses_seventy_percent_directional_extreme_boundary(self):
        legacy = {
            "ok": True, "today_bull_pct": 42.0, "today_basis": "now_1d_anchor_relative",
            "bull_score_pct": 20.0, "bear_score_pct": 80.0, "neutral_score_pct": 0.0,
        }
        highlights = {"ok": True, "items": [
            {"term": "kya share market girega", "direction": "bearish", "interest": 90},
            {"term": "kya share market upar jayega", "direction": "bullish", "interest": 10},
        ]}
        result = crowd._combined_question_score({}, highlights, legacy)
        self.assertEqual(result["combined_state"], "EXTREMELY BEARISH")
        self.assertGreaterEqual(result["combined_directional_bearish_pct"], 70)

    def test_combined_score_is_not_created_when_three_way_data_or_questions_missing(self):
        result = crowd._combined_question_score({}, {"ok": False, "items": []}, {})
        self.assertFalse(result["combined_ok"])
        self.assertNotIn("combined_neutral_pct", result)

    def test_question_highlights_are_separate_from_related_query_formula(self):
        self.assertEqual(
            crowd.QUESTION_HIGHLIGHTS,
            [
                {"term": "kya share market girega", "direction": "bearish"},
                {"term": "kya share market upar jayega", "direction": "bullish"},
            ],
        )
        self.assertEqual(crowd.TREND_BASE_TERMS, ["nifty", "sensex"])

    def test_invalid_requested_seed_hides_previous_crowd_mood_and_legacy_trends(self):
        original_trends = {"ok": True, "stale": False, "bull_score_pct": 41.2, "bear_score_pct": 38.8}
        data = {
            "trends": original_trends,
            "crowd_mood_seed": {
                "requested": True,
                "previous_trends_snapshot": original_trends,
                "previous_crowd_mood_snapshot": {"ok": True, "stale": True, "bullish_pct": 70.0},
            },
            "crowd_mood": {"ok": True, "stale": True, "bullish_pct": 70.0},
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            self.assertTrue(crowd.refresh_data_file(path))
            updated = json.loads(path.read_text(encoding="utf-8"))
        self.assertFalse(updated["trends"]["ok"])
        self.assertFalse(updated["crowd_mood"]["ok"])
        self.assertEqual(updated["trends"]["scan_status"], "failed")
        self.assertEqual(updated["crowd_mood"]["scan_status"], "failed")
        self.assertFalse(updated["crowd_mood_seed"]["requested"])
        self.assertEqual(updated["crowd_mood_seed"]["status"], "failed_35_phrase_validation")

    def test_question_highlights_are_derived_without_a_second_request(self):
        stamp = dt.datetime.now(dt.timezone.utc).isoformat()
        terms = (
            [{"term": f"bull {i}", "dir": "bull", "now": 10.0} for i in range(16)]
            + [{"term": "kya share market upar jayega", "dir": "bull", "now": 10.0}]
            + [{"term": f"bear {i}", "dir": "bear", "now": 8.0} for i in range(16)]
            + [{"term": "kya share market girega", "dir": "bear", "now": 8.0}]
            + [{"term": "nifty today", "dir": "neutral", "now": 2.0}]
        )
        previous_trends = {"ok": True, "stale": False, "old_snapshot": "same-slot"}
        previous_mood = {"ok": True, "stale": False, "old_snapshot": "same-slot"}
        data = {"trends": {"ok": True, "new_snapshot": "partial"},
                "crowd_mood": previous_mood,
                "crowd_mood_seed": {
                    "requested": True, "ok": True, "source_data_time": stamp, "terms": terms,
                    "previous_trends_snapshot": previous_trends,
                    "previous_crowd_mood_snapshot": previous_mood,
                }}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(crowd, "fetch_question_highlights", side_effect=AssertionError("second Trends request must not run")) as extra_scan:
                self.assertTrue(crowd.refresh_data_file(path))
                extra_scan.assert_not_called()
            updated = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(updated["trends"]["ok"])
        self.assertTrue(updated["crowd_mood"]["ok"])
        self.assertEqual(updated["trends"]["scan_status"], "success")
        self.assertEqual(updated["crowd_mood"]["scan_status"], "success")
        self.assertTrue(updated["crowd_mood"]["combined_ok"])
        self.assertTrue(updated["crowd_mood"]["question_highlights"]["ok"])
        self.assertEqual(updated["crowd_mood_seed"]["status"], "complete")

    def test_zero_question_weights_do_not_trigger_a_second_request_or_invalidate_main_mood(self):
        stamp = dt.datetime.now(dt.timezone.utc).isoformat()
        terms = (
            [{"term": f"bull {i}", "dir": "bull", "now": 10.0} for i in range(16)]
            + [{"term": "kya share market upar jayega", "dir": "bull", "now": 0.0}]
            + [{"term": f"bear {i}", "dir": "bear", "now": 8.0} for i in range(16)]
            + [{"term": "kya share market girega", "dir": "bear", "now": 0.0}]
            + [{"term": "nifty today", "dir": "neutral", "now": 2.0}]
        )
        highlights = {"ok": True, "source_timeframe": "now 1-d", "anchor": "nifty",
                      "source_data_time": stamp, "items": [
            {"term": "kya share market girega", "direction": "bearish", "interest": 0},
            {"term": "kya share market upar jayega", "direction": "bullish", "interest": 0},
        ]}
        previous_trends = {"ok": True, "stale": False, "old_snapshot": "same-slot"}
        previous_mood = {"ok": True, "stale": False, "old_snapshot": "same-slot"}
        data = {"trends": {"ok": True, "new_snapshot": "partial"}, "crowd_mood": previous_mood,
                "crowd_mood_seed": {
                    "requested": True, "ok": True, "source_data_time": stamp, "terms": terms,
                    "previous_trends_snapshot": previous_trends,
                    "previous_crowd_mood_snapshot": previous_mood,
                }}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(crowd, "fetch_question_highlights", return_value=highlights):
                self.assertTrue(crowd.refresh_data_file(path))
            updated = json.loads(path.read_text(encoding="utf-8"))
        self.assertTrue(updated["trends"]["ok"])
        self.assertTrue(updated["crowd_mood"]["ok"])
        self.assertEqual(updated["trends"]["scan_status"], "success")
        self.assertEqual(updated["crowd_mood"]["scan_status"], "success")
        self.assertTrue(updated["crowd_mood"]["combined_ok"])
        self.assertTrue(updated["crowd_mood"]["question_highlights"]["ok"])
        self.assertEqual(updated["crowd_mood_seed"]["status"], "complete")

    def test_successful_scan_uses_one_timestamp_for_all_three_panels(self):
        stamp = dt.datetime.now(dt.timezone.utc).isoformat()
        original_trends = {"ok": True, "legacy": "unchanged",
                           "source_data_time": stamp, "as_of": stamp}
        terms = (
            [{"term": f"bull {i}", "dir": "bull", "now": 10.0} for i in range(16)]
            + [{"term": "kya share market upar jayega", "dir": "bull", "now": 10.0}]
            + [{"term": f"bear {i}", "dir": "bear", "now": 8.0} for i in range(16)]
            + [{"term": "kya share market girega", "dir": "bear", "now": 8.0}]
            + [{"term": "nifty today", "dir": "neutral", "now": 2.0}]
        )
        seed = {"requested": True, "ok": True, "source_data_time": stamp, "terms": terms}
        highlights = {"ok": True, "source_timeframe": "now 1-d", "anchor": "nifty",
                      "source_data_time": stamp, "items": [
            {"term": "kya share market girega", "direction": "bearish", "interest": 72},
            {"term": "kya share market upar jayega", "direction": "bullish", "interest": 38},
        ]}
        data = {"trends": original_trends, "crowd_mood_seed": seed}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(crowd, "fetch_question_highlights", return_value=highlights):
                self.assertTrue(crowd.refresh_data_file(path))
            updated = json.loads(path.read_text(encoding="utf-8"))
        mood = updated["crowd_mood"]
        for key in ("scan_id", "scan_started_at", "scan_completed_at", "scan_trigger", "scheduled_slot_id"):
            self.assertEqual(updated["trends"].get(key), mood.get(key), key)
        self.assertEqual(updated["trends"]["scan_status"], "success")
        self.assertEqual(mood["scan_status"], "success")
        self.assertEqual(updated["trends"]["source_data_time"], original_trends["source_data_time"])
        self.assertEqual(updated["trends"]["as_of"], original_trends["as_of"])
        self.assertTrue(mood["ok"])
        self.assertEqual(mood["source_timeframe"], "now 1-d")
        self.assertEqual(mood["today_basis"], "now_1d_35_phrase_scan")
        self.assertEqual(mood["source_scan"]["phrase_count"], 35)
        self.assertEqual(mood["source_scan"]["request_groups_total"], 10)
        self.assertEqual(mood["source_scan"]["bullish_phrase_count"], 17)
        self.assertEqual(mood["source_scan"]["bearish_phrase_count"], 17)
        self.assertEqual(mood["source_scan"]["neutral_phrase_count"], 1)
        self.assertEqual(
            dt.datetime.fromisoformat(mood["valid_until_utc"]),
            crowd.next_crowd_mood_slot_utc(dt.datetime.now(dt.timezone.utc)),
        )
        self.assertEqual({item["term"] for item in mood["question_highlights"]["items"]}, {"kya share market girega", "kya share market upar jayega"})
        self.assertEqual(
            mood["question_highlights"]["valid_until_utc"],
            mood["valid_until_utc"],
        )
        self.assertTrue(mood["combined_ok"])
        self.assertEqual(mood["source_data_time"], updated["trends"]["source_data_time"])
        self.assertEqual(updated["trends"]["as_of"], mood["source_data_time"])
        self.assertEqual(updated["crowd_mood_seed"]["status"], "complete")

    def test_35_phrase_seed_rejects_wrong_direction_counts_but_accepts_until_next_schedule(self):
        stamp = dt.datetime.now(dt.timezone.utc).isoformat()
        terms = (
            [{"term": f"bull {i}", "dir": "bull", "now": 10.0} for i in range(15)]
            + [{"term": f"bear {i}", "dir": "bear", "now": 8.0} for i in range(17)]
            + [{"term": f"neutral {i}", "dir": "neutral", "now": 2.0} for i in range(3)]
        )
        with self.assertRaisesRegex(ValueError, "direction counts"):
            crowd._validated_35_phrase_seed({"requested": True, "ok": True,
                                             "source_data_time": stamp, "terms": terms})
        two_hours_old = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2)
        good_terms = (
            [{"term": f"bull {i}", "dir": "bull", "now": 10.0} for i in range(16)]
            + [{"term": "kya share market upar jayega", "dir": "bull", "now": 10.0}]
            + [{"term": f"bear {i}", "dir": "bear", "now": 8.0} for i in range(16)]
            + [{"term": "kya share market girega", "dir": "bear", "now": 8.0}]
            + [{"term": "nifty today", "dir": "neutral", "now": 2.0}]
        )
        accepted = crowd._validated_35_phrase_seed({
            "requested": True, "ok": True,
            "source_data_time": two_hours_old.isoformat(), "terms": good_terms
        })
        self.assertTrue(accepted["ok"])
        self.assertEqual(accepted["source_data_time"], two_hours_old.isoformat())

    def test_non_trends_scan_does_not_trigger_extra_google_requests(self):
        data = {"trends": {"ok": True}, "crowd_mood_seed": {"requested": False}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(crowd, "fetch_trends") as fetch:
                self.assertFalse(crowd.refresh_data_file(path))
            fetch.assert_not_called()

    def test_dashboard_crowd_card_uses_related_queries_and_trap_detector_keeps_legacy_field(self):
        source = Path("dashboard-main.js").read_text(encoding="utf-8")
        crowd_start = source.index("function renderCrowd(data) {")
        trap_start = source.index("function renderTrapDetector(data) {", crowd_start)
        crowd_render = source[crowd_start:trap_start]
        trap_end = source.index("\nfunction renderFlow", trap_start)
        trap_render = source[trap_start:trap_end]
        self.assertIn("data.crowd_mood || {}", crowd_render)
        self.assertIn('"now 1-d"', crowd_render)
        self.assertIn("now_1d_35_phrase_scan", crowd_render)
        self.assertNotIn("qh.valid_until_utc", crowd_render)
        self.assertNotIn("45 * 60 * 1000", crowd_render)
        self.assertNotIn("phrase_count === 35", crowd_render)
        self.assertIn("🔎 भीड़ के सवाल · Google Trends रुचि सूचकांक", crowd_render)
        self.assertIn("🔴 बाजार गिरने का डर", crowd_render)
        self.assertIn("Bearish सवाल", crowd_render)
        self.assertIn("“kya share market girega”", crowd_render)
        self.assertIn("🟢 बाजार ऊपर जाने की उम्मीद", crowd_render)
        self.assertIn("Bullish सवाल", crowd_render)
        self.assertIn("“kya share market upar jayega”", crowd_render)
        self.assertIn("Google Trends रुचि · Relative Index", crowd_render)
        self.assertNotIn("रुचि सूचकांक (NIFTY के सापेक्ष)", crowd_render)
        self.assertNotIn("data.trends || {}", crowd_render)
        self.assertIn("t.trap_combined_bearish_pct", trap_render)
        self.assertNotIn("t.valid_until_utc", trap_render)
        self.assertIn("t.source_data_time", trap_render)
        self.assertIn('(legacy.source_data_time || legacy.as_of) === t.source_data_time', trap_render)
        self.assertIn("t.trap_combined_bullish_pct", trap_render)
        trends_start = source.index("function renderTrends(t, combinedMood) {")
        trends_end = source.index("function renderContrarian(", trends_start)
        trends_render = source[trends_start:trends_end]
        self.assertIn("displayNeutralScore", trends_render)
        self.assertIn("displayBullScore", trends_render)
        self.assertIn("displayBearScore", trends_render)
        self.assertIn("trendSourceTime = t.source_data_time || t.as_of", trends_render)
        self.assertIn("const failed = !recovered && (!t.ok || !!t.stale || !sharedTrendsVisible);", trends_render)
        self.assertIn("function isRecoveredManualReadingVisible(reading, now = new Date())", source)
        self.assertIn("return now.getTime() < boundary;", source)
        self.assertIn("isRecoveredManualReadingVisible(t.recovered_reading)", crowd_render)
        self.assertIn("isRecoveredManualReadingVisible(t.recovered_reading)", trends_render)
        self.assertIn("सफल Manual scan की सुरक्षित ऐतिहासिक Reading", trends_render)
        self.assertIn("पुराने सफल 35-keyword scan के कुल bearish बनाम bullish हिस्से", trends_render)
        self.assertIn("अलग-अलग keyword values लॉग में उपलब्ध नहीं हैं", trends_render)
        self.assertIn("35 keywords · 10 groups", crowd_render)
        self.assertIn("combinedMood.combined_basis", trends_render)
        self.assertIn("renderTrends(crowdRenderData.trends, crowdRenderData.crowd_mood)", source)
        self.assertIn("data.trends || {}", trap_render)
        self.assertIn("t.trap_combined_bullish_pct", trap_render)
        self.assertIn("single_35_phrase_directional_scan", trap_render)
        self.assertIn("hasCombinedThreeWay", trends_render)
        self.assertIn("equal_weight_three_way_search_mix_and_question_interest", trends_render)
        self.assertNotIn("equal_weight_main_crowd_and_question_relative_interest", trap_render)
        self.assertNotIn("NEUTRAL खोज हिस्सा", crowd_render)


if __name__ == "__main__":
    unittest.main()
