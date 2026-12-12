import unittest

import pandas as pd

from google_trends_phone_test import publish_crowd_mood as crowd_publisher
from unittest.mock import patch

from fetch_and_score import (
    _clear_legacy_google_trends_relay_diagnostics,
    fetch_trends,
    is_google_trends_rate_limited,
    should_persist_google_trends_cooldown,
    should_run_asset_directional_diagnostics,
    should_refresh_asset_search,
    _google_trends_request_throttle as _google_trends_request_throttle_for_test,
)


class GoogleTrendsRequestPolicyTests(unittest.TestCase):
    def test_google_http_get_and_post_share_fixed_15_second_throttle(self):
        import requests
        from unittest.mock import Mock

        calls = []

        def fake_request(session, method, url, *args, **kwargs):
            calls.append((method.upper(), url))
            response = Mock()
            response.status_code = 200
            return response

        @_google_trends_request_throttle_for_test
        def perform_requests():
            session = requests.Session()
            session.post("https://trends.google.com/trends/api/explore", data={})
            session.get("https://trends.google.com/trends/api/widgetdata/multiline", params={})
            session.get("https://example.com/not-google")
            return True

        with patch("requests.sessions.Session.request", new=fake_request):
            with patch("fetch_and_score.time.sleep") as sleep_mock:
                with patch("fetch_and_score.random.uniform") as gap_mock:
                    self.assertTrue(perform_requests())

        self.assertEqual([item[0] for item in calls], ["POST", "GET", "GET"])
        self.assertEqual(sleep_mock.call_count, 1)
        wait_seconds = sleep_mock.call_args.args[0]
        self.assertAlmostEqual(wait_seconds, 15.0, places=3)
        gap_mock.assert_not_called()

    def test_fifteen_minute_budget_is_checked_after_scan_finishes(self):
        import requests

        clock = [0.0]

        @_google_trends_request_throttle_for_test
        def slow_scan():
            clock[0] = 901.0
            return {"ok": True}

        with patch("fetch_and_score.time.monotonic", side_effect=lambda: clock[0]):
            with self.assertRaises(requests.exceptions.Timeout) as raised:
                slow_scan()

        self.assertIn("15-minute total scan budget", str(raised.exception))

    def test_google_http_429_retries_exactly_once_after_two_minutes(self):
        import requests
        from unittest.mock import Mock

        calls = []
        clock = [0.0]

        def fake_request(session, method, url, *args, **kwargs):
            calls.append((method.upper(), url))
            response = Mock()
            response.status_code = 429
            return response

        def fake_sleep(seconds):
            clock[0] += seconds

        @_google_trends_request_throttle_for_test
        def perform_requests():
            session = requests.Session()
            session.post("https://trends.google.com/trends/api/explore", data={})

        with patch("requests.sessions.Session.request", new=fake_request):
            with patch("fetch_and_score.time.monotonic", side_effect=lambda: clock[0]):
                with patch("fetch_and_score.time.sleep", side_effect=fake_sleep):
                    with patch("fetch_and_score.random.uniform") as gap_mock:
                        with self.assertRaises(requests.exceptions.HTTPError) as raised:
                            perform_requests()

        self.assertEqual(len(calls), 2)
        self.assertEqual(clock[0], 120.0)
        self.assertIn("one retry at 2 minutes", str(raised.exception))
        gap_mock.assert_not_called()

    def test_independent_scheduler_disables_automatic_429_retry(self):
        import requests
        from unittest.mock import Mock

        calls = []

        def fake_request(session, method, url, *args, **kwargs):
            calls.append(url)
            response = Mock()
            response.status_code = 429
            response.headers = {}
            return response

        @_google_trends_request_throttle_for_test
        def perform_requests():
            return requests.Session().get("https://trends.google.com/trends/api/explore")

        with patch.dict("os.environ", {"TRENDS_NO_RETRY": "1"}):
            with patch("requests.sessions.Session.request", new=fake_request):
                with patch("fetch_and_score.time.sleep") as sleep_mock:
                    with self.assertRaises(requests.exceptions.HTTPError) as raised:
                        perform_requests()

        self.assertEqual(len(calls), 1)
        self.assertIn("automatic retry disabled", str(raised.exception))
        sleep_mock.assert_not_called()

    def test_google_http_429_honors_retry_after_header(self):
        import requests
        from unittest.mock import Mock

        calls = []
        clock = [0.0]

        def fake_request(session, method, url, *args, **kwargs):
            calls.append((method.upper(), url))
            response = Mock()
            response.status_code = 429 if len(calls) == 1 else 200
            response.headers = {"Retry-After": "45"} if len(calls) == 1 else {}
            return response

        def fake_sleep(seconds):
            clock[0] += seconds

        @_google_trends_request_throttle_for_test
        def perform_requests():
            return requests.Session().get("https://trends.google.com/trends/api/explore")

        with patch("requests.sessions.Session.request", new=fake_request):
            with patch("fetch_and_score.time.monotonic", side_effect=lambda: clock[0]):
                with patch("fetch_and_score.time.sleep", side_effect=fake_sleep):
                    result = perform_requests()

        self.assertEqual(result.status_code, 200)
        self.assertEqual(len(calls), 2)
        self.assertEqual(clock[0], 45.0)

    def test_pdmp_disables_secondary_asset_trends_batches(self):
        self.assertFalse(should_refresh_asset_search(True, "workflow_dispatch"))
        self.assertFalse(should_refresh_asset_search(True, "schedule"))
        self.assertFalse(should_refresh_asset_search(False, "workflow_dispatch"))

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


    def test_optional_asset_phrase_diagnostics_are_disabled_for_all_slots(self):
        for slot in ("0730", "0930", "1130", "1330", "1500", "2030", "1900", "", None):
            with self.subTest(slot=slot):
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


    def test_429_never_persists_a_next_slot_cooldown(self):
        for event_name in ("schedule", "workflow_dispatch", "repository_dispatch"):
            with self.subTest(event_name=event_name):
                self.assertFalse(
                    should_persist_google_trends_cooldown(
                        event_name, "Google returned HTTP 429 Too Many Requests"
                    )
                )

    def test_crowd_publisher_uses_same_termux_keyword_lists_and_classifier(self):
        self.assertEqual(len(crowd_publisher.BULL_TERMS), 16)
        self.assertEqual(len(crowd_publisher.BEAR_TERMS), 16)
        self.assertEqual(len(crowd_publisher.NEUTRAL_TERMS), 3)
        self.assertEqual(crowd_publisher.ANCHOR, "nifty")
        self.assertEqual(crowd_publisher.termux_direction("market rally"), "bull")
        self.assertEqual(crowd_publisher.termux_direction("market crash"), "bear")
        self.assertEqual(crowd_publisher.termux_direction("nifty today"), "neutral")
        self.assertEqual(crowd_publisher.EXPECTED_GROUP_COUNT, 10)
        self.assertEqual(crowd_publisher.EXPECTED_KEYWORD_COUNT, 35)

    def test_fetch_trends_uses_exact_termux_10_group_35_keyword_24h_formula(self):
        now = pd.Timestamp.now(tz="UTC").floor("min")
        calls = []

        class FakeTrendReq:
            _trinetra_response_probe = {}

            def build_payload(self, terms, **kwargs):
                calls.append((list(terms), kwargs.get("timeframe"), kwargs.get("geo")))
                self.terms = list(terms)

            def interest_over_time(self):
                values = {"nifty": [100, 100, 100]}
                for term in self.terms:
                    lowered = term.lower()
                    if any(word in lowered for word in ("rally", "breakout", "तेजी", "ऊपर", "buy")):
                        value = 40
                    elif any(word in lowered for word in ("fall", "crash", "correction", "गिरावट", "बिकवाली")):
                        value = 25
                    else:
                        value = 15
                    values[term] = [value, value, value]
                if "sensex" in self.terms:
                    values["sensex"] = [100, 100, 100]
                return pd.DataFrame(
                    values,
                    index=pd.DatetimeIndex([now - pd.Timedelta(hours=2),
                                            now - pd.Timedelta(hours=1), now]),
                )

        with patch("fetch_and_score._trinetra_trendreq", return_value=FakeTrendReq()), \
             patch("fetch_and_score.time.sleep"):
            result = fetch_trends()

        self.assertTrue(result["ok"], result)
        self.assertEqual(len(calls), 10)
        self.assertTrue(all(timeframe == "now 1-d" and geo == "IN"
                            for _, timeframe, geo in calls))
        self.assertEqual(calls[0][0], ["nifty", "sensex"])
        self.assertTrue(all(terms[0] == "nifty" for terms, _, _ in calls[1:]))
        self.assertEqual(result["search_groups"]["keywords"], 35)
        self.assertEqual(result["search_groups"]["requests_completed"], 10)
        self.assertEqual(len(result["crowd_terms"]), 35)
        self.assertEqual(sum(item["dir"] == "bull" for item in result["crowd_terms"]), 16)
        self.assertEqual(sum(item["dir"] == "bear" for item in result["crowd_terms"]), 16)
        self.assertEqual(sum(item["dir"] == "neutral" for item in result["crowd_terms"]), 3)
        self.assertNotIn("unclassified", {item["dir"] for item in result["crowd_terms"]})
        self.assertEqual(result["today_basis"], "now_1d_anchor_relative")
        self.assertFalse(result["fallback_used"])

    def test_fetch_trends_rejects_non_35_keyword_or_non_10_group_result(self):
        bad = {
            "ok": True,
            "search_groups": {"groups": 11, "keywords": 40, "requests_completed": 11},
            "crowd_terms": ([{"dir": "bull"}] * 16 + [{"dir": "bear"}] * 16 + [{"dir": "neutral"}] * 3),
        }
        with patch("fetch_and_score._termux_24h_google_trends", return_value=bad):
            result = fetch_trends()
        self.assertFalse(result["ok"])
        self.assertFalse(result["fallback_used"])
        self.assertIn("35 keywords, 10 groups", result["error"])

    def test_fetch_trends_stops_on_first_429_without_fallback(self):
        calls = []

        class RateLimitedTrendReq:
            _trinetra_response_probe = {}

            def build_payload(self, terms, **kwargs):
                calls.append((list(terms), kwargs.get("timeframe")))
                raise RuntimeError("Google returned HTTP 429 Too Many Requests")

        with patch("fetch_and_score._trinetra_trendreq", return_value=RateLimitedTrendReq()), \
             patch("fetch_and_score.time.sleep"):
            result = fetch_trends()

        self.assertFalse(result["ok"])
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "now 1-d")
        self.assertEqual(result["failed_route"], "termux_24h_35_keywords")
        self.assertFalse(result["fallback_used"])
        self.assertIn("429", result["error"])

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
