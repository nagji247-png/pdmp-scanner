import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

import crowd_mood_v2 as crowd


class CrowdMoodV2IsolationTests(unittest.TestCase):
    def _seed_and_extras(self):
        old_terms = crowd.fas.BULL_TERMS + crowd.fas.BEAR_TERMS + crowd.fas.NEUTRAL_TERMS
        seed_terms = []
        for term in old_terms:
            level = 80 if term in crowd.fas.BULL_TERMS else 40 if term in crowd.fas.BEAR_TERMS else 20
            seed_terms.append({"term": term, "now": level})
        stamp = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)
        seed = {
            "requested": True, "ok": True,
            "source_data_time": stamp.isoformat(),
            "terms": seed_terms,
        }
        approved = list(dict.fromkeys(crowd.BULL_TERMS + crowd.BEAR_TERMS + crowd.NEUTRAL_TERMS))
        missing = [term for term in approved if term not in {x["term"] for x in seed_terms}]
        extras = {
            term: 80 if term in crowd.BULL_TERMS else 40 if term in crowd.BEAR_TERMS else 20
            for term in missing
        }
        return seed, extras, [stamp] * ((len(missing) + 3) // 4)

    def test_35_phrase_formula_reuses_24_and_fetches_11(self):
        seed, extras, stamps = self._seed_and_extras()
        result = crowd.build_crowd_mood_payload(seed, extras, stamps)
        self.assertTrue(result["ok"])
        self.assertEqual(result["phrase_count"], 35)
        self.assertEqual((result["bullish_phrase_count"], result["bearish_phrase_count"], result["neutral_phrase_count"]), (16, 16, 3))
        self.assertEqual(result["legacy_phrases_reused"], 24)
        self.assertEqual(result["additional_phrases_fetched"], 11)
        self.assertAlmostEqual(result["bullish_pct"], 66.7, places=1)
        self.assertAlmostEqual(result["bearish_pct"], 33.3, places=1)
        self.assertAlmostEqual(result["neutral_search_share_pct"], 3.0, places=1)
        self.assertGreater(dt.datetime.fromisoformat(result["valid_until_utc"]), dt.datetime.now(dt.timezone.utc))

    def test_crowd_mood_expires_at_next_scheduled_ist_slot(self):
        before_morning = dt.datetime(2026, 12, 8, 2, 1, tzinfo=dt.timezone.utc)  # 07:31 IST
        self.assertEqual(
            crowd.next_crowd_mood_slot_utc(before_morning),
            dt.datetime(2026, 12, 8, 4, 0, tzinfo=dt.timezone.utc),  # 09:30 IST
        )
        after_last_slot = dt.datetime(2026, 12, 8, 15, 1, tzinfo=dt.timezone.utc)  # 20:31 IST
        self.assertEqual(
            crowd.next_crowd_mood_slot_utc(after_last_slot),
            dt.datetime(2026, 12, 9, 2, 0, tzinfo=dt.timezone.utc),  # next day 07:30 IST
        )

    def test_no_directional_interest_fails_closed(self):
        seed, extras, stamps = self._seed_and_extras()
        for term in crowd.BULL_TERMS + crowd.BEAR_TERMS:
            if term in extras:
                extras[term] = 0
        for item in seed["terms"]:
            if item["term"] in crowd.BULL_TERMS + crowd.BEAR_TERMS:
                item["now"] = 0
        with self.assertRaises(ValueError):
            crowd.build_crowd_mood_payload(seed, extras, stamps)

    def test_one_sided_directional_interest_can_show_a_100_percent_bias(self):
        seed, extras, stamps = self._seed_and_extras()
        for term in crowd.BEAR_TERMS:
            if term in extras:
                extras[term] = 0
        for item in seed["terms"]:
            if item["term"] in crowd.BEAR_TERMS:
                item["now"] = 0
        result = crowd.build_crowd_mood_payload(seed, extras, stamps)
        self.assertEqual(result["bullish_pct"], 100.0)
        self.assertEqual(result["bearish_pct"], 0.0)
        self.assertEqual(result["state"], "EXTREMELY BULLISH")

    def test_extra_terms_are_fetched_in_three_anchor_relative_groups(self):
        seed, extras, stamps = self._seed_and_extras()
        class FakeTrendReq:
            _trinetra_response_probe = {}
            batches = []

            def build_payload(self, terms, timeframe, geo):
                self.terms = list(terms)
                self.batches.append(list(terms))

            def interest_over_time(self):
                stamp = pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=1)
                index = [stamp - pd.Timedelta(minutes=2), stamp - pd.Timedelta(minutes=1), stamp]
                values = {"nifty": [100, 100, 100]}
                for term in self.terms:
                    if term != "nifty":
                        values[term] = [50, 50, 50]
                return pd.DataFrame(values, index=index)

        approved = list(dict.fromkeys(crowd.BULL_TERMS + crowd.BEAR_TERMS + crowd.NEUTRAL_TERMS))
        seed_set = {x["term"] for x in seed["terms"]}
        missing = [term for term in approved if term not in seed_set]
        with patch("fetch_and_score._trinetra_trendreq", return_value=FakeTrendReq()):
            with patch("fetch_and_score.time.sleep"):
                weights, times = crowd.fetch_extra_phrase_weights(missing)
        self.assertEqual(len(weights), 11)
        self.assertEqual(len(times), 3)
        self.assertEqual(len(FakeTrendReq.batches), 3)
        self.assertTrue(all(len(batch) <= 5 and batch[0] == "nifty" for batch in FakeTrendReq.batches))

    def test_supplemental_failure_only_changes_crowd_mood_not_legacy_trends(self):
        seed, _, _ = self._seed_and_extras()
        original_trends = {"ok": True, "bull_score_pct": 41.2, "bear_score_pct": 38.8, "neutral_score_pct": 20.0}
        data = {"trends": original_trends, "crowd_mood_seed": seed, "crowd_mood": {"ok": False}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(crowd, "fetch_extra_phrase_weights", side_effect=RuntimeError("429")):
                self.assertTrue(crowd.refresh_data_file(path))
            updated = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(updated["trends"], original_trends)
        self.assertFalse(updated["crowd_mood"]["ok"])
        self.assertFalse(updated["crowd_mood_seed"]["requested"])

    def test_non_trends_scan_does_not_trigger_extra_google_requests(self):
        data = {"trends": {"ok": True}, "crowd_mood_seed": {"requested": False}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(crowd, "fetch_extra_phrase_weights") as fetch:
                self.assertFalse(crowd.refresh_data_file(path))
            fetch.assert_not_called()

    def test_dashboard_crowd_card_uses_separate_field_and_trap_detector_keeps_legacy_field(self):
        source = Path("dashboard.html").read_text(encoding="utf-8")
        crowd_start = source.index("function renderCrowd(data) {")
        trap_start = source.index("function renderTrapDetector(data) {", crowd_start)
        crowd_render = source[crowd_start:trap_start]
        trap_end = source.index("\nfunction renderFlow", trap_start)
        trap_render = source[trap_start:trap_end]
        self.assertIn("data.crowd_mood || {}", crowd_render)
        self.assertIn('now_1d_anchor_relative_35_phrase_crowd_only', crowd_render)
        self.assertIn("t.phrase_count === 35", crowd_render)
        self.assertNotIn("data.trends || {}", crowd_render)
        self.assertIn("data.trends || {}", trap_render)


if __name__ == "__main__":
    unittest.main()
