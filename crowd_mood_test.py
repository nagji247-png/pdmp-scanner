#!/usr/bin/env python3
"""Isolated Crowd Mood test using the user's supplied three-part formula.

Reads data.json and writes crowd_mood_test.json only.
Not imported by PDMP; makes no API requests; does not use Google Trends;
does not modify production data.json or dashboard output.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone, timedelta
import json
import math
from pathlib import Path

IST = timezone(timedelta(hours=5, minutes=30))
RETAIL_MAX_AGE_SESSIONS = 2
INDEXES = ("NIFTY", "SENSEX", "BANKNIFTY")


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _clamp(x):
    return max(-1.0, min(1.0, x))


def _date(value):
    if not isinstance(value, str) or not value.strip():
        return None
    raw = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(raw[:10], fmt).date()
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def retail_part(ce_long_pct, pe_long_pct, data_date=None, today=None):
    """Exact supplied rule: CE Long% minus PE Long%, divided by 20; ±1 clamp."""
    ce, pe = _number(ce_long_pct), _number(pe_long_pct)
    if ce is None or pe is None:
        return None
    if data_date and today:
        observed = _date(data_date)
        current = today.date() if isinstance(today, datetime) else today
        if observed is None:
            return None
        age_days = (current - observed).days
        if age_days > RETAIL_MAX_AGE_SESSIONS + 2:
            return None
    return _clamp((ce - pe) / 20.0)


def news_part(news_score):
    score = _number(news_score)
    if score is None:
        return None
    return _clamp(score / 5.0)


def price_part(change_pct):
    change = _number(change_pct)
    if change is None:
        return None
    return _clamp(change / 1.0)


def crowd_three_parts(retail=None, news=None, price=None, now=None):
    parts = {
        key: value for key, value in
        (("retail", retail), ("news", news), ("price", price))
        if value is not None
    }
    now = now or datetime.now(IST)
    if len(parts) < 2:
        return {
            "score": None, "label": "पर्याप्त डेटा नहीं", "parts": parts,
            "agreement": "", "as_of": now.strftime("%Y-%m-%d %H:%M IST"),
        }
    avg = sum(parts.values()) / len(parts)
    pos = sum(1 for value in parts.values() if value > 0.1)
    neg = sum(1 for value in parts.values() if value < -0.1)
    if pos >= 2 and pos > neg:
        label, direction = "बुलिश भीड़", "बुलिश"
    elif neg >= 2 and neg > pos:
        label, direction = "बियरिश भीड़", "बियरिश"
    else:
        label, direction = "सोच बँटी हुई", "बँटा"
    return {
        "score": round(avg * 50 + 50),
        "label": label,
        "parts": {key: round(value, 2) for key, value in parts.items()},
        "agreement": f"{pos} बुलिश · {neg} बियरिश → {direction}",
        "as_of": now.strftime("%Y-%m-%d %H:%M IST"),
    }




def latest_valid_retail(history, as_of_date):
    """Select newest complete SHA-256-verified NSE CLIENT CE/PE row."""
    records = history.get("records") if isinstance(history, dict) else None
    if not isinstance(records, list):
        return None, "participant history missing or malformed"
    candidates = []
    for row in records:
        if not isinstance(row, dict):
            continue
        observed = _date(row.get("date"))
        if observed is None or observed > as_of_date or row.get("provenance_status") != "sha256_verified":
            continue
        client = ((row.get("participants") or {}).get("CLIENT") or {})
        ce_long = _number(client.get("index_call_long"))
        ce_short = _number(client.get("index_call_short"))
        pe_long = _number(client.get("index_put_long"))
        pe_short = _number(client.get("index_put_short"))
        values = (ce_long, ce_short, pe_long, pe_short)
        if any(v is None or v < 0 for v in values) or ce_long + ce_short <= 0 or pe_long + pe_short <= 0:
            continue
        candidates.append((observed, row, ce_long / (ce_long + ce_short) * 100.0, pe_long / (pe_long + pe_short) * 100.0))
    if not candidates:
        return None, "no complete SHA-256-verified NSE CLIENT CE/PE record"
    observed, row, ce_pct, pe_pct = max(candidates, key=lambda x: x[0])
    age_days = (as_of_date - observed).days
    if age_days > RETAIL_MAX_AGE_SESSIONS + 2:
        return None, f"latest verified record too old: {age_days} calendar days"
    return {
        "ce_pct": round(ce_pct, 1), "pe_pct": round(pe_pct, 1),
        "date": observed.isoformat(), "age_days": age_days,
        "source": row.get("source"), "provenance_status": row.get("provenance_status"),
        "scope": "NSE CLIENT participant-wide CE/PE; not index-specific",
    }, None


def build_report(data, retail_history):
    updated_raw = data.get("updated")
    updated_dt = None
    if isinstance(updated_raw, str):
        try:
            updated_dt = datetime.fromisoformat(updated_raw.replace("Z", "+00:00"))
        except ValueError:
            pass
    today = updated_dt.date() if updated_dt else datetime.now(IST).date()
    now = updated_dt.astimezone(IST) if updated_dt and updated_dt.tzinfo else datetime.now(IST)

    retail, retail_error = latest_valid_retail(retail_history, today)
    retail = retail or {}
    retail_value = retail_part(
        retail.get("ce_pct"), retail.get("pe_pct"), retail.get("date"), today
    )
    results = {}
    for name in INDEXES:
        item = (data.get("instruments") or {}).get(name) or {}
        news_value = news_part(item.get("experimental_news_score"))
        price_value = price_part(item.get("change_pct"))
        result = crowd_three_parts(retail_value, news_value, price_value, now)
        result.update({
            "components": {
                "retail": {
                    "value": retail_value,
                    "ce_long_pct": retail.get("ce_pct"),
                    "pe_long_pct": retail.get("pe_pct"),
                    "source_date": retail.get("date"),
                    "age_limit_days": RETAIL_MAX_AGE_SESSIONS + 2,
                    "rule": "as supplied: reject only when age_days > 4",
                    "scope": "NSE CLIENT participant-wide CE/PE; not index-specific",
                    "provenance_status": retail.get("provenance_status"),
                    "selection_error": retail_error,
                    "selection_source": "participant_oi_history.json; newest complete SHA-256-verified record",
                    "age_days": retail.get("age_days"),
                },
                "news": {"value": news_value, "source_score": item.get("experimental_news_score")},
                "price": {"value": price_value, "change_pct": item.get("change_pct")},
            },
            "test_only": True,
            "published_to_dashboard": False,
        })
        results[name] = result
    return {
        "ok": True,
        "mode": "MANUAL_ISOLATED_TEST_ONLY",
        "input_updated": updated_raw,
        "formula": "user-supplied crowd_three_parts; average available components; score=round(avg*50+50); minimum 2",
        "retail_max_age_sessions": RETAIL_MAX_AGE_SESSIONS,
        "retail_calendar_grace_days": RETAIL_MAX_AGE_SESSIONS + 2,
        "retail_history_file": "participant_oi_history.json",
        "retail_record_selected": retail or None,
        "retail_selection_error": retail_error,
        "api_requests_made": 0,
        "google_trends_used": False,
        "production_data_modified": False,
        "results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="data.json")
    parser.add_argument("--output", default="crowd_mood_test.json")
    parser.add_argument("--retail-history", default="participant_oi_history.json")
    args = parser.parse_args()
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    retail_history = json.loads(Path(args.retail_history).read_text(encoding="utf-8"))
    report = build_report(data, retail_history)
    Path(args.output).write_text(
        json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print("CROWD_MOOD_TEST_ONLY complete")
    print(f"Input: {args.input}")
    print(f"Output: {args.output}")
    print(f"Retail history: {args.retail_history}")
    print("Retail selected:", report.get("retail_record_selected"))
    print("Retail selection error:", report.get("retail_selection_error"))
    print("API requests: 0 | Google Trends: not used | data.json: unchanged")
    for name, result in report["results"].items():
        print(f'{name}: {result["score"] if result["score"] is not None else "NO DATA"} · {result["label"]}')


if __name__ == "__main__":
    main()
