#!/usr/bin/env python3
"""Convert the saved Termux Google Trends scan into a dashboard-safe Retail Mood file.

Run from the repository root:
    python google_trends_phone_test/publish_crowd_mood.py

This reads local JSON and fetch_and_score.py only. It sends no Google Trends requests.
"""
from __future__ import annotations

import ast
import json
import math
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INPUT = Path(__file__).resolve().parent / "phone_crowd_mood.json"
PRODUCTION = ROOT / "fetch_and_score.py"
OUTPUT = ROOT / "crowd_mood_phone.json"

ANCHOR = "nifty"
BULL_TERMS = [
    "market rally", "market recovery", "nifty breakout", "stock market gains",
    "बाजार में तेजी", "शेयर बाजार में तेजी", "निफ्टी में तेजी", "बाजार में चढ़ाव",
    "nifty rally", "sensex rally", "bank nifty breakout",
    "सेंसेक्स में तेजी", "बैंक निफ्टी में तेजी", "निफ्टी ऊपर जाएगा",
    "stock market rally", "nifty record high", "sensex jumps", "share market tezi",
    "sensex ucchal", "market upar", "शेयर बाज़ार तेजी", "सेंसेक्स उछाल",
]
BEAR_TERMS = [
    "market fall", "market crash", "market correction", "market sell-off",
    "बाजार में गिरावट", "शेयर बाजार में गिरावट", "निफ्टी में गिरावट", "बाजार में बिकवाली",
    "nifty correction", "sensex correction", "nifty sell on rise", "sensex crash",
    "निफ्टी में करेक्शन", "सेंसेक्स में करेक्शन", "तेजी पर बिकवाली", "सेंसेक्स में भारी गिरावट",
    "stock market crash", "nifty falls", "sensex dhadam", "share market gir gaya",
    "market girawat", "शेयर बाज़ार गिरावट", "सेंसेक्स धड़ाम",
]
NEUTRAL_TERMS = ["nifty today", "sensex live", "stock market today"]
INFORMATIONAL_TERMS = ["stocks to buy", "शेयर खरीदने चाहिए"]
GROUPS = {
    "bull": [f"bull_{i}" for i in range(1, 7)],
    "bear": [f"bear_{i}" for i in range(1, 7)],
    "neutral": ["neutral_1"],
    "informational": ["informational_1"],
}
EXPECTED_GROUP_COUNT = 15
CROWD_EXTREME, CROWD_LOW = 70, 30
MIN_SIDE_WEIGHT = 0.01
BULL_WORDS = set("""target rally rise up upar high record bull bullish jump jumps surge gain gains breakout recovery recover bounce uptrend tezi tez badhega badhegi chadhega chadhav चढ़ाव ucchal टारगेट रैली तेज़ी तेजी उछाल ऊपर बुलिश बढ़ेगा बढ़ेगी रिकवरी ब्रेकआउट""".split())
BEAR_WORDS = set("""fall falls crash down drop low bear bearish slump decline sell-off selloff correction correct downtrend weakness gir girawat gaya girega giregi neeche mandi tutega dhadam गिरावट गिरेगा गिरेगी नीचे मंदी बेयरिश बिकवाली टूटेगा धड़ाम करेक्शन""".split())
NEUTRAL_WORDS = set("""sideways sideway flat stable stability rangebound range-bound consolidation consolidating unchanged steady today live price option chain prediction current आज लाइव भाव कीमत ऑप्शन चेन भविष्यवाणी वर्तमान सपाट स्थिर""".split())
INFO_WORDS = set("""news chart index market stock share sensex nifty bank expiry what meaning history hours volume oi fii dii buy buying खरीद खरीदने चाहिए समाचार चार्ट शेयर बाजार बाज़ार निफ्टी सेंसेक्स बैंक ऑप्शन चेन भविष्यवाणी""".split())
EXPECTED_KEYWORD_COUNT = 50
MAX_TIME_DRIFT_HOURS = 6.0
IST = timezone(timedelta(hours=5, minutes=30))


