#!/usr/bin/env python3
"""Diagnostic-only Google Trends website CSV probe for the approved 50 phrases.

Builds three composite comparison groups (Bullish, Bearish, Neutral) and exports
one chart through the public Google Trends UI. It never writes data.json or
changes dashboard/production scores.
"""
from __future__ import annotations

import ast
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

SOURCE = ROOT / "crowd_mood_v2.py"
OUT = ROOT / "google-trends-50-phrase-probe"
CSV_PATH = OUT / "google-trends-50-phrase-groups.csv"
JSON_PATH = OUT / "google-trends-50-phrase-groups.json"
GEO = "IN"
TIMEFRAME = "now 1-d"


def load_approved_groups():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    wanted = {"BULL_TERMS", "BEAR_TERMS", "NEUTRAL_TERMS"}
    found = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names = [x.id for x in node.targets if isinstance(x, ast.Name)]
            for name in names:
                if name in wanted:
                    found[name] = ast.literal_eval(node.value)
    if set(found) != wanted:
        raise ValueError("Production Crowd Mood phrase constants could not be read")
    groups = {
        "Bullish": found["BULL_TERMS"],
        "Bearish": found["BEAR_TERMS"],
        "Neutral": found["NEUTRAL_TERMS"],
    }
    flat = [term for terms in groups.values() for term in terms]
    if len(flat) != 50 or len({x.casefold() for x in flat}) != 50:
        raise ValueError("Approved phrase inventory is not exactly 50 unique terms")
    if tuple(map(len, groups.values())) != (24, 23, 3):
        raise ValueError("Approved phrase group counts changed; refusing probe")
    return groups


def build_explore_url(groups):
    # Google Trends uses comma-separated comparison series; '+' joins OR terms
    # inside each series. urlencode preserves literal '+' as %2B.
    query = ",".join(" + ".join(terms) for terms in groups.values())
    return "https://trends.google.com/trends/explore?" + urlencode({
        "date": TIMEFRAME, "geo": GEO, "q": query
    })


def parse_export(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.reader(handle))
    header_index = None
    for i, row in enumerate(rows):
        if row and row[0].strip().lower() in ("time", "day", "week"):
            header_index = i
            break
    if header_index is None:
        raise ValueError("CSV में Time/Day/Week header नहीं मिला")
    header = [x.strip() for x in rows[header_index]]
    data_rows = []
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
        data_rows.append({"time": stamp, "values": values})
    if not data_rows:
        raise ValueError("CSV में तीन comparison groups के observations नहीं मिले")
    return header, data_rows


def finish(status, reason, **extra):
    OUT.mkdir(exist_ok=True)
    payload = {
        "provider": "Google Trends public website CSV export",
        "geo": GEO, "timeframe": TIMEFRAME,
        "groups": {"Bullish": 24, "Bearish": 23, "Neutral": 3},
        "status": status, "reason": reason,
        "retrieved_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "production_files_changed": False,
        **extra,
    }
    JSON_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("## Google Trends 50-phrase / 3-group diagnostic\n\n")
            f.write(f"- Result: **{status.upper()}**\n- Detail: {reason}\n")
            f.write("- Production dashboard and scores were not changed.\n")
    return 0


def main():
    OUT.mkdir(exist_ok=True)
    groups = load_approved_groups()
    url = build_explore_url(groups)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(accept_downloads=True, locale="en-IN")
        page = context.new_page()
        page.on("request", lambda req: emit_google_trends_http_event(
            "three_group_50_phrase_probe", "request", req.url, req.method, None
        ))
        page.on("response", lambda res: emit_google_trends_http_event(
            "three_group_50_phrase_probe", "response", res.url,
            res.request.method, res.status
        ))
        try:
            response = page.goto(url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(15000)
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
                return finish("unavailable", "Google Trends chart CSV download नहीं मिला")
            header, observations = parse_export(CSV_PATH)
            # Do not calculate mood until CSV columns prove they are exactly the
            # three composite groups rather than 50 independent series.
            columns = header[1:]
            if len(columns) != 3:
                return finish("schema_mismatch",
                              f"CSV में {len(columns)} comparison columns मिले; अपेक्षित 3",
                              csv_header=header, observation_count=len(observations),
                              csv_file=CSV_PATH.name)
            return finish("three_groups_exported",
                          "एक Google Trends CSV में तीन comparison series मिलीं; score अभी नहीं निकाला",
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
