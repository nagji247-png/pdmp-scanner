"""Safe per-response telemetry for Google Trends HTTP traffic."""
from __future__ import annotations
import datetime as dt
import json
from urllib.parse import urlsplit

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ALLOWED_HOST_SUFFIXES = ("google.com", "googleusercontent.com")

def safe_google_url(url: str):
    try:
        parts = urlsplit(str(url or ""))
        host = (parts.hostname or "").lower()
        if not host or not any(host == suffix or host.endswith("." + suffix) for suffix in ALLOWED_HOST_SUFFIXES):
            return None
        return host, parts.path[:240] or "/"
    except Exception:
        return None

def emit_google_trends_http_event(source, event, url, method="", status=None):
    safe = safe_google_url(url)
    if safe is None:
        return False
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "type": "GOOGLE_TRENDS_HTTP_AUDIT",
        "source": str(source)[:40],
        "event": str(event)[:16],
        "timestamp_utc": now.isoformat(),
        "timestamp_ist": now.astimezone(IST).isoformat(),
        "host": safe[0],
        "path": safe[1],
        "method": str(method or "")[:12].upper(),
        "status": status,
    }
    print("GOOGLE_TRENDS_HTTP_AUDIT=" + json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    return True
