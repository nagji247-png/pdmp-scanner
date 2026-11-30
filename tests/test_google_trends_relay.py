import unittest
from unittest.mock import patch

import requests
from requests.adapters import HTTPAdapter

from google_trends_relay import (
    GoogleTrendsRelayAdapter,
    install_google_trends_relay_transport,
)


class GoogleTrendsRelayAdapterTests(unittest.TestCase):
    def test_rewrites_google_request_and_restores_upstream_headers(self):
        adapter = GoogleTrendsRelayAdapter(
            "https://trinetra-google-trends.example.workers.dev",
            "test-secret",
        )
        request = requests.Request(
            "GET",
            "https://trends.google.com/trends/explore/?geo=IN",
            headers={"Accept-Language": "en-IN", "Cookie": "NID=test"},
        ).prepare()
        fake_response = requests.Response()
        fake_response.status_code = 200
        fake_response.headers["x-upstream-set-cookie"] = "NID=updated; Path=/"
        fake_response.headers["x-upstream-location"] = "https://trends.google.com/trends/explore/"
        class FakeRawHeaders(dict):
            def add(self, key, value):
                self[key] = value

        class FakeRaw:
            headers = FakeRawHeaders()

        fake_response.raw = FakeRaw()
        fake_response._content = b"ok"

        def fake_send(_self, prepared, **_kwargs):
            self.assertTrue(prepared.url.startswith(
                "https://trinetra-google-trends.example.workers.dev/proxy?"
            ))
            self.assertIn("https%3A%2F%2Ftrends.google.com", prepared.url)
            self.assertEqual(prepared.headers["X-Proxy-Token"], "test-secret")
            self.assertEqual(prepared.headers["Cookie"], "NID=test")
            return fake_response

        with patch.object(HTTPAdapter, "send", fake_send):
            response = adapter.send(request, timeout=5)

        self.assertEqual(response.headers["Set-Cookie"], "NID=updated; Path=/")
        self.assertEqual(response.raw.headers["Set-Cookie"], "NID=updated; Path=/")
        self.assertEqual(
            response.headers["Location"],
            "https://trends.google.com/trends/explore/",
        )

    def test_incomplete_configuration_fails_closed(self):
        with patch.dict(
            "os.environ",
            {"GOOGLE_TRENDS_PROXY_URL": "https://relay.example.workers.dev"},
            clear=True,
        ):
            with self.assertRaisesRegex(RuntimeError, "configuration incomplete"):
                install_google_trends_relay_transport()

    def test_unconfigured_relay_keeps_existing_direct_mode(self):
        with patch.dict("os.environ", {}, clear=True):
            self.assertFalse(install_google_trends_relay_transport())


if __name__ == "__main__":
    unittest.main()
