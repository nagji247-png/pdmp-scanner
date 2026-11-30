import os
import unittest
from unittest.mock import patch

from google_trends_relay import build_trend_req, CloudflareRelayTrendReq


class GoogleTrendsRelayConfigTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    @patch("google_trends_relay.pytrends_request.TrendReq")
    def test_falls_back_to_standard_pytrends_without_both_settings(self, trend_req):
        build_trend_req(hl="en-IN")
        trend_req.assert_called_once_with(hl="en-IN")

    @patch.dict(os.environ, {
        "GOOGLE_TRENDS_PROXY_URL": "https://relay.example.workers.dev",
        "GOOGLE_TRENDS_PROXY_TOKEN": "test-token",
    }, clear=True)
    @patch("google_trends_relay.CloudflareRelayTrendReq")
    def test_uses_relay_when_both_settings_exist(self, relay_req):
        build_trend_req(hl="en-IN", tz=-330)
        relay_req.assert_called_once()
        self.assertEqual(relay_req.call_args.kwargs["relay_url"], "https://relay.example.workers.dev")
        self.assertEqual(relay_req.call_args.kwargs["relay_token"], "test-token")

    @patch.dict(os.environ, {
        "GOOGLE_TRENDS_PROXY_URL": "http://relay.example.workers.dev",
        "GOOGLE_TRENDS_PROXY_TOKEN": "test-token",
    }, clear=True)
    def test_rejects_non_https_relay(self):
        with self.assertRaisesRegex(ValueError, "HTTPS"):
            build_trend_req()


if __name__ == "__main__":
    unittest.main()
