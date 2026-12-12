#!/usr/bin/env python3
"""Research-only prospective holdout for NSE index FUTIDX exact contracts.

Signals use same-contract close momentum only when that contract's OI increased.
Outcomes use the immediately following official NSE session's close for the
same symbol and expiry. This report never changes production scores or weights.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from datetime import date, datetime
from pathlib import Path

ARCHIVE_PATH = Path("nse_index_futures_archive.json")
CALENDAR_PATH = Path("exchange_calendar.json")
ASSETS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50")
MIN_SESSIONS = 60
MIN_PER_SIDE = 15
MIN_HIT_RATE_PCT = 55.0
MIN_WILSON_LOWER_PCT = 50.0


def _day(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def is_exchange_session(day, calendar):
    if not isinstance(calendar, dict) or calendar.get("calendar_year") != day.year:
        return False
    special = calendar.get("special_sessions") or {}
    if day.isoformat() in special:
        return True
    holidays = {
        str(row.get("date")) for row in calendar.get("holidays", [])
        if isinstance(row, dict)
    }
    return day.weekday() < 5 and day.isoformat() not in holidays


def next_exchange_session(day, calendar):
    for offset in range(1, 11):
        candidate = date.fromordinal(day.toordinal() + offset)
        if is_exchange_session(candidate, calendar):
            return candidate
    return None


def wilson_lower_bound(successes, trials):
    if trials <= 0 or successes < 0 or successes > trials:
        return None
    z = 1.959963984540054
    p = successes / trials
    z2 = z * z
    denominator = 1.0 + z2 / trials
    center = p + z2 / (2.0 * trials)
    margin = z * math.sqrt(p * (1.0 - p) / trials + z2 / (4.0 * trials * trials))
    return max(0.0, (center - margin) / denominator * 100.0)


def _contracts_by_day(records, calendar):
    by_day = {}
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("archive session record must be an object")
        day = _day(record.get("date"))
        if day is None:
            raise ValueError("archive session has an invalid date")
        if not is_exchange_session(day, calendar):
            raise ValueError(f"archive contains a date not listed as an NSE session: {day}")
        if day in by_day:
            raise ValueError(f"duplicate NSE archive session date: {day}")
        contracts = {}
        for row in record.get("contracts") or []:
            if not isinstance(row, dict) or row.get("instrument_type") != "FUTIDX":
                continue
            symbol = str(row.get("symbol") or "").strip().upper()
            expiry = _day(row.get("expiry"))
            oi_change = _number(row.get("change_in_oi"))
            close = _number(row.get("close"))
            oi = _number(row.get("open_interest"))
            if (symbol not in ASSETS or expiry is None or oi_change is None
                    or close is None or close <= 0 or oi is None or oi < 0):
                continue
            key = (symbol, expiry.isoformat())
            if key in contracts:
                raise ValueError(f"duplicate exact FUTIDX contract on {day}: {key}")
            contracts[key] = {
                "symbol": symbol, "expiry": expiry,
                "change_in_oi": oi_change, "open_interest": oi, "close": close,
            }
        by_day[day] = contracts
    return by_day


def build_report(archive, calendar):
    records = archive.get("records") if isinstance(archive, dict) else None
    if not isinstance(records, list):
        records = []
    by_day = _contracts_by_day(records, calendar)
    days = sorted(by_day)
    observations = []
    for signal_day in days:
        target_day = next_exchange_session(signal_day, calendar)
        if target_day is None or target_day not in by_day:
            continue
        previous_day = None
        for candidate in reversed(days):
            if candidate < signal_day and next_exchange_session(candidate, calendar) == signal_day:
                previous_day = candidate
                break
        if previous_day is None or previous_day not in by_day:
            continue

        signal_by_symbol = defaultdict(list)
        actual_by_symbol = defaultdict(list)
        previous_contracts = by_day[previous_day]
        signal_contracts = by_day[signal_day]
        target_contracts = by_day[target_day]
        for key, signal in signal_contracts.items():
            if signal["change_in_oi"] <= 0:
                continue
            previous = previous_contracts.get(key)
            target = target_contracts.get(key)
            if previous is None or target is None:
                continue
            signal_return = (signal["close"] / previous["close"] - 1.0) * 100.0
            actual_return = (target["close"] / signal["close"] - 1.0) * 100.0
            if not math.isfinite(signal_return) or not math.isfinite(actual_return):
                continue
            weight = signal["change_in_oi"]
            signal_by_symbol[signal["symbol"]].append((signal_return, weight))
            actual_by_symbol[signal["symbol"]].append((actual_return, weight))

        symbol_signals = {}
        symbol_actuals = {}
        for symbol, rows in signal_by_symbol.items():
            total_weight = sum(weight for _, weight in rows)
            if total_weight <= 0 or symbol not in actual_by_symbol:
                continue
            symbol_signals[symbol] = sum(value * weight for value, weight in rows) / total_weight
            actual_rows = actual_by_symbol[symbol]
            actual_weight = sum(weight for _, weight in actual_rows)
            if actual_weight <= 0:
                continue
            symbol_actuals[symbol] = sum(value * weight for value, weight in actual_rows) / actual_weight

        common = sorted(set(symbol_signals) & set(symbol_actuals))
        if len(common) < 2:
            continue
        forecast_return = sum(symbol_signals[symbol] for symbol in common) / len(common)
        actual_return = sum(symbol_actuals[symbol] for symbol in common) / len(common)
        if abs(forecast_return) < 1e-12 or abs(actual_return) < 1e-12:
            continue
        observations.append({
            "signal_date": signal_day.isoformat(),
            "next_session": target_day.isoformat(),
            "symbols": common,
            "matched_symbols": len(common),
            "forecast_direction": "BULLISH" if forecast_return > 0 else "BEARISH",
            "actual_direction": "BULLISH" if actual_return > 0 else "BEARISH",
            "forecast_weighted_return_pct": round(forecast_return, 6),
            "next_session_weighted_return_pct": round(actual_return, 6),
            "correct": (forecast_return > 0) == (actual_return > 0),
        })

    count = len(observations)
    bullish = sum(row["forecast_direction"] == "BULLISH" for row in observations)
    bearish = sum(row["forecast_direction"] == "BEARISH" for row in observations)
    hits = sum(row["correct"] for row in observations)
    hit_rate = hits / count * 100.0 if count else None
    wilson = wilson_lower_bound(hits, count)
    validated = (
        count >= MIN_SESSIONS and bullish >= MIN_PER_SIDE and bearish >= MIN_PER_SIDE
        and hit_rate is not None and hit_rate >= MIN_HIT_RATE_PCT
        and wilson is not None and wilson > MIN_WILSON_LOWER_PCT
    )
    return {
        "version": 1,
        "component": "index_futures",
        "status": "VALIDATED" if validated else "VALIDATION_PENDING",
        "research_only": True,
        "production_score_changed": False,
        "score_eligible": False,
        "method": "same NSE FUTIDX symbol+expiry; positive OI change; signal close momentum; next official session exact-contract close return; minimum two index symbols per observation",
        "archive_sessions": len(days),
        "first_archive_date": days[0].isoformat() if days else None,
        "last_archive_date": days[-1].isoformat() if days else None,
        "sample_sessions": count,
        "bullish_samples": bullish,
        "bearish_samples": bearish,
        "hits": hits,
        "hit_rate_pct": round(hit_rate, 2) if hit_rate is not None else None,
        "wilson_95_lower_pct": round(wilson, 2) if wilson is not None else None,
        "requirements": {
            "minimum_sessions": MIN_SESSIONS,
            "minimum_per_direction": MIN_PER_SIDE,
            "minimum_hit_rate_pct": MIN_HIT_RATE_PCT,
            "minimum_wilson_95_lower_pct_exclusive": MIN_WILSON_LOWER_PCT,
        },
        "observations": observations,
        "withheld_reason": None if validated else "Strict 60-session, both-direction, hit-rate and Wilson confidence gates have not all passed",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", default=str(ARCHIVE_PATH))
    parser.add_argument("--calendar", default=str(CALENDAR_PATH))
    parser.add_argument("--out", default="index_futures_holdout_report.json")
    args = parser.parse_args()
    archive_path = Path(args.archive)
    calendar = json.loads(Path(args.calendar).read_text(encoding="utf-8"))
    if archive_path.is_file():
        archive = json.loads(archive_path.read_text(encoding="utf-8"))
        archive_available = True
    else:
        # PR validation must not require the scheduled NSE archive workflow to
        # have already committed its first live snapshot.
        archive = {"records": []}
        archive_available = False
    report = build_report(archive, calendar)
    report["archive_available"] = archive_available
    if not archive_available:
        report["withheld_reason"] = "Official NSE Index Futures archive file is not present in this checkout yet; no samples inferred"
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in (
        "component", "status", "archive_sessions", "sample_sessions",
        "bullish_samples", "bearish_samples", "hit_rate_pct",
        "wilson_95_lower_pct", "production_score_changed", "score_eligible",
    )}, ensure_ascii=False))


if __name__ == "__main__":
    main()
