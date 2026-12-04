"""Google Trends transport with an optional authenticated Cloudflare relay.

When both relay settings exist, all pytrends HTTP traffic (including the initial
NID cookie request) is sent through the dedicated relay. Without both settings,
the normal pytrends client is preserved for local/manual compatibility.
"""
from __future__ import annotations

import json
import os
import re
import sys
from urllib.parse import urljoin, urlsplit

import requests
from pytrends import request as pytrends_request


# One process handles one scan. Reuse its TrendReq session so separate
# Crowd/asset helpers do not repeat the Google Explore cookie bootstrap.
_RELAY_CLIENT = None
_RELAY_CLIENT_KEY = None


class CloudflareRelayTrendReq(pytrends_request.TrendReq):
    """TrendReq-compatible client that transports Google requests via a Worker."""

    def __init__(self, *args, relay_url: str, relay_token: str, **kwargs):
        self._relay_url = relay_url.rstrip("/")
        self._relay_token = relay_token
        super().__init__(*args, **kwargs)

    @staticmethod
    def _log_relay_response(method, target, response):
        """Log Worker and Google statuses separately without URL query data."""
        upstream_status = response.headers.get("x-upstream-status", "")
        if not upstream_status.isdigit():
            upstream_status = "not_returned"
        print(
            "GOOGLE_TRENDS_RELAY_HTTP "
            f"method={method.upper()} path={urlsplit(target).path} "
            f"worker_status={response.status_code} "
            f"google_upstream_status={upstream_status}"
        )

    def _relay_request(self, url, method="GET", params=None, data=None, cookies=None):
        prepared = requests.Request(
            method=method.upper(), url=url, params=params, data=data
        ).prepare()
        target = prepared.url
        headers = {
            "X-Proxy-Token": self._relay_token,
            "Accept": "application/json, text/plain, */*",
            "Accept-Language": self.hl,
            "User-Agent": "Mozilla/5.0 (compatible; TRINETRA Google Trends relay/1.0)",
            "Referer": "https://trends.google.com/",
        }
        if cookies:
            headers["X-Upstream-Cookie"] = "; ".join(
                f"{key}={value}" for key, value in cookies.items()
            )
        if prepared.body is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        response = requests.request(
            method.upper(),
            self._relay_url + "/proxy",
            params={"url": target},
            data=prepared.body if method.upper() == "POST" else None,
            headers=headers,
            timeout=self.timeout,
            allow_redirects=False,
        )
        # Never log credentials, cookies, URL query strings, or search terms.
        self._log_relay_response(method, target, response)
        if response.status_code in (301, 302, 303, 307, 308):
            location = response.headers.get("x-upstream-location")
            if location:
                redirected = urljoin(target, location)
                redirect_parts = urlsplit(redirected)
                if (
                    redirect_parts.hostname == "www.google.com"
                    and redirect_parts.path.startswith("/sorry")
                ):
                    print(
                        "GOOGLE_TRENDS_BLOCKED reason=google_sorry_redirect "
                        f"status={response.status_code}"
                    )
                    return response
                # Keep the Worker allowlist narrow. Do not forward CAPTCHA,
                # unrelated-host, or otherwise unapproved redirects.
                if (
                    redirect_parts.scheme != "https"
                    or redirect_parts.hostname != "trends.google.com"
                    or redirect_parts.port
                    or redirect_parts.username
                    or redirect_parts.password
                ):
                    print(
                        "GOOGLE_TRENDS_REDIRECT_REJECTED "
                        f"host={redirect_parts.hostname or 'unknown'}"
                    )
                    return response
                redirect_method = "GET" if response.status_code == 303 else method.upper()
                response = requests.request(
                    redirect_method,
                    self._relay_url + "/proxy",
                    params={"url": redirected},
                    data=None if response.status_code == 303 else (
                        prepared.body if method.upper() == "POST" else None
                    ),
                    headers=headers,
                    timeout=self.timeout,
                    allow_redirects=False,
                )
                self._log_relay_response(redirect_method, redirected, response)
        return response

    def GetGoogleCookie(self):
        response = self._relay_request(
            "https://trends.google.com/trends/explore?geo=" + self.hl[-2:],
            method="GET",
        )
        response.raise_for_status()
        cookie_headers = response.headers.get("x-upstream-set-cookie", "")
        match = re.search(r"(?:^|[,;\s])NID=([^;,\s]+)", cookie_headers)
        return {"NID": match.group(1)} if match else {}

    def _get_data(self, url, method="get", trim_chars=0, **kwargs):
        response = self._relay_request(
            url,
            method=method,
            params=kwargs.get("params"),
            data=kwargs.get("data"),
            cookies=self.cookies,
        )
        content_type = response.headers.get("content-type", "").lower()
        if response.status_code == 200 and any(
            kind in content_type
            for kind in ("application/json", "application/javascript", "text/javascript")
        ):
            self.GetNewProxy()
            return json.loads(response.text[trim_chars:])
        response.raise_for_status()
        raise requests.HTTPError(
            f"Google Trends relay returned HTTP {response.status_code}: {response.text[:200]}",
            response=response,
        )


def build_trend_req(*args, **kwargs):
    """Use the authenticated Cloudflare relay when both settings are configured."""
    relay_url = os.getenv("GOOGLE_TRENDS_PROXY_URL", "").strip()
    relay_token = os.getenv("GOOGLE_TRENDS_PROXY_TOKEN", "").strip()
    if relay_url and relay_token:
        global _RELAY_CLIENT, _RELAY_CLIENT_KEY
        print("GOOGLE_TRENDS_TRANSPORT=cloudflare_relay")
        # Include all client configuration so incompatible sessions are never reused.
        client_key = (relay_url, relay_token, repr(args), repr(sorted(kwargs.items())))
        if _RELAY_CLIENT is None or _RELAY_CLIENT_KEY != client_key:
            _RELAY_CLIENT = CloudflareRelayTrendReq(
                *args, relay_url=relay_url, relay_token=relay_token, **kwargs
            )
            _RELAY_CLIENT_KEY = client_key
        return _RELAY_CLIENT
    print("GOOGLE_TRENDS_TRANSPORT=direct_pytrends")
    request_module = sys.modules.get("pytrends.request", pytrends_request)
    return request_module.TrendReq(*args, **kwargs)
