#!/usr/bin/env python3
"""Build a date-audited, raw-input snapshot for TRINETRA Market Mood Index.

This module calculates a 22-session historical research score using approved weights.
Research-only source flags are retained and never promoted to score-eligible.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path

PARTICIPANT_PATH = Path("participant_oi_history.json")
NSE_FUTURES_PATH = Path("nse_index_futures_archive.json")
NSE_CLOSE_PATH = Path("nse_index_close_archive.json")
BSE_CLOSE_PATH = Path("bse_sensex_close_archive.json")
BSE_FUTURES_PATH = Path("bse_sensex_futures_archive.json")
OUTPUT_PATH = Path("market_mood_index.json")


def load_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def finite(value):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def latest_by_date(rows):
    valid = [row for row in rows if isinstance(row, dict) and row.get("date")]
    return max(valid, key=lambda row: str(row["date"])) if valid else None


def find_close(record, aliases):
    indices = record.get("indices") or {}
    wanted = {str(item).strip().lower() for item in aliases}
    for name, value in indices.items():
        if str(name).strip().lower() in wanted:
            return finite(value)
    return None


def build_participant_component(data, target_date=None):
    rows = data.get("records") or []
    record = next((row for row in rows if target_date and str(row.get("date")) == target_date), None)
    record = record or latest_by_date(rows)
    if not record:
        return {"status": "missing", "date": None, "source": data.get("source")}
    participants = record.get("participants") or {}
    nets = {}
    for name in ("FII", "DII", "PRO"):
        value = finite((participants.get(name) or {}).get("future_index_net"))
        if value is None:
            return {"status": "incomplete", "date": record["date"], "source": record.get("source")}
        nets[name] = int(value) if value.is_integer() else value
    return {
        "status": "raw_ready",
        "date": str(record["date"]),
        "source": record.get("source") or data.get("source"),
        "unit": "contracts",
        "participants": nets,
        "combined_net": sum(nets.values()),
        "client_counted_separately": False,
    }


def build_index_component(symbol, spot_rows, futures_rows, aliases, target_date=None):
    spot_by_date = {str(row.get("date")): row for row in spot_rows if isinstance(row, dict) and row.get("date")}
    futures_by_date = {str(row.get("date")): row for row in futures_rows if isinstance(row, dict) and row.get("date")}
    common = sorted(set(spot_by_date) & set(futures_by_date))
    selected_date = target_date if target_date in common else (common[-1] if common else None)
    spot_record = spot_by_date.get(selected_date) if selected_date else latest_by_date(spot_rows)
    future_record = futures_by_date.get(selected_date) if selected_date else latest_by_date(futures_rows)
    if not spot_record or not future_record:
        return {"status": "missing", "date": None}
    if not selected_date:
        return {"status": "date_mismatch", "date": None,
                "spot_date": spot_record.get("date"), "futures_date": future_record.get("date")}
    spot = find_close(spot_record, aliases)
    contracts = [
        row for row in (future_record.get("contracts") or [])
        if isinstance(row, dict) and row.get("symbol") == symbol
        and finite(row.get("open_interest")) is not None
        and finite(row.get("change_in_oi")) is not None
    ]
    if spot is None or not contracts:
        return {"status": "incomplete", "date": future_record.get("date")}
    trade_date = str(future_record["date"])
    if str(spot_record.get("date")) != trade_date:
        return {
            "status": "date_mismatch",
            "date": trade_date,
            "spot_date": str(spot_record.get("date")),
            "futures_date": trade_date,
            "spot_close": spot,
        }
    previous_records = [row for row in spot_rows if str(row.get("date", "")) < trade_date]
    previous_record = latest_by_date(previous_records)
    previous_spot = find_close(previous_record, aliases) if previous_record else None
    if previous_spot is None:
        return {"status": "incomplete", "date": trade_date, "reason": "previous_spot_close_missing"}
    spot_change_pct = (spot - previous_spot) / previous_spot * 100.0
    session_day = dt.date.fromisoformat(trade_date)
    eligible = []
    for row in contracts:
        try:
            expiry = dt.date.fromisoformat(str(row.get("expiry")))
        except ValueError:
            continue
        if expiry >= session_day:
            eligible.append((expiry, row))
    if not eligible:
        return {"status": "incomplete", "date": trade_date, "reason": "no_unexpired_contract"}
    expiry, front = min(eligible, key=lambda item: item[0])
    oi = int(front["open_interest"])
    oi_change = int(front["change_in_oi"])
    previous_oi = oi - oi_change
    oi_change_pct = (oi_change / previous_oi * 100.0) if previous_oi > 0 else None
    spot_research_only = bool(spot_record.get("research_only")) or spot_record.get("score_eligible") is False
    futures_research_only = bool(future_record.get("research_only")) or future_record.get("score_eligible") is False
    research_only = spot_research_only or futures_research_only
    if spot_research_only and futures_research_only:
        status = "research_only_spot_and_futures"
    elif spot_research_only:
        status = "research_only_spot"
    elif futures_research_only:
        status = "research_only_futures"
    else:
        status = "raw_ready"
    return {
        "status": status,
        "date": trade_date,
        "spot_research_only": spot_research_only,
        "futures_research_only": futures_research_only,
        "spot_close": spot,
        "previous_spot_close": previous_spot,
        "spot_change_pct": round(spot_change_pct, 4),
        "spot_source": spot_record.get("source"),
        "futures_source": future_record.get("source"),
        "front_expiry": expiry.isoformat(),
        "futures_close": finite(front.get("close")),
        "open_interest": oi,
        "change_in_oi": oi_change,
        "change_in_oi_pct": round(oi_change_pct, 4) if oi_change_pct is not None else None,
        "oi_scope": "front_month_only",
    }


def build_sensex_component(close_data, futures_data, target_date=None):
    close_rows = close_data.get("records") or []
    futures_rows = futures_data.get("records") or []
    close_by_date = {str(row.get("date")): row for row in close_rows if isinstance(row, dict) and row.get("date")}
    futures_by_date = {str(row.get("date")): row for row in futures_rows if isinstance(row, dict) and row.get("date")}
    common = sorted(set(close_by_date) & set(futures_by_date))
    selected_date = target_date if target_date in common else (common[-1] if common else None)
    close_record = close_by_date.get(selected_date) if selected_date else latest_by_date(close_rows)
    futures_record = futures_by_date.get(selected_date) if selected_date else latest_by_date(futures_rows)
    if not close_record or not futures_record:
        return {
            "status": "missing_futures_oi" if close_record else "missing",
            "date": close_record.get("date") if close_record else None,
            "spot_close": finite(close_record.get("close")) if close_record else None,
            "spot_source": close_record.get("source") if close_record else None,
            "spot_research_only": bool(close_record.get("research_only")) if close_record else None,
        }
    contracts = [
        row for row in (futures_record.get("contracts") or [])
        if isinstance(row, dict) and row.get("symbol") == "SENSEX"
        and finite(row.get("open_interest")) is not None
        and finite(row.get("change_in_oi")) is not None
    ]
    if not selected_date or str(close_record.get("date")) != str(futures_record.get("date")):
        return {"status": "date_mismatch", "date": futures_record.get("date"),
                "spot_date": close_record.get("date"), "futures_date": futures_record.get("date")}
    if not contracts:
        return {"status": "missing_futures_oi", "date": futures_record.get("date"),
                "spot_close": finite(close_record.get("close"))}
    trade_date = str(futures_record["date"])
    previous_records = [row for row in (close_data.get("records") or [])
                        if str(row.get("date", "")) < trade_date]
    previous_record = latest_by_date(previous_records)
    previous_close = finite(previous_record.get("close")) if previous_record else None
    current_close = finite(close_record.get("close"))
    if previous_close is None or current_close is None:
        return {"status": "incomplete", "date": trade_date, "reason": "previous_spot_close_missing"}
    spot_change_pct = (current_close - previous_close) / previous_close * 100.0
    session_day = dt.date.fromisoformat(trade_date)
    eligible = []
    for row in contracts:
        try:
            expiry = dt.date.fromisoformat(str(row.get("expiry")))
        except ValueError:
            continue
        if expiry >= session_day:
            eligible.append((expiry, row))
    if not eligible:
        return {"status": "incomplete", "date": futures_record.get("date")}
    expiry, front = min(eligible, key=lambda item: item[0])
    oi, change = int(front["open_interest"]), int(front["change_in_oi"])
    previous_oi = oi - change
    pct = change / previous_oi * 100.0 if previous_oi > 0 else None
    spot_is_research_only = bool(close_record.get("research_only")) or close_record.get("score_eligible") is False
    futures_research_only = bool(futures_record.get("research_only")) or futures_record.get("score_eligible") is False
    research_only = spot_is_research_only or futures_research_only
    return {
        "status": "research_only" if research_only else "raw_ready",
        "date": str(futures_record["date"]),
        "spot_research_only": spot_is_research_only,
        "futures_research_only": futures_research_only,
        "spot_close": current_close,
        "previous_spot_close": previous_close,
        "spot_change_pct": round(spot_change_pct, 4),
        "spot_source": close_record.get("source"),
        "futures_source": futures_record.get("source"),
        "front_expiry": expiry.isoformat(), "futures_close": finite(front.get("close")),
        "open_interest": oi, "change_in_oi": change,
        "change_in_oi_pct": round(pct, 4) if pct is not None else None,
        "oi_scope": "front_month_only",
    }



def classify_price_oi_quadrant(item):
    """Return the standard price/OI quadrant without changing the score polarity."""
    price = finite(item.get("spot_change_pct"))
    oi = finite(item.get("change_in_oi_pct"))
    if price is None or oi is None or price == 0 or oi == 0:
        return None
    if price > 0 and oi > 0:
        return {"quadrant": "long_build_up", "label": "Long Build-up", "direction": 1.0}
    if price < 0 and oi > 0:
        return {"quadrant": "short_build_up", "label": "Short Build-up", "direction": -1.0}
    if price > 0 and oi < 0:
        return {"quadrant": "short_covering", "label": "Short Covering", "direction": 1.0}
    return {"quadrant": "long_unwinding", "label": "Long Unwinding", "direction": -1.0}


def attach_price_oi_quadrant(item):
    classification = classify_price_oi_quadrant(item)
    item["oi_quadrant"] = classification["quadrant"] if classification else None
    item["oi_quadrant_label"] = classification["label"] if classification else None
    return item


def _index_direction(item):
    classification = classify_price_oi_quadrant(item)
    return classification["direction"] if classification else None

def _participant_signals(values):
    scale = sorted(abs(value) for value in values)[len(values) // 2]
    if scale == 0: scale = max((abs(value) for value in values), default=0) or 1
    return [math.tanh(value / scale) for value in values]

def calculate_historical_score(sessions):
    if len(sessions) != 22:
        return None, {"status": "insufficient_common_sessions", "required": 22, "available": len(sessions)}
    nets = [finite(x["participant_futures"].get("combined_net")) for x in sessions]
    if any(x is None for x in nets): return None, {"status": "incomplete_participant_history"}
    signals = {"participant_futures": sum(_participant_signals(nets)) / 22}
    observation_counts = {}
    quadrant_counts = {}
    for key in ("nifty_price_oi", "banknifty_price_oi", "sensex_price_oi"):
        vals = [_index_direction(x[key]) for x in sessions]
        quadrant_counts[key] = {}
        for session in sessions:
            classification = classify_price_oi_quadrant(session[key])
            if classification:
                quadrant = classification["quadrant"]
                quadrant_counts[key][quadrant] = quadrant_counts[key].get(quadrant, 0) + 1
        valid = [x for x in vals if x is not None]
        if len(valid) < 22:
            return None, {"status": "incomplete_index_history", "component": key,
                          "available": len(valid), "required": 22}
        observation_counts[key] = len(valid)
        signals[key] = sum(valid) / len(valid)
    weights = {"participant_futures": .30, "nifty_price_oi": .30, "banknifty_price_oi": .25, "sensex_price_oi": .15}
    score = round(max(0, min(100, 50 + 50 * sum(signals[k] * weights[k] for k in weights))), 1)
    return score, {"status": "research_calculated", "baseline_sessions": 22,
        "start_date": sessions[0]["date"], "end_date": sessions[-1]["date"],
        "weights": {"participant_futures": 30, "nifty_price_oi": 30, "banknifty_price_oi": 25, "sensex_price_oi": 15},
        "component_directional_means": {k: round(v, 6) for k, v in signals.items()},
        "component_observation_counts": observation_counts,
        "price_oi_quadrant_counts": quadrant_counts,
        "research_only_inputs": True, "score_eligible": False,
        "participant_sha256_verified": sum(1 for x in sessions if x["participant_futures"].get("provenance_status") == "sha256_verified"),
        "participant_legacy_unverified": sum(1 for x in sessions if x["participant_futures"].get("provenance_status") != "sha256_verified"),
        "index_archives_research_only": True}

def build_snapshot(base_dir="."):
    root = Path(base_dir)
    participant_data = load_json(root / PARTICIPANT_PATH)
    nse_futures = load_json(root / NSE_FUTURES_PATH)
    nse_close = load_json(root / NSE_CLOSE_PATH)
    bse_close = load_json(root / BSE_CLOSE_PATH)
    bse_futures = load_json(root / BSE_FUTURES_PATH)
    participant_rows = participant_data.get("records") or []
    nse_future_rows = nse_futures.get("records") or []
    nse_close_rows = nse_close.get("records") or []
    bse_close_rows = bse_close.get("records") or []
    participant_dates = {str(row.get("date")) for row in participant_rows if row.get("date")}
    nse_future_dates = {str(row.get("date")) for row in nse_future_rows if row.get("date")}
    nse_close_dates = {str(row.get("date")) for row in nse_close_rows if row.get("date")}
    bse_close_dates = {str(row.get("date")) for row in bse_close_rows if row.get("date")}
    common_dates = participant_dates & nse_future_dates & nse_close_dates & bse_close_dates
    bse_future_rows = bse_futures.get("records") or []
    if bse_future_rows:
        bse_future_dates = {str(row.get("date")) for row in bse_future_rows if row.get("date")}
        common_dates &= bse_future_dates
    selected_dates = sorted(common_dates)[-22:]
    selected_date = selected_dates[-1] if selected_dates else None
    sessions = []
    for session_date in selected_dates:
        p = build_participant_component(participant_data, session_date)
        source_row = next((r for r in participant_rows if str(r.get("date")) == session_date), {})
        p["provenance_status"] = source_row.get("provenance_status", "legacy_unverified")
        p["source_sha256"] = source_row.get("source_sha256")
        index_components = {
            "nifty_price_oi": build_index_component("NIFTY", nse_close_rows, nse_future_rows, ("Nifty 50",), session_date),
            "banknifty_price_oi": build_index_component("BANKNIFTY", nse_close_rows, nse_future_rows, ("Nifty Bank", "Nifty Bank Index"), session_date),
            "sensex_price_oi": build_sensex_component(bse_close, bse_futures, session_date),
        }
        for index_item in index_components.values():
            attach_price_oi_quadrant(index_item)
        sessions.append({"date": session_date, "participant_futures": p, **index_components})
    score, calculation = calculate_historical_score(sessions)
    participant = build_participant_component(participant_data, selected_date)
    components = {
        "participant_futures": participant,
        "nifty_price_oi": build_index_component(
            "NIFTY", nse_close_rows, nse_future_rows, ("Nifty 50",), selected_date),
        "banknifty_price_oi": build_index_component(
            "BANKNIFTY", nse_close_rows, nse_future_rows, ("Nifty Bank", "Nifty Bank Index"), selected_date),
        "sensex_price_oi": build_sensex_component(bse_close, bse_futures, selected_date),
    }
    for key in ("nifty_price_oi", "banknifty_price_oi", "sensex_price_oi"):
        attach_price_oi_quadrant(components[key])
    accepted_statuses = {"raw_ready", "research_only", "research_only_spot",
                         "research_only_futures", "research_only_spot_and_futures"}
    dates = [item.get("date") for item in components.values()
             if item.get("status") in accepted_statuses and item.get("date")]
    aligned = (len(dates) == 4 and len(set(dates)) == 1 and
               all(item.get("status") in accepted_statuses for item in components.values()))
    return {
        "schema_version": 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "source_policy": "official exchange sources only; no News Sentiment or Google Trends",
        "status": "research_score_available" if score is not None else ("raw_inputs_ready" if aligned else "incomplete"),
        "aligned_session": dates[0] if aligned else None,
        "score": score,
        "score_status": calculation.get("status"),
        "calculation": calculation,
        "history": sessions,
        "components": components,
        "rules": {
            "participant_inputs": ["FII", "DII", "PRO"],
            "client_counted_separately": False,
            "index_futures_oi": "front month only; expiry must not be before trade date",
            "same_session_required": True,
            "historical_baseline_sessions": 22,
            "weights_percent": {"participant_futures": 30, "nifty_price_oi": 30, "banknifty_price_oi": 25, "sensex_price_oi": 15},
            "research_only_inputs_remain_score_ineligible": True,
            "news_sentiment_included": False,
            "google_trends_included": False,
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-dir", default=".")
    parser.add_argument("--output", default=str(OUTPUT_PATH))
    args = parser.parse_args()
    snapshot = build_snapshot(args.base_dir)
    Path(args.output).write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n",
                                 encoding="utf-8")
    print(json.dumps({"status": snapshot["status"], "aligned_session": snapshot["aligned_session"],
                      "score_status": snapshot["score_status"],
                      "component_status": {k: v["status"] for k, v in snapshot["components"].items()}},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
