import unittest
from unittest.mock import patch

import pandas as pd

import fetch_and_score


class CrowdMoodV2IsolationTests(unittest.TestCase):
    def _run_scan(self, fail_extra=False):
        bull = {
            "market rally", "market recovery", "nifty breakout", "stock market gains",
            "बाजार में तेजी", "शेयर बाजार में तेजी", "निफ्टी में तेजी", "बाजार में चढ़ाव",
            "nifty rally", "sensex rally", "bank nifty breakout", "stocks to buy",
            "सेंसेक्स में तेजी", "बैंक निफ्टी में तेजी", "निफ्टी ऊपर जाएगा", "शेयर खरीदने चाहिए",
            "stock market rally", "nifty record high", "sensex jumps", "share market tezi",
            "sensex ucchal", "market upar", "शेयर बाज़ार तेजी", "सेंसेक्स उछाल",
        }
        bear = {
            "market fall", "market crash", "market correction", "market sell-off",
            "बाजार में गिरावट", "शेयर बाजार में गिरावट", "निफ्टी में गिरावट", "बाजार में बिकवाली",
            "nifty correction", "sensex correction", "nifty sell on rise", "sensex crash",
            "निफ्टी में करेक्शन", "सेंसेक्स में करेक्शन", "तेजी पर बिकवाली", "सेंसेक्स में भारी गिरावट",
            "stock market crash", "nifty falls", "share market gir gaya", "sensex dhadam",
            "market girawat", "शेयर बाज़ार गिरावट", "सेंसेक्स धड़ाम",
        }
        class FakeTrendReq:
            _trinetra_response_probe = {}

            def build_payload(self, terms, timeframe, geo):
                self.terms = list(terms)

            def interest_over_time(self):
                if fail_extra and "stock market rally" in self.terms:
                    raise RuntimeError("simulated supplemental failure")
                stamp = pd.Timestamp.now(tz="UTC") - pd.Timedelta(minutes=1)
                index = [stamp - pd.Timedelta(minutes=2), stamp - pd.Timedelta(minutes=1), stamp]
                values = {"nifty": [100, 100, 100]}
                for term in self.terms:
                    if term == "nifty":
                        continue
                    level = 80 if term in bull else 40 if term in bear else 20
                    values[term] = [level, level, level]
                return pd.DataFrame(values, index=index)

        with patch("fetch_and_score._trinetra_trendreq", return_value=FakeTrendReq()):
            with patch("fetch_and_score.time.sleep"):
                return fetch_and_score._termux_24h_google_trends()

    def test_new_50_phrase_mood_reuses_33_and_fetches_only_17(self):
        result = self._run_scan()
        self.assertTrue(result["ok"])
        mood = result["crowd_mood_v2"]
        self.assertTrue(mood["ok"])
        self.assertEqual(mood["phrase_count"], 50)
        self.assertEqual((mood["bullish_phrase_count"], mood["bearish_phrase_count"], mood["neutral_phrase_count"]), (24, 23, 3))
        self.assertEqual(mood["legacy_phrases_reused"], 33)
        self.assertEqual(mood["additional_phrases_fetched"], 17)
        self.assertEqual(mood["additional_requests_completed"], 5)
        self.assertEqual(mood["request_groups_total"], 16)
        self.assertAlmostEqual(mood["bullish_pct"], 67.6, places=1)
        self.assertAlmostEqual(mood["bearish_pct"], 32.4, places=1)
        self.assertAlmostEqual(mood["neutral_search_share_pct"], 2.0, places=1)

    def test_original_main_score_trends_percentages_are_identical_when_extra_scan_fails(self):
        complete = self._run_scan()
        supplemental_failed = self._run_scan(fail_extra=True)
        for key in ("bull_score_pct", "bear_score_pct", "neutral_score_pct",
                    "crowd_bull_pct", "bull_sum_pct", "bear_sum_pct", "crowd_terms"):
            self.assertEqual(complete[key], supplemental_failed[key])

    def test_supplemental_failure_does_not_fail_original_trends(self):
        result = self._run_scan(fail_extra=True)
        self.assertTrue(result["ok"])
        self.assertFalse(result["crowd_mood_v2"]["ok"])

    def test_dashboard_crowd_card_uses_separate_field_and_trap_detector_keeps_legacy_field(self):
        from pathlib import Path

        source = Path("dashboard.html").read_text(encoding="utf-8")
        crowd_start = source.index("function renderCrowd(data) {")
        trap_start = source.index("function renderTrapDetector(data) {", crowd_start)
        crowd_render = source[crowd_start:trap_start]
        trap_end = source.index("\nfunction renderFlow", trap_start)
        trap_render = source[trap_start:trap_end]
        self.assertIn("data.crowd_mood || {}", crowd_render)
        self.assertNotIn("data.trends || {}", crowd_render)
        self.assertIn("data.trends || {}", trap_render)


if __name__ == "__main__":
    unittest.main()