def next_valid_until(captured_dt):
    local = captured_dt.astimezone(IST)
    slots = [(7, 30), (9, 30), (11, 30), (13, 30),
             (15, 30), (17, 30), (19, 30), (21, 30)]
    candidates = []
    for day_offset in (0, 1):
        day = local.date() + timedelta(days=day_offset)
        for hour, minute in slots:
            candidate = datetime(
                day.year, day.month, day.day,
                hour, minute, tzinfo=IST
            )
            if candidate > local:
                candidates.append(candidate)
    if not candidates:
        raise ValueError("Could not calculate next schedule slot")
    return min(candidates).astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def termux_direction(term):
    if str(term or "").lower() in {"nifty sell on rise", "तेजी पर बिकवाली"}:
        return "bear"
    tokens = set(re.findall(r"[\w\u0900-\u097F-]+", str(term or "").lower()))
    bull = bool(tokens & BULL_WORDS)
    bear = bool(tokens & BEAR_WORDS)
    if bull and not bear:
        return "bull"
    if bear and not bull:
        return "bear"
    if not bull and not bear and tokens & NEUTRAL_WORDS:
        return "neutral"
    if not bull and not bear and tokens & INFO_WORDS:
        return "informational"
    return None


def parse_time(value):
    result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return result


def main():
    if not INPUT.is_file():
        raise FileNotFoundError(f"Saved phone scan not found: {INPUT}")
    if not PRODUCTION.is_file():
        raise FileNotFoundError(f"Production source not found: {PRODUCTION}")

    payload = json.loads(INPUT.read_text(encoding="utf-8"))
    if payload.get("status") != "COMPLETE":
        raise ValueError(f"Phone scan status is not COMPLETE: {payload.get('status')}")
    captured = payload.get("captured_at_utc")
    if not captured:
        raise ValueError("captured_at_utc missing from phone scan")
    captured_dt = parse_time(captured)
    if captured_dt.tzinfo is None:
        raise ValueError("captured_at_utc must include a timezone")

    source_groups = payload.get("groups")
    if not isinstance(source_groups, dict):
        raise ValueError("groups object missing from phone scan")

    expected_terms = {
        "bull": BULL_TERMS,
        "bear": BEAR_TERMS,
        "neutral": NEUTRAL_TERMS,
        "informational": INFORMATIONAL_TERMS,
    }
    term_lists_match = True
    for direction, names in GROUPS.items():
        actual = [term for name in names for term in source_groups.get(name, {}).get("terms", [])]
        expected = expected_terms[direction]
        if len(actual) != len(expected) or len(set(map(str.lower, actual))) != len(actual):
            term_lists_match = False
        if set(map(str.lower, actual)) != set(map(str.lower, expected)):
            term_lists_match = False
    if not term_lists_match:
        raise ValueError("Phone keyword lists do not exactly match Production keyword lists")

    expected_names = ["base"] + [name for names in GROUPS.values() for name in names]
    if any(name not in source_groups for name in expected_names):
        missing = [name for name in expected_names if name not in source_groups]
        raise ValueError("Required scan groups missing: " + ", ".join(missing))

    frames = {}
    for name in expected_names:
        rows = source_groups[name].get("rows", [])
        if not rows:
            raise ValueError(f"{name}: no observations")
        frame = pd.DataFrame(rows)
        if "time" not in frame.columns or ANCHOR not in frame.columns:
            raise ValueError(f"{name}: time or anchor column missing")
        frame["time"] = pd.to_datetime(frame["time"], errors="raise")
        if frame["time"].duplicated().any():
            raise ValueError(f"{name}: duplicate timestamps")
        frame = frame.set_index("time").sort_index()
        frames[name] = frame

    base = frames["base"]
    base_start, base_end = base.index.min(), base.index.max()
    max_drift = 0.0
    for name in expected_names[1:]:
        frame = frames[name]
        drift = max(
            abs((frame.index.min() - base_start).total_seconds()),
            abs((frame.index.max() - base_end).total_seconds()),
        ) / 3600.0
        max_drift = max(max_drift, drift)
        if drift > MAX_TIME_DRIFT_HOURS:
            raise ValueError(f"{name}: timestamp drift {drift:.2f}h exceeds production limit")

    queries = {}
    for direction, names in GROUPS.items():
        for name in names:
            frame = frames[name]
            anchor_recent = float(frame[ANCHOR].iloc[:-1].mean())
            if not math.isfinite(anchor_recent) or anchor_recent <= 0:
                raise ValueError(f"{name}: anchor recent average is zero/invalid")
            for term in source_groups[name].get("terms", []):
                if term not in frame.columns:
                    raise ValueError(f"{name}: keyword column missing: {term}")
                recent = float(frame[term].iloc[:-1].mean())
                weight = max(0.0, recent / anchor_recent * 100.0)
                queries[str(term).lower()] = {
                    "term": str(term),
                    "weight": weight,
                    "direction": termux_direction(term),
                }

    if len(queries) != EXPECTED_KEYWORD_COUNT:
        raise ValueError(f"Expected {EXPECTED_KEYWORD_COUNT} unique keywords; found {len(queries)}")

    totals = {"bull": 0.0, "bear": 0.0, "neutral": 0.0, "informational": 0.0}
    unclassified = []
    for item in queries.values():
        direction = item["direction"]
        if direction in totals:
            totals[direction] += item["weight"]
        else:
            unclassified.append(item["term"])

    total = totals["bull"] + totals["bear"] + totals["neutral"]
    minimum = MIN_SIDE_WEIGHT
    if total < minimum:
        raise ValueError("Classified Google Trends total is zero/insufficient")
    if totals["bull"] < minimum or totals["bear"] < minimum:
        raise ValueError("Both Bullish and Bearish groups must have real non-zero weight")

    bull_pct = round(totals["bull"] / total * 100.0, 1)
    bear_pct = round(totals["bear"] / total * 100.0, 1)
    neutral_pct = round(totals["neutral"] / total * 100.0, 1)
    # Production classifies the rounded component percentages, not the raw totals.
    directional_total = bull_pct + bear_pct
    directional_bull_pct = round(bull_pct / directional_total * 100.0, 1) if directional_total >= minimum else None

    if directional_total < 1.0:
        mood = "NEUTRAL"
    elif directional_bull_pct >= float(CROWD_EXTREME):
        mood = "BULLISH"
    elif directional_bull_pct <= float(CROWD_LOW):
        mood = "BEARISH"
    elif directional_bull_pct > 50:
        mood = "BULLISH"
    elif directional_bull_pct < 50:
        mood = "BEARISH"
    else:
        mood = "NEUTRAL"

    trends = {
        "ok": True,
        "stale": False,
        "today_bull_pct": directional_bull_pct,
        "today_basis": "now_1d_anchor_relative",
        "bull_score_pct": bull_pct,
        "bear_score_pct": bear_pct,
        "neutral_score_pct": neutral_pct,
        "bull_sum_pct": round(totals["bull"], 2),
        "bear_sum_pct": round(totals["bear"], 2),
        "neutral_sum_pct": round(totals["neutral"], 2),
        "informational_sum_pct": round(totals["informational"], 2),
        "as_of": captured,
        "source_label": "Termux · Google Trends · 24 घंटे",
        "source_timeframe": payload.get("timeframe", "now 1-d"),
        "crowd_label": mood,
        "crowd_terms": [
            {"term": item["term"], "dir": item["direction"], "now": round(item["weight"], 2)}
            for item in sorted(queries.values(), key=lambda value: value["weight"], reverse=True)
        ],
    }
    output = {
        "schema_version": 1,
        "status": "COMPLETE",
        "source": "Termux pytrends",
        "timeframe": payload.get("timeframe", "now 1-d"),
        "captured_at_utc": captured,
        "valid_until_utc": next_valid_until(captured_dt),
        "generated_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "requests_completed": payload.get("requests_completed"),
        "validation": {
            "passed": True,
            "group_count": len(expected_names),
            "keyword_count": len(queries),
            "term_lists_match": True,
            "time_alignment_ok": max_drift <= MAX_TIME_DRIFT_HOURS,
            "time_diff_hours": round(max_drift, 3),
            "both_directional_groups_nonzero": totals["bull"] >= minimum and totals["bear"] >= minimum,
            "unclassified_terms": unclassified,
        },
        "trends": trends,
    }
    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(f"Saved dashboard mood file: {OUTPUT}")
    print(f"Captured at UTC: {captured}")
    print(f"Production mood: {mood}")
    print(f"Bullish/Bearish/Neutral: {bull_pct:.1f}/{bear_pct:.1f}/{neutral_pct:.1f}")
    print(f"Directional Bullish: {directional_bull_pct}%")
    print(f"Time alignment max drift: {max_drift:.3f}h")
    print("Crowd Mood valid until:", output["valid_until_utc"])


if __name__ == "__main__":
    main()
