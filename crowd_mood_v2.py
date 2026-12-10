#!/usr/bin/env python3
"""Refresh the isolated TRINETRA Crowd Mood panel using Google Trends Related Queries.

This runs after a requested PDMP Trends scan. It uses NIFTY/Sensex Top and
Rising related queries, and never writes the legacy trends object used by
Main Score or Trap Detector.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import time
from pathlib import Path
from zoneinfo import ZoneInfo


import fetch_and_score as fas


TREND_BASE_TERMS = ["nifty", "sensex"]
ANCHOR = "nifty"
TREND_BULL_WORDS = [
    "target", "rally", "rise", "up", "high", "record", "buy", "bull", "bullish",
    "jump", "surge", "gain", "टारगेट", "रैली", "तेज़ी", "उछाल", "ऊपर", "बुलिश", "खरीद",
]
TREND_BEAR_WORDS = [
    "fall", "crash", "down", "drop", "low", "sell", "bear", "bearish", "slump",
    "decline", "sell-off", "गिरावट", "गिरेगा", "नीचे", "मंदी", "बेयरिश", "बिकवाली",
]
TREND_MIN_WEIGHT = 20
CROWD_EXTREME = 70
CROWD_LOW = 30
CROWD_MOOD_SLOTS_IST = ((7, 30), (9, 30), (11, 30), (13, 30), (15, 0), (20, 30))
QUESTION_HIGHLIGHTS = [
    {"term": "kya share market girega", "direction": "bearish"},
    {"term": "kya share market upar jayega", "direction": "bullish"},
]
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


def _trend_tokens(query: str) -> set[str]:
    return set(re.findall(r"[\w\u0900-\u097F-]+", query.lower()))


def trend_dir(query: str):
    """Classify a related query as bull, bear, or None when ambiguous/unclassified."""
    tokens = _trend_tokens(query)
    bull = any(word.lower() in tokens for word in TREND_BULL_WORDS)
    bear = any(word.lower() in tokens for word in TREND_BEAR_WORDS)
    if bull and not bear:
        return "bull"
    if bear and not bull:
        return "bear"
    return None


def _trend_weight(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 100.0  # Google Trends "Breakout" value


def _trend_aggregate(queries: dict) -> dict:
    """Same directional weighting and thresholds as fetch_and_score_with_stock (1).py."""
    bull_weight = bear_weight = 0.0
    crowd_terms, spikes = [], []
    for item in queries.values():
        direction = trend_dir(item["term"])
        if direction == "bull":
            bull_weight += item["weight"]
        elif direction == "bear":
            bear_weight += item["weight"]
        if direction:
            crowd_terms.append({
                "term": item["term"], "dir": direction,
                "now": round(item["weight"], 1), "avg": round(item["weight"], 1),
                "today_pct": None, "yesterday_pct": None,
            })
        if item.get("rising"):
            try:
                relevant, stock = fas.match_relevant(item["term"])
                if relevant:
                    spikes.append({
                        "query": item["term"], "value": str(round(item["weight"])),
                        "stock": stock,
                    })
            except Exception:
                pass

    crowd_terms.sort(key=lambda row: row["now"], reverse=True)
    rising_all = [item for item in queries.values() if item.get("rising")]
    hidden = max(0, len(rising_all) - len(spikes))
    if bull_weight < TREND_MIN_WEIGHT or bear_weight < TREND_MIN_WEIGHT:
        pct, label = None, "पर्याप्त खोज डेटा नहीं"
        fear_greed_label, fear_pct = "पर्याप्त डेटा नहीं", None
    else:
        pct = round(bull_weight / (bull_weight + bear_weight) * 100)
        if pct >= CROWD_EXTREME:
            label = "ज़्यादातर बुलिश सोच"
        elif pct <= CROWD_LOW:
            label = "ज़्यादातर बियरिश सोच"
        else:
            label = "सोच बँटी हुई"
        fear_pct = 100 - pct
        fear_greed_label = (
            "लालच / बुलिश ज़ोर" if pct >= 60
            else ("डर / बियरिश ज़ोर" if pct <= 40 else "संतुलित")
        )
    return {
        "crowd_bull_pct": pct,
        "crowd_label": label,
        "bull_sum_pct": round(bull_weight, 1),
        "bear_sum_pct": round(bear_weight, 1),
        "min_side_pct": TREND_MIN_WEIGHT,
        "crowd_terms": crowd_terms[:20],
        "spikes": spikes[:10],
        "hidden_spikes": hidden,
        "fear_greed": {
            "greed_pct": pct, "fear_pct": fear_pct, "label": fear_greed_label,
        },
        "queries_total": len(queries),
    }


@fas._google_trends_request_throttle
def _trends_once() -> dict:
    """Fetch NIFTY/Sensex interest and their Top/Rising related queries for 7 days."""
    py = fas._trinetra_trendreq(
        hl="en-IN", tz=-330, timeout=(10, 25), retries=0, backoff_factor=0
    )
    probe = py._trinetra_response_probe
    try:
        py.build_payload(TREND_BASE_TERMS, timeframe="now 7-d", geo="IN")
        frame = py.interest_over_time()
    except Exception as exc:
        detail = fas._google_trends_response_note(probe)
        raise RuntimeError(
            f"Google Trends anchor request failed: {type(exc).__name__}: {exc} {detail}"
        ) from exc
    if frame is None or frame.empty or not all(term in frame.columns for term in TREND_BASE_TERMS):
        raise ValueError("Google Trends ने NIFTY/Sensex का पूरा आधार डेटा नहीं दिया")
    frame = frame[TREND_BASE_TERMS].fillna(0)
    if float(frame.values.max()) <= 0:
        raise ValueError("NIFTY/Sensex की खोज-रुचि शून्य है")
    base = float(frame.mean(axis=1).mean())
    recent = float(frame.tail(24).mean(axis=1).mean())
    attention = round(recent - base, 1)

    queries = {}
    for keyword in TREND_BASE_TERMS:
        time.sleep(5)
        try:
            py.build_payload([keyword], timeframe="now 7-d", geo="IN")
            related = py.related_queries().get(keyword, {}) or {}
        except Exception as exc:
            detail = fas._google_trends_response_note(probe)
            raise RuntimeError(
                f"Google Trends related query failed for {keyword}: {type(exc).__name__}: {exc} {detail}"
            ) from exc
        for kind in ("top", "rising"):
            table = related.get(kind)
            if table is None or table.empty:
                continue
            for _, row in table.head(25).iterrows():
                phrase = str(row.get("query", "")).strip()
                if not phrase or phrase.lower() in TREND_BASE_TERMS:
                    continue
                weight = _trend_weight(row.get("value"))
                key = phrase.lower()
                previous = queries.get(key)
                is_rising = (kind == "rising") or bool(previous and previous.get("rising"))
                if previous is None or previous["weight"] < weight:
                    queries[key] = {
                        "term": phrase, "weight": weight, "rising": is_rising,
                    }
                else:
                    previous["rising"] = is_rising

    aggregate = _trend_aggregate(queries)
    pct = aggregate["crowd_bull_pct"]
    state = (
        "NO DATA" if pct is None else
        "EXTREMELY BULLISH" if pct >= 70 else
        "EXTREMELY BEARISH" if pct <= 30 else
        "BULLISH" if pct > 50 else
        "BEARISH" if pct < 50 else "NEUTRAL"
    )
    now = dt.datetime.now(dt.timezone.utc)
    out = {
        "ok": True,
        "stale": False,
        "source": "Google Trends Related Queries · Top + Rising · India",
        "source_data_time": now.isoformat(),
        "valid_until_utc": next_crowd_mood_slot_utc(now).isoformat(),
        "source_timeframe": "now 7-d",
        "today_basis": "now_7d_related_queries",
        "bullish_pct": pct,
        "bearish_pct": (100 - pct) if pct is not None else None,
        "state": state,
        "attention_vs_average": attention,
        "formula": "bullish_weight/(bullish_weight+bearish_weight)*100; bearish=100-bullish; neutral/unclassified queries excluded",
        **aggregate,
    }
    return out


def fetch_trends() -> dict:
    """Retry the Related Queries scan on Google rate limits, matching the uploaded file."""
    try:
        import pytrends  # noqa: F401
    except Exception as exc:
        return {"ok": False, "error": f"pytrends नहीं मिला: {exc}"}

    last_error = ""
    for attempt in range(3):
        try:
            return _trends_once()
        except Exception as exc:
            last_error = str(exc)
            print(f"CROWD_MOOD_RELATED_QUERIES attempt={attempt + 1} failed: {last_error}")
            if attempt < 2:
                rate_limited = "429" in last_error or "too many requests" in last_error.lower()
                time.sleep(120 if rate_limited else 60)
    return {"ok": False, "error": f"Google Trends Related Queries असफल: {last_error}"}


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


def _combined_question_score(mood: dict, highlights: dict, legacy_trends: dict) -> dict:
    """Blend the legacy three-way search mix with the two question indices at 50/50."""
    try:
        if not isinstance(legacy_trends, dict) or legacy_trends.get("ok") is not True or legacy_trends.get("stale"):
            raise ValueError("fresh What People Are Searching data missing")
        if legacy_trends.get("today_bull_pct") is None or legacy_trends.get("today_basis") == "related_queries_7d":
            raise ValueError("current three-way search mix missing")
        main = {
            "bull": float(legacy_trends["bull_score_pct"]),
            "bear": float(legacy_trends["bear_score_pct"]),
            "neutral": float(legacy_trends["neutral_score_pct"]),
        }
        if (not all(math.isfinite(v) and 0 <= v <= 100 for v in main.values())
                or abs(sum(main.values()) - 100.0) > 0.2):
            raise ValueError("invalid three-way search mix")
        items = highlights.get("items") if isinstance(highlights, dict) and highlights.get("ok") is True else None
        if not isinstance(items, list):
            raise ValueError("question highlights missing")
        bear_item = next((x for x in items if x.get("term") == QUESTION_HIGHLIGHTS[0]["term"] and x.get("direction") == "bearish"), None)
        bull_item = next((x for x in items if x.get("term") == QUESTION_HIGHLIGHTS[1]["term"] and x.get("direction") == "bullish"), None)
        if bear_item is None or bull_item is None:
            raise ValueError("both question highlights required")
        bear_interest = float(bear_item["interest"])
        bull_interest = float(bull_item["interest"])
        if (not math.isfinite(bear_interest) or not math.isfinite(bull_interest)
                or bear_interest < 0 or bull_interest < 0 or bear_interest + bull_interest <= 0):
            raise ValueError("invalid question interest")
        q_bear = bear_interest / (bear_interest + bull_interest) * 100.0
        q_bull = 100.0 - q_bear
        combined = {
            "bull": round((main["bull"] + q_bull) / 2.0 + 1e-10, 1),
            "bear": round((main["bear"] + q_bear) / 2.0 + 1e-10, 1),
            "neutral": round(main["neutral"] / 2.0 + 1e-10, 1),
        }
        if abs(sum(combined.values()) - 100.0) > 0.2:
            raise ValueError("combined three-way percentages do not total 100")
        main_directional_total = main["bull"] + main["bear"]
        if main_directional_total < 1.0:
            raise ValueError("main directional search mix is too small")
        main_directional_bear = main["bear"] / main_directional_total * 100.0
        main_directional_bull = 100.0 - main_directional_bear
        trap_bear = round((main_directional_bear + q_bear) / 2.0 + 1e-10, 1)
        trap_bull = round(100.0 - trap_bear + 1e-10, 1)
        if trap_bull >= CROWD_EXTREME:
            trap_state = "EXTREMELY BULLISH"
        elif trap_bear >= CROWD_EXTREME:
            trap_state = "EXTREMELY BEARISH"
        elif trap_bull > 50:
            trap_state = "BULLISH"
        elif trap_bear > 50:
            trap_state = "BEARISH"
        else:
            trap_state = "NEUTRAL"
        directional_total = combined["bull"] + combined["bear"]
        if directional_total < 1.0:
            directional_bull = directional_bear = 50.0
            state = "NEUTRAL"
        else:
            directional_bull = combined["bull"] / directional_total * 100.0
            directional_bear = 100.0 - directional_bull
            if directional_bull >= CROWD_EXTREME:
                state = "EXTREMELY BULLISH"
            elif directional_bear >= CROWD_EXTREME:
                state = "EXTREMELY BEARISH"
            elif directional_bull > 50:
                state = "BULLISH"
            elif directional_bear > 50:
                state = "BEARISH"
            else:
                state = "NEUTRAL"
        return {
            "combined_ok": True,
            "main_bullish_pct": main["bull"],
            "main_bearish_pct": main["bear"],
            "main_neutral_pct": main["neutral"],
            "question_bearish_pct": round(q_bear + 1e-10, 1),
            "question_bullish_pct": round(q_bull + 1e-10, 1),
            "combined_bullish_pct": combined["bull"],
            "combined_bearish_pct": combined["bear"],
            "combined_neutral_pct": combined["neutral"],
            "combined_directional_bullish_pct": round(directional_bull + 1e-10, 1),
            "combined_directional_bearish_pct": round(directional_bear + 1e-10, 1),
            "combined_state": state,
            "combined_basis": "equal_weight_three_way_search_mix_and_question_interest",
            "combined_formula": "each_of_bull_bear_neutral=(legacy_three_way_pct+question_pair_pct)/2; question_neutral=0",
            "trap_main_directional_bullish_pct": round(main_directional_bull + 1e-10, 1),
            "trap_main_directional_bearish_pct": round(main_directional_bear + 1e-10, 1),
            "trap_question_directional_bullish_pct": round(q_bull + 1e-10, 1),
            "trap_question_directional_bearish_pct": round(q_bear + 1e-10, 1),
            "trap_combined_bullish_pct": trap_bull,
            "trap_combined_bearish_pct": trap_bear,
            "trap_state": trap_state,
            "trap_basis": "equal_weight_main_directional_split_and_question_pair_directional_split",
            "trap_formula": "trap_bearish=(main_bear/(main_bull+main_bear)*100+question_bear/(question_bear+question_bull)*100)/2; trap_bullish=100-trap_bearish",
        }
    except (KeyError, TypeError, ValueError, OverflowError):
        return {"combined_ok": False, "combined_basis": "equal_weight_three_way_search_mix_and_question_interest"}



def refresh_data_file(path: Path = Path("data.json")) -> bool:
    data = json.loads(path.read_text(encoding="utf-8"))
    seed = data.get("crowd_mood_seed") or {}
    if seed.get("requested") is not True:
        print("CROWD_MOOD_RELATED_QUERIES_SKIP: no new scheduled/manual Trends scan requested")
        return False

    # A failed scheduled run must not leave the previous Crowd Mood visible.
    try:
        mood = fetch_trends()
        if mood.get("ok") is not True:
            raise RuntimeError(mood.get("error") or "Related Queries scan failed")
        try:
            mood["question_highlights"] = fetch_question_highlights()
            print("CROWD_MOOD_QUESTION_HIGHLIGHTS_COMPLETE items=2 separate_group=1")
            mood.update(_combined_question_score(mood, mood["question_highlights"], data.get("trends") or {}))
            print(f"CROWD_MOOD_COMBINED_SCORE ok={mood.get('combined_ok')} bull={mood.get('combined_bullish_pct')} bear={mood.get('combined_bearish_pct')}")
        except Exception as question_exc:
            mood["question_highlights"] = {"ok": False, "items": []}
            mood.update(_combined_question_score(mood, mood["question_highlights"], data.get("trends") or {}))
            print(
                "CROWD_MOOD_QUESTION_HIGHLIGHTS_FAILED "
                f"reason={type(question_exc).__name__}: {str(question_exc)[:240]}"
            )
        data["crowd_mood"] = mood
        seed["requested"] = False
        seed["status"] = "complete"
        print(
            "CROWD_MOOD_RELATED_QUERIES_COMPLETE "
            f"queries={mood.get('queries_total', 0)} "
            f"bull={mood.get('bull_sum_pct', 0)} bear={mood.get('bear_sum_pct', 0)}"
        )
    except Exception as exc:
        data["crowd_mood"] = {
            "ok": False,
            "stale": False,
            "error": f"Google Trends Related Queries सत्यापन असफल: {type(exc).__name__}: {str(exc)[:220]}",
            "question_highlights": {"ok": False, "items": []},
        }
        seed["requested"] = False
        seed["status"] = "failed_related_queries"
        print(f"CROWD_MOOD_RELATED_QUERIES_FAILED reason={type(exc).__name__}: {str(exc)[:320]}")

    data["crowd_mood_seed"] = seed
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    return True

if __name__ == "__main__":
    refresh_data_file()
