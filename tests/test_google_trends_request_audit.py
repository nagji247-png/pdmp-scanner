import unittest
from unittest.mock import patch

from google_trends_request_audit import safe_google_url, emit_google_trends_http_event


class GoogleTrendsRequestAuditTests(unittest.TestCase):
    def test_google_url_keeps_host_and_path_but_drops_query(self):
        self.assertEqual(
            safe_google_url("https://trends.google.com/trends/api/widgetdata?token=secret"),
            ("trends.google.com", "/trends/api/widgetdata"),
        )

    def test_non_google_hosts_are_ignored(self):
        self.assertIsNone(safe_google_url("https://example.com/trends?x=secret"))

    def test_event_emits_status_without_query_or_headers(self):
        with patch("builtins.print") as output:
            self.assertTrue(emit_google_trends_http_event(
                "pdmp_pytrends", "response",
                "https://trends.google.com/trends/api/widgetdata?token=secret",
                "GET", 429,
            ))
        line = output.call_args.args[0]
        self.assertIn('"status":429', line)
        self.assertIn("/trends/api/widgetdata", line)
        self.assertNotIn("secret", line)
        self.assertIn("timestamp_ist", line)
        self.assertIn("timestamp_utc", line)


if __name__ == "__main__":
    unittest.main()
