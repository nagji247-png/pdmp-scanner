from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from fetch_and_score import INDEXES, fetch_news_snapshot, headline_score, news_refresh_due, select_news_headlines


class NewsFetchCacheTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 11, 17, 13, 30, tzinfo=timezone.utc)
        self.published = (self.now - timedelta(hours=3)).isoformat().replace("+00:00", "Z")
        self.headlines = [{
            "title": "Nifty market rally continues",
            "source": "Example News",
            "link": "https://example.invalid/story",
            "score": 1,
            "age_h": 0.5,
            "published_at": self.published,
        }]


    def test_positive_market_language_is_classified(self):
        self.assertEqual(headline_score("Nifty soars as banking shares outperform; advances continue"), 5)

    def test_cached_positive_headline_uses_current_sentiment_vocabulary(self):
        self.assertEqual(headline_score("BFSI Weight in Nifty 50 Rises to 38.1%"), 1)

    def test_weight_noun_is_not_misclassified_as_bearish_weigh_verb(self):
        self.assertEqual(headline_score("BFSI Weight in Nifty 50 Rises to 38.1%"), 1)
        self.assertEqual(headline_score("Higher interest costs weigh on bank shares"), -1)

    def test_index_news_queries_cover_each_index_and_related_shares(self):
        self.assertIn("Nifty 50 stocks", INDEXES["NIFTY"][1])
        self.assertIn("Nifty 50 companies", INDEXES["NIFTY"][1])
        self.assertIn("Sensex stocks", INDEXES["SENSEX"][1])
        self.assertIn("BSE 30 companies", INDEXES["SENSEX"][1])
        self.assertIn("Bank Nifty stocks", INDEXES["BANKNIFTY"][1])
        self.assertIn("banking shares India", INDEXES["BANKNIFTY"][1])

    def test_card_headlines_are_capped_at_eight_without_padding(self):
        headlines = [
            {
                "title": f"Headline {i}",
                "published_at": (self.now - timedelta(hours=i)).isoformat().replace("+00:00", "Z"),
            }
            for i in range(15)
        ]
        selected = select_news_headlines(headlines, self.now)
        self.assertEqual(len(selected), 8)
        self.assertEqual(selected[0]["title"], "Headline 0")
        self.assertEqual(selected[-1]["title"], "Headline 7")
        self.assertEqual(select_news_headlines(headlines[:5], self.now), headlines[:5])

    def test_card_display_keeps_older_and_undated_news_when_recent_items_are_few(self):
        headlines = [
            {"title": "Fresh", "published_at": (self.now - timedelta(hours=2)).isoformat()},
            {"title": "At 24 hours", "published_at": (self.now - timedelta(hours=24)).isoformat()},
            {"title": "Two days old", "published_at": (self.now - timedelta(hours=48)).isoformat()},
            {"title": "Unknown timestamp"},
        ]
        selected = select_news_headlines(headlines, self.now)
        self.assertEqual(
            [item["title"] for item in selected],
            ["Fresh", "At 24 hours", "Two days old", "Unknown timestamp"],
        )

    def test_recent_attempt_reuses_headlines_without_another_rss_request(self):
        previous = {
            "news_fetch_attempted_at": (self.now - timedelta(minutes=20)).isoformat(),
            "headlines": self.headlines,
        }
        with patch("fetch_and_score.fetch_news") as fetch:
            snapshot = fetch_news_snapshot("nifty news", previous, self.now)
        fetch.assert_not_called()
        self.assertEqual(snapshot["status"], "cached")
        self.assertEqual(snapshot["headlines"][0]["age_h"], 3.0)
        self.assertEqual(snapshot["headlines"][0]["published_at"], self.published)
        self.assertEqual(snapshot["headlines"][0]["score"], 2)
        self.assertEqual(snapshot["attempted_at"], previous["news_fetch_attempted_at"])

    def test_rate_limit_preserves_previous_headlines_with_original_age(self):
        previous = {
            "news_fetch_attempted_at": (self.now - timedelta(hours=1)).isoformat(),
            "headlines": self.headlines,
        }
        with patch("fetch_and_score.fetch_news", side_effect=RuntimeError("429 Too Many Requests")):
            snapshot = fetch_news_snapshot("nifty news", previous, self.now)
        self.assertEqual(snapshot["status"], "refresh_failed_using_cached_headlines")
        self.assertEqual(snapshot["headlines"][0]["age_h"], 3.0)
        self.assertEqual(snapshot["headlines"][0]["published_at"], self.published)
        self.assertEqual(snapshot["attempted_at"], "2026-11-17T13:30:00Z")
        self.assertIn("429", snapshot["error"])

    def test_thin_primary_result_triggers_two_fallback_searches_and_combines_news(self):
        extra_one = dict(self.headlines[0], title="Nifty 50 banks gain after policy update",
                         published_at=(self.now - timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
                         age_h=1.0)
        extra_two = dict(self.headlines[0], title="Nifty 50 stocks see fresh buying interest",
                         published_at=(self.now - timedelta(hours=2)).isoformat().replace("+00:00", "Z"),
                         age_h=2.0)
        with patch("fetch_and_score.fetch_news", side_effect=[self.headlines, [extra_one], [extra_two]]) as fetch:
            snapshot = fetch_news_snapshot(
                "nifty news", {}, self.now,
                extra_queries=["nifty market today", "nifty stocks news"],
            )
        self.assertEqual(fetch.call_count, 3)
        self.assertEqual(snapshot["status"], "fresh")
        self.assertEqual(len(snapshot["headlines"]), 3)
        self.assertEqual(snapshot["headlines"][0]["title"], extra_one["title"])

    def test_stale_majority_triggers_fallback_even_when_primary_feed_is_long(self):
        old_items = [
            dict(self.headlines[0], title="Old " + ["amber comet archive", "birch canyon ledger", "copper desert journal", "dawn forest report", "ember glacier record", "frost harbor review", "granite island bulletin", "hazel jungle digest", "ivory kettle memo", "jade lantern update", "khaki meadow brief", "linen mountain dispatch"][i],
                 published_at=(self.now - timedelta(hours=30 + i)).isoformat().replace("+00:00", "Z"),
                 age_h=30 + i)
            for i in range(12)
        ]
        recent = [
            dict(self.headlines[0], title="Recent " + ["silver river update", "violet window signal", "marble ocean notice"][i],
                 published_at=(self.now - timedelta(hours=i + 1)).isoformat().replace("+00:00", "Z"),
                 age_h=i + 1)
            for i in range(3)
        ]
        fallback = [
            dict(self.headlines[0], title="Fallback " + ["copper mountain bulletin", "crystal garden release", "velvet engine summary", "willow planet note", "yellow zebra analysis"][i],
                 published_at=(self.now - timedelta(hours=i + 4)).isoformat().replace("+00:00", "Z"),
                 age_h=i + 4)
            for i in range(5)
        ]
        with patch("fetch_and_score.fetch_news", side_effect=[old_items + recent, fallback]) as fetch:
            snapshot = fetch_news_snapshot(
                "nifty news", {}, self.now,
                extra_queries=["focused fallback", "second fallback"],
            )
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(snapshot["status"], "fresh")
        self.assertEqual(sum(1 for h in snapshot["headlines"] if h["age_h"] <= 24), 8)

    def test_fallback_stops_after_eight_recent_headlines(self):
        primary = [
            dict(self.headlines[0], title="Primary " + ["amber market signal", "birch share outlook", "copper bank report", "dawn index update", "ember trade summary", "frost finance brief"][i],
                 published_at=(self.now - timedelta(hours=i + 1)).isoformat().replace("+00:00", "Z"),
                 age_h=i + 1)
            for i in range(6)
        ]
        fallback = [
            dict(self.headlines[0], title="Fallback " + ["cobalt river shares", "violet forest futures"][i],
                 published_at=(self.now - timedelta(hours=i + 7)).isoformat().replace("+00:00", "Z"),
                 age_h=i + 7)
            for i in range(2)
        ]
        with patch("fetch_and_score.fetch_news", side_effect=[primary, fallback]) as fetch:
            fetch_news_snapshot("nifty news", {}, self.now,
                                extra_queries=["focused fallback", "second fallback"])
        self.assertEqual(fetch.call_count, 2)

    def test_sufficient_recent_primary_result_skips_fallback_searches(self):
        categories = ["market", "bank", "stocks", "shares", "index", "futures", "options", "trading"]
        markers = ["alpha", "beta", "gamma", "delta", "epsilon", "zeta", "theta", "omega"]
        primary = [
            dict(self.headlines[0], title=f"Nifty {categories[i]} headline {markers[i]}",
                 published_at=(self.now - timedelta(minutes=i + 1)).isoformat().replace("+00:00", "Z"),
                 age_h=0.1)
            for i in range(8)
        ]
        with patch("fetch_and_score.fetch_news", return_value=primary) as fetch:
            snapshot = fetch_news_snapshot(
                "nifty news", {}, self.now,
                extra_queries=["fallback one", "fallback two"],
            )
        fetch.assert_called_once_with("nifty news")
        self.assertEqual(len(snapshot["headlines"]), 8)

    def test_failed_fetch_without_previous_headlines_remains_unavailable(self):
        previous = {
            "news_fetch_attempted_at": (self.now - timedelta(hours=1)).isoformat(),
            "headlines": [],
        }
        with patch("fetch_and_score.fetch_news", side_effect=RuntimeError("429 Too Many Requests")):
            snapshot = fetch_news_snapshot("silver news", previous, self.now)
        self.assertEqual(snapshot["status"], "unavailable")
        self.assertEqual(snapshot["headlines"], [])

    def test_refresh_is_due_after_cooldown_or_without_valid_attempt_timestamp(self):
        recent = {"news_fetch_attempted_at": (self.now - timedelta(minutes=20)).isoformat()}
        old = {"news_fetch_attempted_at": (self.now - timedelta(minutes=31)).isoformat()}
        invalid = {"news_fetch_attempted_at": "not-a-timestamp"}
        self.assertFalse(news_refresh_due(recent, self.now))
        self.assertTrue(news_refresh_due(old, self.now))
        self.assertTrue(news_refresh_due(invalid, self.now))
        self.assertTrue(news_refresh_due({}, self.now))


if __name__ == "__main__":
    unittest.main()
