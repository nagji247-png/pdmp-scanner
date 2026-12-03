import unittest
from unittest.mock import Mock, patch

from google_trends_relay import CloudflareRelayTrendReq


class GoogleTrendsRelayUrlTests(unittest.TestCase):
    def test_initial_cookie_request_uses_explore_without_trailing_slash(self):
        client = CloudflareRelayTrendReq.__new__(CloudflareRelayTrendReq)
        client.hl = "en-IN"
        response = Mock()
        response.headers = {"x-upstream-set-cookie": "NID=test-cookie; Path=/"}
        client._relay_request = Mock(return_value=response)

        cookies = client.GetGoogleCookie()

        client._relay_request.assert_called_once_with(
            "https://trends.google.com/trends/explore?geo=IN",
            method="GET",
        )
        response.raise_for_status.assert_called_once_with()
        self.assertEqual(cookies, {"NID": "test-cookie"})

    def test_relay_encodes_prepared_google_url_as_worker_target(self):
        client = CloudflareRelayTrendReq.__new__(CloudflareRelayTrendReq)
        client._relay_url = "https://relay.example"
        client._relay_token = "test-token"
        client.hl = "en-IN"
        client.timeout = 10
        response = Mock(status_code=200)
        with patch("google_trends_relay.requests.request", return_value=response) as request:
            client._relay_request(
                "https://trends.google.com/trends/api/explore",
                params={"q": "nifty today"},
            )

        kwargs = request.call_args.kwargs
        self.assertEqual(kwargs["params"]["url"],
                         "https://trends.google.com/trends/api/explore?q=nifty+today")
        self.assertEqual(kwargs["headers"]["X-Proxy-Token"], "test-token")
        self.assertFalse(kwargs["allow_redirects"])


if __name__ == "__main__":
    unittest.main()
