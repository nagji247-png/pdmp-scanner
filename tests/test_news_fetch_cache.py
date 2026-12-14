from datetime import datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from fetch_and_score import (
    INDEXES,
    MARKET_NEWS_TOPICS,
    NEWS_FETCH_COOLDOWN_MINUTES,
    NEWS_HEADLINE_LIMIT,
    fetch_market_news,
    fetch_news_snapshot,
    headline_score,
    news_refresh_due,
    select_news_headlines,
    weighted_score,
)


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

    def test_reference_news_limits_are_preserved(self):
        self.assertEqual(NEWS_FETCH_COOLDOWN_MINUTES, 45)
        self.assertEqual(NEWS_HEADLINE_LIMIT, 12)

    def test_reference_headline_vocabulary_and_negation_are_used(self):
        self.assertEqual(
            headline_score("Nifty rally as banking shares gain; upgrade recommendation"),
            5,
        )
        self.assertEqual(
            headline_score("Nifty soars as shares outperform; advances continue"),
            0,
        )
        self.assertEqual(headline_score("BFSI Weight in Nifty 50 Rises to 38.1%"), 0)
        self.assertEqual(headline_score("Costs weigh on bank shares"), -1)
        self.assertEqual(headline_score("Nifty fails to rally"), -2)

    def test_index_news_queries_match_original_python_reference_exactly(self):
        self.assertEqual(
            INDEXES["NIFTY"][1],
            '"Nifty 50" OR Nifty index OR Nifty 50 stocks India',
        )
        self.assertEqual(
            INDEXES["SENSEX"][1],
            '"BSE Sensex" OR Sensex index India',
        )
        self.assertEqual(
            INDEXES["BANKNIFTY"][1],
            '"Bank Nifty" OR Nifty Bank index OR banking index India',
        )

    def test_card_headlines_keep_newest_feed_order_and_reference_limit(self):
        headlines = [
            {
                "title": f"Headline {i}",
                "published_at": (self.now - timedelta(hours=i)).isoformat().replace("+00:00", "Z"),
            }
            for i in range(15)
        ]
        selected = select_news_headlines(headlines)
        self.assertEqual(len(selected), 12)
        self.assertEqual(selected[0]["title"], "Headline 0")
        self.assertEqual(selected[-1]["title"], "Headline 11")
        self.assertEqual(select_news_headlines(headlines[:5]), headlines[:5])

    def test_card_display_does_not_apply_a_hard_age_cutoff_or_reorder(self):
        headlines = [
            {"title": "Fresh", "age_h": 2},
            {"title": "Two days old", "age_h": 48},
            {"title": "Undated", "age_h": None},
        ]
        self.assertEqual(select_news_headlines(headlines), headlines)

    def test_production_score_uses_source_and_recency_weights_then_multiplies_by_five(self):
        heads = [
            {"score": 2, "source": "Reuters", "age_h": 6},
            {"score": -1, "source": "Unknown Publisher", "age_h": 24},
        ]
        self.assertEqual(weighted_score(heads), 5.7)

    def test_recent_attempt_reuses_cached_headlines_without_rewriting_sentiment(self):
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
        self.assertEqual(snapshot["headlines"][0]["score"], 1)
        self.assertEqual(snapshot["attempted_at"], previous["news_fetch_attempted_at"])

    def test_rate_limit_preserves_previous_headlines_with_original_publisher_timestamp(self):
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

    def test_reference_fetch_uses_only_the_primary_query(self):
        with patch("fetch_and_score.fetch_news", return_value=self.headlines) as fetch:
            snapshot = fetch_news_snapshot("nifty news", {}, self.now)
        fetch.assert_called_once_with("nifty news")
        self.assertEqual(snapshot["status"], "fresh")
        self.assertEqual(snapshot["headlines"], self.headlines)

    def test_failed_fetch_without_previous_headlines_remains_unavailable(self):
        previous = {
            "news_fetch_attempted_at": (self.now - timedelta(hours=1)).isoformat(),
            "headlines": [],
        }
        with patch("fetch_and_score.fetch_news", side_effect=RuntimeError("429 Too Many Requests")):
            snapshot = fetch_news_snapshot("silver news", previous, self.now)
        self.assertEqual(snapshot["status"], "unavailable")
        self.assertEqual(snapshot["headlines"], [])

    def test_refresh_is_due_only_after_reference_45_minute_cooldown(self):
        recent = {"news_fetch_attempted_at": (self.now - timedelta(minutes=20)).isoformat()}
        before = {"news_fetch_attempted_at": (self.now - timedelta(minutes=44)).isoformat()}
        due = {"news_fetch_attempted_at": (self.now - timedelta(minutes=45)).isoformat()}
        invalid = {"news_fetch_attempted_at": "not-a-timestamp"}
        self.assertFalse(news_refresh_due(recent, self.now))
        self.assertFalse(news_refresh_due(before, self.now))
        self.assertTrue(news_refresh_due(due, self.now))
        self.assertTrue(news_refresh_due(invalid, self.now))
        self.assertTrue(news_refresh_due({}, self.now))

    def test_market_news_uses_reference_topic_queries_and_per_headline_labels(self):
        feeds = []
        for i, (topic, _query) in enumerate(MARKET_NEWS_TOPICS):
            feeds.append([{
                "title": f"Nifty market rally story {i}",
                "source": "Reuters",
                "link": f"https://example.invalid/{i}",
                "score": 2 if i % 2 == 0 else -2,
                "age_h": float(i),
            }])
        with patch("fetch_and_score.fetch_news", side_effect=feeds) as fetch:
            result = fetch_market_news()
        self.assertEqual(fetch.call_count, len(MARKET_NEWS_TOPICS))
        self.assertEqual(len(result["items"]), len(MARKET_NEWS_TOPICS))
        self.assertEqual(result["items"][0]["impact"], "सकारात्मक असर")
        self.assertEqual(result["items"][1]["impact"], "नकारात्मक असर")
        self.assertTrue(all("score" in item and "impact" in item for item in result["items"]))
        self.assertNotIn("weighted_score", result)


if __name__ == "__main__":
    unittest.main()
