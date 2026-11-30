"""Authenticated requests transport for the optional TRINETRA Google Trends relay.

The adapter is mounted only for trends.google.com. It tunnels pytrends' normal
GET/POST calls through the dedicated Cloudflare Worker without changing
pytrends' query construction or its cookie jar.
"""
from __future__ import annotations

import os
from urllib.parse import urlencode, urlsplit

from requests.adapters import HTTPAdapter


class GoogleTrendsRelayAdapter(HTTPAdapter):
    def __init__(self, relay_origin: str, token: str):
        super().__init__()
        self.relay_origin = relay_origin.rstrip("/")
        self.token = token

    def send(self, request, **kwargs):
        original_url = request.url
        parsed = urlsplit(original_url)
        if parsed.scheme != "https" or parsed.hostname != "trends.google.com":
            return super().send(request, **kwargs)

        request.url = (
            f"{self.relay_origin}/proxy?"
            + urlencode({"url": original_url})
        )
        request.headers["X-Proxy-Token"] = self.token

        response = super().send(request, **kwargs)

        # The Worker uses custom response headers to avoid confusing its own
        # headers with Google's. Restore the standard headers requests expects
        # so Session's cookie jar and redirect handling continue to work.
        upstream_cookie = response.headers.get("x-upstream-set-cookie")
        if upstream_cookie:
            response.headers["Set-Cookie"] = upstream_cookie
            raw_headers = getattr(getattr(response, "raw", None), "headers", None)
            if raw_headers is not None:
                add_header = getattr(raw_headers, "add", None)
                if callable(add_header):
                    add_header("Set-Cookie", upstream_cookie)
                else:
                    raw_headers["Set-Cookie"] = upstream_cookie
        upstream_location = response.headers.get("x-upstream-location")
        if upstream_location:
            response.headers["Location"] = upstream_location
        return response


def install_google_trends_relay_transport() -> bool:
    """Mount the relay adapter on every requests.Session used by pytrends.

    With neither setting present, retain the existing direct pytrends behavior.
    A partially configured relay fails closed instead of silently bypassing it.
    """
    origin = os.environ.get("GOOGLE_TRENDS_PROXY_URL", "").strip().rstrip("/")
    token = os.environ.get("GOOGLE_TRENDS_PROXY_TOKEN", "").strip()
    if not origin and not token:
        return False
    if not origin or not token:
        raise RuntimeError(
            "Google Trends relay configuration incomplete: set both "
            "GOOGLE_TRENDS_PROXY_URL and GOOGLE_TRENDS_PROXY_TOKEN"
        )

    parsed = urlsplit(origin)
    if parsed.scheme != "https" or not parsed.netloc or parsed.path or parsed.query or parsed.fragment:
        raise RuntimeError("GOOGLE_TRENDS_PROXY_URL must be an HTTPS Worker origin")

    import requests

    session_class = requests.sessions.Session
    marker = "_trinetra_google_trends_relay_installed"
    if getattr(session_class, marker, False):
        return True

    original_init = session_class.__init__

    def relay_session_init(self, *args, **kwargs):
        original_init(self, *args, **kwargs)
        self.mount(
            "https://trends.google.com/",
            GoogleTrendsRelayAdapter(origin, token),
        )

    session_class.__init__ = relay_session_init
    setattr(session_class, marker, True)
    print("GOOGLE_TRENDS_RELAY: enabled for trends.google.com")
    return True
