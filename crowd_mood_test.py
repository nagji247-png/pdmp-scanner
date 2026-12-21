#!/usr/bin/env python3
"""Isolated, read-only-input Crowd Mood experiment.

Reads data.json and writes crowd_mood_test.json only.
It is NOT imported by PDMP, does not call any API, does not touch Trends,
and does not modify data.json or the published Crowd Mood.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path

INDEXES = ("NIFTY", "SENSEX", "BANKNIFTY")
RETAIL_MAX_AGE_SESSIONS = 2
RETAIL_CALENDAR_GRACE_DAYS = RETAIL_MAX_AGE_SESSIONS + 2


def finite(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def parse_date(value):
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(raw[:10], fmt).date()
        except ValueError:
            pass
    try:
        stamp = dt.datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return stamp.date()
    except ValueError:
        return None


def retail_part(ce_long_pct, pe_long_pct, data_date=None, today=None):
    ce, pe = finite(ce_long_pct), finite(pe_long_pct)
    if ce is None or pe is None:
        return None, "CE/PE long percentage missing or invalid"
    if not (0 <= ce <= 100 and 0 <= pe <= 100):
        return None, "CE/PE percentage outside 0..100"
    observed = parse_date(data_date)
    if observed is None or today is None:
        return None, "Retail source date missing or invalid"
    age_days = (today - observed).days
    if age_days < 0 or age_days > RETAIL_CALENDAR_GRACE_DAYS:
        return None, f"Retail source stale/future-dated (age_days={age_days})"
    value = max(-1.0, min(1.0, (ce - pe) / 20.0))
    return value, None


def news_part(news_score, evidence_count):
    score = finite(news_score)
    count = finite(evidence_count)
    if score is None or count is None or count <= 0:
        return None, "No timestamp-qualified news evidence or score"
    return max(-1.0, min(1.0, score / 5.0)), None


def price_part(change_pct, price_date=None, today=None):
    change = finite(change_pct)
    observed = parse_date(price_date)
    if change is None:
        return None, "Daily index change missing or invalid"
    if observed is None or today is None:
        return None, "Price source date missing or invalid"
    age_days = (today - observed).days
    if age_days < 0 or age_days > RETAIL_CALENDAR_GRACE_DAYS:
        return None, f"Price source stale/future-dated (age_days={age_days})"
    return max(-1.0, min(1.0, change / 1.0)), None


def crowd_three_parts(retail, news, price):
    available = [value for value in (retail, news, price) if value is not None]
    if len(available) < 2:
        return {
            "available": False,
            "score": None,
            "label": "पर्याप्त डेटा नहीं",
            "valid_components": len(available),
        }
    average = sum(available) / len(available)
    score = round(average * 50.0 + 50.0)
    bullish = sum(value > 0.1 for value in available)
    bearish = sum(value < -0.1 for value in available)
    if bullish >= 2:
        label = "बुलिश भीड़"
    elif bearish >= 2:
        label = "बियरिश भीड़"
    else:
        label = "सोच बँटी हुई"
    return {
        "available": True,
        "score": score,
        "label": label,
        "valid_components": len(available),
        "average_normalized": round(average, 4),
    }


def build_report(data):
    updated = parse_date(data.get("updated"))
    if updated is None:
        raise ValueError("data.json updated timestamp missing/invalid")
    retail = data.get("retail_mood") or {}
    retail_value, retail_error = retail_part(
        retail.get("ce_pct"), retail.get("pe_pct"),
        retail.get("date"), updated,
    )
    results = {}
    for name in INDEXES:
        item = (data.get("instruments") or {}).get(name) or {}
        news_score = item.get("experimental_news_score")
        news_count = item.get("experimental_headline_count")
        news_value, news_error = news_part(news_score, news_count)
        price_value, price_error = price_part(
            item.get("change_pct"), item.get("price_as_of"), updated,
        )
        mood = crowd_three_parts(retail_value, news_value, price_value)
        results[name] = {
            **mood,
            "components": {
                "retail": {
                    "value": retail_value,
                    "ce_long_pct": retail.get("ce_pct"),
                    "pe_long_pct": retail.get("pe_pct"),
                    "source_date": retail.get("date"),
                    "source_scope": "NSE CLIENT participant-wide CE/PE position-share proxy; not index-specific",
                    "error": retail_error,
                },
                "news": {
                    "value": news_value,
                    "source_score": news_score,
                    "evidence_count": news_count,
                    "error": news_error,
                },
                "price": {
                    "value": price_value,
                    "change_pct": item.get("change_pct"),
                    "source_date": item.get("price_as_of"),
                    "error": price_error,
                },
            },
            "test_only": True,
            "published_to_dashboard": False,
        }
    return {
        "ok": True,
        "mode": "MANUAL_ISOLATED_TEST_ONLY",
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "input_updated": data.get("updated"),
        "formula": "average(valid retail/news/price parts); score=round(avg*50+50); at least 2 valid parts",
        "retail_freshness_calendar_grace_days": RETAIL_CALENDAR_GRACE_DAYS,
        "api_requests_made": 0,
        "google_trends_used": False,
        "production_data_modified": False,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="data.json")
    parser.add_argument("--output", default="crowd_mood_test.json")
    args = parser.parse_args()
    source = Path(args.input)
    destination = Path(args.output)
    data = json.loads(source.read_text(encoding="utf-8"))
    report = build_report(data)
    destination.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print("CROWD_MOOD_TEST_ONLY complete")
    print(f"Input: {source}")
    print(f"Output: {destination}")
    print("API requests: 0 | Google Trends: not used | data.json: unchanged")
    for name, result in report["results"].items():
        print(f'{name}: {result["score"] if result["available"] else "NO DATA"} · {result["label"]}')


if __name__ == "__main__":
    main()
