import unittest
from unittest.mock import Mock, patch

import fetch_and_score


class Response:
    def __init__(self, payload=None, status=200):
        self.payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"{self.status_code} Client Error")

    def json(self):
        return self.payload


class Session:
    def __init__(self, api_responses, **kwargs):
        self.impersonate = kwargs.get("impersonate")
        self.headers = {}
        self.api_responses = iter(api_responses)
        self.calls = []

    def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        if "/api/fiidiiTradeReact" in url:
            return next(self.api_responses)
        return Response([])


class FiiDiiFetchTests(unittest.TestCase):
    def test_uses_current_nse_host_and_returns_official_values(self):
        payload = [
            {"category": "FII/FPI", "netValue": "1,234.50", "date": "03-Dec-2026"},
            {"category": "DII", "netValue": "2,345.60", "date": "03-Dec-2026"},
        ]
        session = Session([Response(payload)], impersonate="chrome")
        with patch("fetch_and_score.expected_latest_completed_session", return_value="2026-12-03"), patch(
            "fetch_and_score.curl_requests.Session", return_value=session
        ):
            result = fetch_and_score.fetch_fii_dii()

        self.assertTrue(result["ok"])
        self.assertEqual(session.impersonate, "chrome")
        self.assertEqual(result["as_of"], "03-Dec-2026")
        self.assertEqual(result["fii"], 1234.5)
        self.assertEqual(result["dii"], 2345.6)
        self.assertEqual(
            [call[0] for call in session.calls],
            [
                "https://www.nseindia.in/",
                "https://www.nseindia.in/reports/fii-dii",
                "https://www.nseindia.in/api/fiidiiTradeReact",
            ],
        )
        self.assertEqual(
            session.calls[-1][1]["headers"]["Referer"],
            "https://www.nseindia.in/reports/fii-dii",
        )
        self.assertEqual(session.headers["Sec-Fetch-Dest"], "empty")
        self.assertEqual(session.headers["Sec-Fetch-Mode"], "cors")
        self.assertEqual(session.headers["Sec-Fetch-Site"], "same-origin")
        self.assertEqual(session.headers["Origin"], "https://www.nseindia.in")

    def test_retries_transient_nse_failure_then_returns_fresh_data(self):
        payload = [
            {"category": "FII/FPI", "netValue": "-100", "date": "03-Dec-2026"},
            {"category": "DII", "netValue": "200", "date": "03-Dec-2026"},
        ]
        sessions = [
            Session([Response(status=403)]),
            Session([Response(payload)]),
        ]
        with patch("fetch_and_score.expected_latest_completed_session", return_value="2026-12-03"), patch(
            "fetch_and_score.curl_requests.Session", side_effect=sessions
        ), patch("fetch_and_score.time.sleep") as sleep:
            result = fetch_and_score.fetch_fii_dii()

        self.assertTrue(result["ok"])
        self.assertEqual(result["fii"], -100.0)
        self.assertEqual(result["dii"], 200.0)
        self.assertEqual(sleep.call_count, 1)

    def test_falls_back_to_legacy_nse_host_after_canonical_host_is_blocked(self):
        payload = [
            {"category": "FII/FPI", "netValue": "321", "date": "03-Dec-2026"},
            {"category": "DII", "netValue": "-123", "date": "03-Dec-2026"},
        ]
        sessions = [
            Session([Response(status=403)]),
            Session([Response(status=403)]),
            Session([Response(payload)]),
        ]
        with patch("fetch_and_score.expected_latest_completed_session", return_value="2026-12-03"), patch(
            "fetch_and_score.curl_requests.Session", side_effect=sessions
        ), patch("fetch_and_score.time.sleep"):
            result = fetch_and_score.fetch_fii_dii()
        self.assertTrue(result["ok"])
        self.assertEqual(result["fii"], 321.0)
        self.assertEqual(result["dii"], -123.0)
        self.assertIn(
            "https://www.nseindia.com/api/fiidiiTradeReact",
            [call[0] for call in sessions[2].calls],
        )


    def test_rejects_successful_payload_from_previous_session(self):
        payload = [
            {"category": "FII/FPI", "netValue": "-1096.08", "date": "02-Dec-2026"},
            {"category": "DII", "netValue": "18.03", "date": "02-Dec-2026"},
        ]
        sessions = [
            Session([Response(payload)]),
            Session([Response(payload)]),
            Session([Response(payload)]),
            Session([Response(payload)]),
        ]
        with patch("fetch_and_score.expected_latest_completed_session", return_value="2026-12-03"), patch(
            "fetch_and_score.curl_requests.Session", side_effect=sessions
        ), patch("fetch_and_score.time.sleep"):
            result = fetch_and_score.fetch_fii_dii()

        self.assertFalse(result["ok"])
        self.assertIn("does not match expected session 2026-12-03", result["error"])

    def test_does_not_fabricate_values_after_all_retries_fail(self):
        sessions = [
            Session([Response(status=403)]),
            Session([Response(status=403)]),
            Session([Response(status=403)]),
            Session([Response(status=403)]),
        ]
        with patch("fetch_and_score.expected_latest_completed_session", return_value="2026-12-03"), patch(
            "fetch_and_score.curl_requests.Session", side_effect=sessions
        ), patch("fetch_and_score.time.sleep"):
            result = fetch_and_score.fetch_fii_dii()

        self.assertFalse(result["ok"])
        self.assertIn("403", result["error"])


if __name__ == "__main__":
    unittest.main()
