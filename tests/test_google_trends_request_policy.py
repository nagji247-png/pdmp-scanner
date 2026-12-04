import datetime as dt
import unittest

from fetch_and_score import (
    _clear_legacy_google_trends_relay_diagnostics,
    google_trends_cooldown_active,
    is_google_trends_rate_limited,
    next_google_trends_slot_time,
    should_run_asset_directional_diagnostics,
)


class GoogleTrendsRequestPolicyTests(unittest.TestCase):
    def test_phrase_diagnostics_run_only_in_1900_slot(self):
        self.assertTrue(should_run_asset_directional_diagnostics("1900"))
        for slot in ("0915", "1100", "1300", "", None):
            self.assertFalse(should_run_asset_directional_diagnostics(slot))

    def test_rate_limit_detection_covers_common_provider_messages(self):
        for message in (
            "HTTP 429", "Too many requests", "rate limit exceeded",
            "403 Forbidden", "404 Not Found", "Google sorry redirect",
            "unusual traffic CAPTCHA",
        ):
            with self.subTest(message=message):
                self.assertTrue(is_google_trends_rate_limited(message))
        self.assertFalse(is_google_trends_rate_limited("connection timeout"))

    def test_rate_limit_detection_handles_missing_error(self):
        self.assertFalse(is_google_trends_rate_limited(None))


    def test_429_cooldown_ends_at_next_scheduled_slot(self):
        # 09:30 IST is 04:00 UTC; next slot is 11:00 IST / 05:30 UTC.
        now = dt.datetime(2026, 12, 4, 4, 0, tzinfo=dt.timezone.utc)
        until = next_google_trends_slot_time(now)
        self.assertEqual(until, "2026-12-04T05:30:00+00:00")
        self.assertTrue(google_trends_cooldown_active(
            {"rate_limit_cooldown_until": until}, now
        ))
        self.assertFalse(google_trends_cooldown_active(
            {"rate_limit_cooldown_until": until},
            dt.datetime(2026, 12, 4, 5, 30, tzinfo=dt.timezone.utc),
        ))

    def test_429_after_last_daily_slot_waits_until_next_day_opening_slot(self):
        # 19:30 IST is 14:00 UTC; next slot is next day 09:15 IST.
        now = dt.datetime(2026, 12, 4, 14, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(
            next_google_trends_slot_time(now),
            "2026-12-05T03:45:00+00:00",
        )

    def test_legacy_relay_url_is_removed_from_saved_diagnostic_reason(self):
        record = {
            "reason": "404 at https://trinetra-google-trends.suncity247.workers.dev/proxy?url=x",
            "directional_query_diagnostic": {
                "reason": "google-trends-relay returned 404",
            },
        }
        cleaned = _clear_legacy_google_trends_relay_diagnostics(record)
        self.assertNotIn("workers.dev", cleaned["reason"])
        self.assertNotIn("google-trends-relay", cleaned["directional_query_diagnostic"]["reason"])
        self.assertIn("पुराना Cloudflare relay", cleaned["reason"])


if __name__ == "__main__":
    unittest.main()
