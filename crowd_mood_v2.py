#!/usr/bin/env python3
"""Refresh the isolated 35-phrase TRINETRA Crowd Mood panel.

This runs after a successful PDMP Scan. It reuses matching legacy phrase
readings and fetches only missing approved phrases. It never
writes the legacy trends object used by Main Score or Trap Detector.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

import fetch_and_score as fas


BULL_TERMS = [
    "market rally", "market recovery", "nifty breakout", "stock market gains",
    "निफ्टी में तेजी", "nifty rally", "sensex rally", "stocks to buy",
    "सेंसेक्स में तेजी", "निफ्टी ऊपर जाएगा", "शेयर खरीदने चाहिए", "stock market rally",
    "nifty record high", "share market tezi", "market upar jayega", "Nifty buy on dip",
]
BEAR_TERMS = [
    "market fall", "market crash", "market correction", "बाजार में गिरावट",
    "शेयर बाजार में गिरावट", "बाजार में बिकवाली", "nifty correction", "sensex correction",
    "nifty sell on rise", "sensex crash", "तेजी पर बिकवाली", "सेंसेक्स में भारी गिरावट",
    "stock market crash", "nifty fall", "market girawat", "शेयर बाज़ार गिरावट",
]
NEUTRAL_TERMS = ["nifty today", "sensex live", "stock market today"]
QUESTION_HIGHLIGHTS = [
    {"term": "kya share market girega", "direction": "bearish"},
    {"term": "kya share market upar jayega", "direction": "bullish"},
]
ANCHOR = "nifty"
EXPECTED_TOTAL = 35
CROWD_MOOD_SLOTS_IST = ((7, 30), (9, 30), (11, 30), (13, 30), (15, 0), (20, 30))


def next_crowd_mood_slot_utc(now: dt.datetime) -> dt.datetime:
    """Return the next scheduled Crowd Mood slot (IST), not a fixed TTL."""
    ist = ZoneInfo("Asia/Kolkata")
    local_now = now.astimezone(ist)
    for hour, minute in CROWD_MOOD_SLOTS_IST:
        candidate = local_now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if candidate > local_now:
            return candidate.astimezone(dt.timezone.utc)
    tomorrow = (local_now + dt.timedelta(days=1)).replace(
        hour=CROWD_MOOD_SLOTS_IST[0][0], minute=CROWD_MOOD_SLOTS_IST[0][1],
        second=0, microsecond=0,
    )
    return tomorrow.astimezone(dt.timezone.utc)


def build_crowd_mood_payload(seed: dict, extra_weights: dict[str, float],
                             extra_times: list[dt.datetime]) -> dict:
    """Combine fresh legacy weights with separately fetched missing phrases."""
    if not isinstance(seed, dict) or seed.get("ok") is not True:
        raise ValueError("इस PDMP Trends scan में Crowd Mood seed सफल नहीं था")
    legacy = seed.get("terms")
    if not isinstance(legacy, list):
        raise ValueError("Crowd Mood legacy phrase seed उपलब्ध नहीं")
    legacy_weights = {}
    for item in legacy:
        if isinstance(item, dict) and item.get("term") is not None:
            try:
                value = float(item.get("now"))
            except (TypeError, ValueError):
                continue
            if math.isfinite(value) and value >= 0:
                legacy_weights[str(item["term"])] = value

    directions = {term: "bull" for term in BULL_TERMS}
    directions.update({term: "bear" for term in BEAR_TERMS})
    directions.update({term: "neutral" for term in NEUTRAL_TERMS})
    if len(directions) != EXPECTED_TOTAL:
        raise ValueError(f"Phrase list duplicate/mismatch: {len(directions)}/35")

    missing = [term for term in directions if term not in legacy_weights]
    reusable = len(set(legacy_weights).intersection(directions))
    expected_groups = math.ceil(len(missing) / 4)
    if len(extra_weights) != len(missing) or any(term not in extra_weights for term in missing):
        raise ValueError(f"Crowd Mood phrase coverage mismatch: {len(extra_weights)} weights for {len(missing)} missing phrases")
    if reusable + len(missing) != EXPECTED_TOTAL:
        raise ValueError("Crowd Mood seed and supplemental phrase coverage do not total 35")

    weights = {term: legacy_weights[term] for term in directions if term in legacy_weights}
    weights.update({term: float(extra_weights[term]) for term in missing})
    if len(weights) != EXPECTED_TOTAL or any(not math.isfinite(v) or v < 0 for v in weights.values()):
        raise ValueError("Crowd Mood final 35-phrase weights are invalid")

    source_stamp = fas.parse_utc_timestamp(seed.get("source_data_time"))
    if source_stamp is None:
        raise ValueError("Crowd Mood seed timestamp missing or invalid")
    stamps = [source_stamp] + [
        stamp.astimezone(dt.timezone.utc) if stamp.tzinfo else stamp.replace(tzinfo=dt.timezone.utc)
        for stamp in extra_times
    ]
    if len(extra_times) != expected_groups:
        raise ValueError(f"Crowd Mood additional timestamp coverage mismatch: {len(extra_times)}/{expected_groups}")
    now = dt.datetime.now(dt.timezone.utc)
    drift = (max(stamps) - min(stamps)).total_seconds() / 60
    age = (now - max(stamps)).total_seconds() / 60
    if drift > 45 or age < -10:
        raise ValueError(f"Crowd Mood observations stale/misaligned: age={age:.1f}m drift={drift:.1f}m")

    bull_sum = sum(weights[t] for t in BULL_TERMS)
    bear_sum = sum(weights[t] for t in BEAR_TERMS)
    neutral_sum = sum(weights[t] for t in NEUTRAL_TERMS)
    directional_sum = bull_sum + bear_sum
    all_sum = directional_sum + neutral_sum
    if all_sum < 0.01 or directional_sum < 0.01:
        raise ValueError(f"Crowd Mood directional interest insufficient: bull={bull_sum:.3f} bear={bear_sum:.3f}")

    bullish_pct = round(bull_sum / directional_sum * 100, 1)
    bearish_pct = round(100.0 - bullish_pct, 1)
    neutral_share = round(neutral_sum / all_sum * 100, 1)
    if bullish_pct >= 70:
        state = "EXTREMELY BULLISH"
    elif bullish_pct <= 30:
        state = "EXTREMELY BEARISH"
    elif bullish_pct > 50:
        state = "BULLISH"
    elif bullish_pct < 50:
        state = "BEARISH"
    else:
        state = "NEUTRAL"

    return {
        "ok": True, "stale": False,
        "source": "Google Trends now 1-d; NIFTY-anchor-relative",
        "source_data_time": max(stamps).isoformat(),
        "valid_until_utc": next_crowd_mood_slot_utc(now).isoformat(),
        "source_timeframe": "now 1-d",
        "today_basis": "now_1d_anchor_relative_35_phrase_crowd_only",
        "bullish_pct": bullish_pct, "bearish_pct": bearish_pct,
        "neutral_search_share_pct": neutral_share,
        "bullish_interest": round(bull_sum, 3),
        "bearish_interest": round(bear_sum, 3),
        "neutral_interest": round(neutral_sum, 3),
        "directional_interest": round(directional_sum, 3),
        "state": state, "phrase_count": EXPECTED_TOTAL,
        "bullish_phrase_count": len(BULL_TERMS), "bearish_phrase_count": len(BEAR_TERMS),
        "neutral_phrase_count": len(NEUTRAL_TERMS),
        "legacy_phrases_reused": reusable, "additional_phrases_fetched": len(missing),
        "additional_requests_completed": expected_groups, "request_groups_total": expected_groups,
        "formula": "bullish_interest/(bullish_interest+bearish_interest); neutral_search_share=neutral_interest/(bullish+bearish+neutral)",
    }


@fas._google_trends_request_throttle
def fetch_extra_phrase_weights(terms: list[str]) -> tuple[dict[str, float], list[dt.datetime]]:
    """Fetch missing phrases in anchor-relative groups under the shared request policy."""
    from pytrends.request import TrendReq

    py = fas._trinetra_trendreq(
        hl="en-IN", tz=-330, timeout=(10, 25), retries=0, backoff_factor=0
    )
    probe = py._trinetra_response_probe
    weights: dict[str, float] = {}
    stamps: list[dt.datetime] = []
    for offset in range(0, len(terms), 4):
        batch = terms[offset:offset + 4]
        try:
            py.build_payload([ANCHOR] + batch, timeframe="now 1-d", geo="IN")
            frame = py.interest_over_time()
        except Exception as exc:
            detail = fas._google_trends_response_note(probe)
            raise RuntimeError(f"Crowd Mood extra group failed: {type(exc).__name__}: {exc} {detail}") from exc
        if frame is None or frame.empty or ANCHOR not in frame.columns or len(frame) < 2:
            raise ValueError("Crowd Mood extra group returned incomplete NIFTY anchor data")
        frame = frame.fillna(0)
        stamp = frame.index[-1]
        stamp = stamp.to_pydatetime() if hasattr(stamp, "to_pydatetime") else stamp
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=dt.timezone.utc)
        stamps.append(stamp.astimezone(dt.timezone.utc))
        anchor_avg = float(frame[ANCHOR].iloc[:-1].mean())
        if not math.isfinite(anchor_avg) or anchor_avg <= 0:
            raise ValueError("Crowd Mood extra group NIFTY anchor average is zero/invalid")
        for term in batch:
            if term not in frame.columns:
                raise ValueError(f"Crowd Mood extra keyword missing: {term}")
            weights[term] = max(0.0, float(frame[term].iloc[:-1].mean()) / anchor_avg * 100.0)
    return weights, stamps


@fas._google_trends_request_throttle
def fetch_question_highlights() -> dict:
    """Fetch the two Hinglish market-question highlights separately from the 35 phrases."""
    from pytrends.request import TrendReq

    py = fas._trinetra_trendreq(
        hl="en-IN", tz=-330, timeout=(10, 25), retries=0, backoff_factor=0
    )
    probe = py._trinetra_response_probe
    terms = [item["term"] for item in QUESTION_HIGHLIGHTS]
    try:
        py.build_payload([ANCHOR] + terms, timeframe="now 1-d", geo="IN")
        frame = py.interest_over_time()
    except Exception as exc:
        detail = fas._google_trends_response_note(probe)
        raise RuntimeError(f"Crowd Mood question highlights failed: {type(exc).__name__}: {exc} {detail}") from exc
    if frame is None or frame.empty or ANCHOR not in frame.columns or len(frame) < 2:
        raise ValueError("Crowd Mood question highlights returned incomplete NIFTY anchor data")
    frame = frame.fillna(0)
    stamp = frame.index[-1]
    stamp = stamp.to_pydatetime() if hasattr(stamp, "to_pydatetime") else stamp
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    anchor_avg = float(frame[ANCHOR].iloc[:-1].mean())
    if not math.isfinite(anchor_avg) or anchor_avg <= 0:
        raise ValueError("Crowd Mood question highlights NIFTY anchor average is zero/invalid")
    items = []
    for item in QUESTION_HIGHLIGHTS:
        term = item["term"]
        if term not in frame.columns:
            raise ValueError(f"Crowd Mood question highlight missing: {term}")
        interest = max(0.0, float(frame[term].iloc[:-1].mean()) / anchor_avg * 100.0)
        if not math.isfinite(interest):
            raise ValueError(f"Crowd Mood question highlight invalid: {term}")
        items.append({**item, "interest": round(interest, 2)})
    return {
        "ok": True, "source_timeframe": "now 1-d", "anchor": ANCHOR,
        "source_data_time": stamp.astimezone(dt.timezone.utc).isoformat(),
        "items": items,
        "basis": "separate_nifty_anchor_relative_question_interest_not_in_35_phrase_percentages",
    }


def refresh_data_file(path: Path = Path("data.json")) -> bool:
    data = json.loads(path.read_text(encoding="utf-8"))
    seed = data.get("crowd_mood_seed") or {}
    if seed.get("requested") is not True:
        print("CROWD_MOOD_V2_SKIP: no new scheduled/manual Trends scan requested")
        return False

    # The primary scan already hid the previous panel before this workflow began.
    if seed.get("ok") is not True:
        data["crowd_mood"] = {
            "ok": False, "stale": False,
            "error": "इस स्कैन में 35 वाक्यांशों के Crowd Mood के लिए वैध आधार डेटा नहीं मिला",
        }
        seed["requested"] = False
        seed["status"] = "failed_primary_seed"
    else:
        approved = list(dict.fromkeys(BULL_TERMS + BEAR_TERMS + NEUTRAL_TERMS))
        seed_terms = {x.get("term") for x in seed.get("terms", []) if isinstance(x, dict)}
        missing = [term for term in approved if term not in seed_terms]
        reusable = len(set(approved).intersection(seed_terms))
        if len(approved) != 35 or reusable + len(missing) != 35:
            data["crowd_mood"] = {
                "ok": False, "stale": False,
                "error": f"Crowd Mood seed phrase coverage invalid: reusable={reusable} additional={len(missing)} total={len(approved)}/35",
                "question_highlights": {"ok": False, "items": []},
            }
            seed["requested"] = False
            seed["status"] = "failed_seed_validation"
            data["crowd_mood_seed"] = seed
            path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            return True
        try:
            extra_weights, extra_times = fetch_extra_phrase_weights(missing)
            data["crowd_mood"] = build_crowd_mood_payload(seed, extra_weights, extra_times)
            try:
                data["crowd_mood"]["question_highlights"] = fetch_question_highlights()
                print("CROWD_MOOD_QUESTION_HIGHLIGHTS_COMPLETE items=2 separate_group=1")
            except Exception as question_exc:
                data["crowd_mood"]["question_highlights"] = {"ok": False, "items": []}
                print(f"CROWD_MOOD_QUESTION_HIGHLIGHTS_FAILED reason={type(question_exc).__name__}: {str(question_exc)[:240]}")
            seed["requested"] = False
            seed["status"] = "complete"
            print(f"CROWD_MOOD_V2_COMPLETE phrases=35 reused={len(approved) - len(missing)} extra={len(missing)} groups={(len(missing) + 3) // 4}")
        except Exception as exc:
            data["crowd_mood"] = {
                "ok": False, "stale": False,
                "error": f"Crowd Mood का अतिरिक्त सत्यापन असफल: {type(exc).__name__}: {str(exc)[:220]}",
                "question_highlights": {"ok": False, "items": []},
            }
            seed["requested"] = False
            seed["status"] = "failed_supplemental"
            print(f"CROWD_MOOD_V2_FAILED reason={type(exc).__name__}: {str(exc)[:320]}")

    data["crowd_mood_seed"] = seed
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    return True


if __name__ == "__main__":
    refresh_data_file()
