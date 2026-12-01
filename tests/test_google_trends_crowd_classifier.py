import unittest

from fetch_and_score import tq_dir


class GoogleTrendsCrowdClassifierTests(unittest.TestCase):
    def test_clear_directional_terms_are_classified(self):
        self.assertEqual(tq_dir("nifty rally"), "bull")
        self.assertEqual(tq_dir("sensex crash"), "bear")
        self.assertEqual(tq_dir("nifty teji"), "bull")
        self.assertEqual(tq_dir("nifty girawat"), "bear")
        self.assertEqual(tq_dir("निफ्टी में तेजी"), "bull")
        self.assertEqual(tq_dir("निफ्टी में गिरावट"), "bear")

    def test_ambiguous_intent_terms_are_not_directional(self):
        for phrase in ("nifty buy", "nifty sell", "nifty target",
                       "nifty high", "nifty low", "nifty prediction"):
            with self.subTest(phrase=phrase):
                self.assertEqual(tq_dir(phrase), "informational")

    def test_market_check_phrases_are_informational(self):
        for phrase in ("nifty today", "sensex live", "share market aaj",
                       "nifty aaj", "nifty option chain"):
            with self.subTest(phrase=phrase):
                self.assertEqual(tq_dir(phrase), "informational")

    def test_explicit_flat_phrases_are_neutral(self):
        self.assertEqual(tq_dir("nifty sideways"), "neutral")
        self.assertEqual(tq_dir("market flat"), "neutral")
        self.assertEqual(tq_dir("बाजार स्थिर"), "neutral")


if __name__ == "__main__":
    unittest.main()
