import datetime as dt
import unittest
from unittest.mock import patch

from fetch_and_score import (
    _clear_legacy_google_trends_relay_diagnostics,
    fetch_trends,
    google_trends_cooldown_active,
    is_google_trends_rate_limited,
    next_google_trends_slot_time,
    should_run_asset_directional_diagnostics,
)


class GoogleTrendsRequestPolicyTests(unittest.TestCase):
    def test_response_hook_records_retry_after_without_sensitive_response_data(self):
        from fetch_and_score import _google_trends_response_hook, _google_trends_response_note

        class Response:
            status_code = 429
            headers = {
                "Retry-After": "120",
                "Date": "Sat, 05 Dec 2026 03:00:00 GMT",
                "Content-Type": "text/html",
                "Server": "Google Frontend",
                "Set-Cookie": "private-cookie=secret",
            }
            text = "private response body"

        probe = {}
        returned = _google_trends_response_hook(probe)(Response())
        note = _google_trends_response_note(probe)
        self.assertEqual(returned.status_code, 429)
        self.assertIn("http_status=429", note)
        self.assertIn("retry_after=120", note)
        self.assertIn("content_type=text/html", note)
        self.assertNotIn("private-cookie", note)
        self.assertNotIn("private response body", note)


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


    def test_fetch_trends_uses_historical_hourly_one_day_route_first(self):
        valid = {
            "ok": True, "bull_score_pct": 55.0, "bear_score_pct": 25.0,
            "neutral_score_pct": 20.0, "today_basis": "now_1d_anchor_relative",
        }
        with patch("fetch_and_score._trends_once", return_value=valid) as hourly, \
             patch("fetch_and_score._trends_related_queries") as related:
            result = fetch_trends()
        self.assertTrue(result["ok"])
        self.assertFalse(result["fallback_used"])
        hourly.assert_called_once_with(timeframe="now 1-d", recent_points=24)
        related.assert_not_called()

    def test_fetch_trends_uses_next_historical_route_after_non_rate_limit_error(self):
        valid = {
            "ok": True, "bull_score_pct": 50.0, "bear_score_pct": 30.0,
            "neutral_score_pct": 20.0, "today_basis": "now_7-d_anchor_relative",
        }
        with patch("fetch_and_score._trends_once", side_effect=[ValueError("empty hourly"), valid]) as hourly, \
             patch("fetch_and_score._trends_related_queries") as related:
            result = fetch_trends()
        self.assertTrue(result["ok"])
        self.assertTrue(result["fallback_used"])
        self.assertEqual([call.kwargs["timeframe"] for call in hourly.call_args_list], ["now 1-d", "now 7-d"])
        related.assert_not_called()

    def test_fetch_trends_stops_immediately_on_google_429_and_keeps_stage(self):
        error = "Google Trends stage=base_build_payload: Google returned HTTP 429"
        with patch("fetch_and_score._trends_once", side_effect=RuntimeError(error)) as hourly, \
             patch("fetch_and_score._trends_related_queries") as related:
            result = fetch_trends()
        self.assertFalse(result["ok"])
        self.assertEqual(result["failed_route"], "hourly_1d")
        self.assertIn("stage=base_build_payload", result["error"])
        self.assertIn("HTTP 429", result["error"])
        hourly.assert_called_once()
        related.assert_not_called()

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
