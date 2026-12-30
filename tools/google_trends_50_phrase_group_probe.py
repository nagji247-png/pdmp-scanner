#!/usr/bin/env python3
"""One-shot diagnostic Google Trends probe: one term per sentiment direction.

This intentionally tests only three fixed terms. It does not read or modify
production Crowd Mood constants, calculate sentiment, or publish dashboard data.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from google_trends_request_audit import emit_google_trends_http_event

OUT = ROOT / "google-trends-3-term-probe"
CSV_PATH = OUT / "google-trends-3-term.csv"
JSON_PATH = OUT / "google-trends-3-term.json"
GEO = "IN"
TIMEFRAME = "now 1-d"
TERMS = {
    "Bullish": "nifty rally",
    "Bearish": "nifty falls",
    "Neutral": "nifty today",
}


def build_explore_url():
    # Commas create three directly comparable Google Trends series.
    return "https://trends.google.com/trends/explore?" + urlencode({
        "date": TIMEFRAME, "geo": GEO, "q": ",".join(TERMS.values())
    })


def parse_export(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    header_index = next(
        (i for i, row in enumerate(rows)
         if row and row[0].strip().lower() in ("time", "day", "week")),
        None,
    )
    if header_index is None:
        raise ValueError("CSV में Time/Day/Week header नहीं मिला")
    header = [x.strip() for x in rows[header_index]]
    observations = []
    for row in rows[header_index + 1:]:
        if len(row) < 4:
            continue
        stamp = row[0].strip()
        if not stamp or stamp.lower().startswith(("note:", "category:")):
            continue
        values = []
        for raw in row[1:4]:
            try:
                values.append(float(raw))
            except (TypeError, ValueError):
                values.append(None)
        observations.append({"time": stamp, "values": values})
    if not observations:
        raise ValueError("तीन series के observations नहीं मिले")
    return header, observations


def finish(status, reason, **extra):
    OUT.mkdir(exist_ok=True)
    payload = {
        "provider": "Google Trends public website CSV export",
        "geo": GEO,
        "timeframe": TIMEFRAME,
        "terms": TERMS,
        "term_count": 3,
        "comparison_series": 3,
        "status": status,
        "reason": reason,
        "retrieved_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "production_files_changed": False,
        "sentiment_calculated": False,
        **extra,
    }
    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## Google Trends 3-term diagnostic\n\n")
            f.write(f"- Result: **{status.upper()}**\n- Detail: {reason}\n")
            f.write("- Terms: nifty rally / nifty falls / nifty today\n")
            f.write("- Production dashboard and scores were not changed.\n")
    return 0


def main():
    OUT.mkdir(exist_ok=True)
    url = build_explore_url()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(accept_downloads=True, locale="en-IN")
        page = context.new_page()
        page.on("request", lambda req: emit_google_trends_http_event(
            "three_term_smoke_probe", "request", req.url, req.method, None
        ))
        page.on("response", lambda res: emit_google_trends_http_event(
            "three_term_smoke_probe", "response", res.url,
            res.request.method, res.status
        ))
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(12000)
            body = (page.locator("body").inner_text(timeout=10000) or "").lower()
            if response and response.status in (403, 429):
                return finish("unavailable", f"Google Trends website HTTP {response.status}")
            if any(x in body for x in ("unusual traffic", "automated queries", "captcha")):
                return finish("unavailable", "Google ने browser automation challenge दिखाया")
            if "interest over time" not in body:
                return finish("unavailable", "Explore chart load नहीं हुआ",
                              page_title=page.title(),
                              http_status=response.status if response else None)
            button = page.get_by_role("button", name=re.compile("download", re.I)).first
            try:
                with page.expect_download(timeout=25000) as info:
                    button.click(timeout=10000)
                info.value.save_as(str(CSV_PATH))
            except PlaywrightTimeoutError:
                return finish("unavailable", "Google Trends CSV download नहीं मिला")
            header, observations = parse_export(CSV_PATH)
            columns = header[1:]
            if len(columns) != 3:
                return finish("schema_mismatch",
                              f"CSV में {len(columns)} series मिलीं; अपेक्षित 3",
                              csv_header=header, observation_count=len(observations),
                              csv_file=CSV_PATH.name)
            return finish("three_terms_exported",
                          "एक CSV में तीनों individual comparison series मिलीं; sentiment score नहीं निकाला",
                          csv_header=header, observation_count=len(observations),
                          observations=observations, csv_file=CSV_PATH.name,
                          source_url=url)
        except Exception as exc:
            return finish("error", f"{type(exc).__name__}: {str(exc)[:240]}")
        finally:
            context.close()
            browser.close()


if __name__ == "__main__":
    sys.exit(main())
