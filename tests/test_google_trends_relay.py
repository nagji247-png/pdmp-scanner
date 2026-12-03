import os
import unittest
from types import SimpleNamespace
from unittest.mock import Mock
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
        relay_req.assert_called_once_with(
            hl="en-IN", tz=-330,
            relay_url="https://relay.example.workers.dev",
            relay_token="test-token",
        )

    @patch.dict(os.environ, {
        "GOOGLE_TRENDS_PROXY_URL": "https://relay.example.workers.dev",
    }, clear=True)
    @patch("google_trends_relay.pytrends_request.TrendReq")
    def test_falls_back_to_direct_when_only_one_relay_setting_exists(self, trend_req):
        build_trend_req(hl="en-IN", tz=-330)
        trend_req.assert_called_once_with(hl="en-IN", tz=-330)



class GoogleTrendsRelayRequestTests(unittest.TestCase):
    @patch("google_trends_relay.requests.request")
    def test_relay_request_uses_authenticated_worker_and_does_not_log_query(self, request):
        client = CloudflareRelayTrendReq.__new__(CloudflareRelayTrendReq)
        client._relay_url = "https://relay.example.workers.dev"
        client._relay_token = "private-token"
        client.hl = "en-IN"
        client.timeout = (10, 25)
        request.return_value = SimpleNamespace(status_code=200, headers={})

        with patch("builtins.print") as log:
            client._relay_request(
                "https://trends.google.com/trends/api/widgetdata/relatedqueries",
                params={"q": "private-search-term"},
                cookies={"NID": "cookie-value"},
            )

        kwargs = request.call_args.kwargs
        self.assertEqual(request.call_args.args[0], "GET")
        self.assertEqual(request.call_args.args[1], "https://relay.example.workers.dev/proxy")
        self.assertEqual(kwargs["headers"]["X-Proxy-Token"], "private-token")
        self.assertEqual(kwargs["headers"]["X-Upstream-Cookie"], "NID=cookie-value")
        self.assertIn("private-search-term", kwargs["params"]["url"])
        self.assertNotIn("private-search-term", str(log.call_args))
        self.assertIn("/trends/api/widgetdata/relatedqueries", str(log.call_args))
        self.assertIn("upstream_status=missing", str(log.call_args))

    @patch("google_trends_relay.requests.request")
    def test_sorry_redirect_is_classified_and_not_forwarded_to_worker(self, request):
        client = CloudflareRelayTrendReq.__new__(CloudflareRelayTrendReq)
        client._relay_url = "https://relay.example.workers.dev"
        client._relay_token = "private-token"
        client.hl = "en-IN"
        client.timeout = (10, 25)
        original = SimpleNamespace(
            status_code=302,
            headers={"x-upstream-location": "https://www.google.com/sorry/index?continue=trends"},
        )
        request.return_value = original

        with patch("builtins.print") as log:
            result = client._relay_request("https://trends.google.com/trends/explore/")

        self.assertIs(result, original)
        request.assert_called_once()
        self.assertIn("GOOGLE_TRENDS_BLOCKED reason=google_sorry_redirect", str(log.call_args))


    @patch("google_trends_relay.requests.request")
    def test_unapproved_redirect_host_is_not_forwarded_to_worker(self, request):
        client = CloudflareRelayTrendReq.__new__(CloudflareRelayTrendReq)
        client._relay_url = "https://relay.example.workers.dev"
        client._relay_token = "private-token"
        client.hl = "en-IN"
        client.timeout = (10, 25)
        original = SimpleNamespace(
            status_code=302,
            headers={
                "x-upstream-location": "https://example.com/redirect",
                "x-upstream-status": "302",
            },
        )
        request.return_value = original

        with patch("builtins.print") as log:
            result = client._relay_request("https://trends.google.com/trends/explore/")

        self.assertIs(result, original)
        request.assert_called_once()
        self.assertIn("upstream_status=302", str(log.call_args))


    @patch("google_trends_relay.requests.request")
    def test_relay_request_follows_google_redirect_through_worker(self, request):
        client = CloudflareRelayTrendReq.__new__(CloudflareRelayTrendReq)
        client._relay_url = "https://relay.example.workers.dev"
        client._relay_token = "private-token"
        client.hl = "en-IN"
        client.timeout = (10, 25)
        request.side_effect = [
            SimpleNamespace(status_code=302, headers={"x-upstream-location": "/trends/explore/"}),
            SimpleNamespace(status_code=200, headers={}),
        ]

        result = client._relay_request("https://trends.google.com/trends/explore/")

        self.assertEqual(result.status_code, 200)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.kwargs["params"]["url"], "https://trends.google.com/trends/explore/")


class GoogleTrendsRelayCookieTests(unittest.TestCase):
    def test_cookie_bootstrap_uses_pytrends_explore_endpoint(self):
        client = CloudflareRelayTrendReq.__new__(CloudflareRelayTrendReq)
        client.hl = "en-IN"
        response = SimpleNamespace(
            headers={"x-upstream-set-cookie": "NID=test-cookie; Path=/; Secure"},
            raise_for_status=Mock(),
        )
        client._relay_request = Mock(return_value=response)

        self.assertEqual(client.GetGoogleCookie(), {"NID": "test-cookie"})
        client._relay_request.assert_called_once_with(
            "https://trends.google.com/trends/explore/?geo=IN",
            method="GET",
        )

if __name__ == "__main__":
    unittest.main()
