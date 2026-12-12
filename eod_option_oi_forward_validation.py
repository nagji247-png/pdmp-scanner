#!/usr/bin/env python3
"""Forward holdout test of the production nearest-expiry PE/CE OI balance.

Uses only committed official NSE option-contract and index-close archives.
For each signal date, reproduces the production 5-observation mean of
10*(PE OI-CE OI)/(PE OI+CE OI), selecting the nearest unexpired expiry on
each session. The outcome is the next official index close direction.
Research only: no score eligibility or production mutation.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path


ALIASES = {"NIFTY": {"NIFTY50"}, "BANKNIFTY": {"NIFTYBANK", "BANKNIFTY"}}


def _norm(value):
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def _date(value):
    try:
        return dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _finite(value):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _daily_balance(record, symbol):
    section = (record.get("option_contracts") or {}).get(symbol)
    contracts = section.get("contracts") if isinstance(section, dict) else None
    if not isinstance(contracts, list):
        return None
    by_expiry = {}
    day = _date(record.get("date"))
    if day is None:
        return None
    for contract in contracts:
        if not isinstance(contract, dict):
            continue
        expiry = _date(contract.get("expiry"))
        side = str(contract.get("side") or "").upper()
        oi = _finite(contract.get("open_interest"))
        strike = _finite(contract.get("strike"))
        if expiry is None or expiry < day or side not in ("CE", "PE"):
            continue
        if oi is None or oi < 0 or strike is None or strike <= 0:
            continue
        item = by_expiry.setdefault(expiry.isoformat(), {"CE": 0, "PE": 0, "ce_contracts": 0, "pe_contracts": 0})
        item[side] += int(oi)
        item["ce_contracts" if side == "CE" else "pe_contracts"] += 1
    eligible = [
        expiry for expiry, row in by_expiry.items()
        if row["ce_contracts"] > 0 and row["pe_contracts"] > 0
        and row["CE"] + row["PE"] > 0
    ]
    if not eligible:
        return None
    expiry = min(eligible)
    row = by_expiry[expiry]
    score = 10.0 * (row["PE"] - row["CE"]) / (row["PE"] + row["CE"])
    return {"date": day.isoformat(), "expiry": expiry, "ce_oi": row["CE"], "pe_oi": row["PE"], "score": score}


def _closes(payload, symbol):
    if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
        raise ValueError("invalid NSE index close archive")
    result = {}
    for row in payload["records"]:
        if not isinstance(row, dict):
            continue
        day = _date(row.get("date"))
        indices = row.get("indices")
        if day is None or not isinstance(indices, dict):
            continue
        found = [v for key, v in indices.items() if _norm(key) in ALIASES[symbol]]
        if len(found) > 1:
            raise ValueError(f"ambiguous {symbol} index close on {day}")
        if not found:
            continue
        close = _finite(found[0])
        if close is None or close <= 0:
            continue
        if day.isoformat() in result:
            raise ValueError(f"duplicate {symbol} close on {day}")
        result[day.isoformat()] = close
    return result


def _wilson(hits, n):
    if n == 0:
        return None
    z = 1.959963984540054
    p = hits / n
    den = 1 + z*z/n
    center = (p + z*z/(2*n)) / den
    margin = z*math.sqrt((p*(1-p) + z*z/(4*n))/n) / den
    return [round(100*(center-margin), 2), round(100*(center+margin), 2)]


def _metrics(rows):
    n = len(rows)
    hits = sum(row["correct"] for row in rows)
    ups = sum(row["actual_direction"] == "UP" for row in rows)
    downs = n - ups
    return {
        "sample_count": n, "correct": hits,
        "accuracy_pct": round(100*hits/n, 2) if n else None,
        "wilson_95_ci_pct": _wilson(hits, n),
        "actual_up_samples": ups, "actual_down_samples": downs,
        "majority_direction_baseline_accuracy_pct": round(100*max(ups, downs)/n, 2) if n else None,
        "contrarian_accuracy_pct": round(100*(n-hits)/n, 2) if n else None,
    }


def _samples(option_archive, close_archive, symbol, lookback=5):
    closes = _closes(close_archive, symbol)
    close_dates = sorted(closes)
    next_day = {close_dates[i]: close_dates[i+1] for i in range(len(close_dates)-1)}
    records = option_archive.get("records") if isinstance(option_archive, dict) else None
    if not isinstance(records, list):
        raise ValueError("invalid NSE index option OI archive")
    daily = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        day = _date(record.get("date"))
        if day is None:
            continue
        key = day.isoformat()
        if key in daily:
            raise ValueError(f"duplicate option archive date: {key}")
        daily[key] = _daily_balance(record, symbol)
    option_dates = sorted(daily)
    rows = []
    for day_index, day in enumerate(option_dates):
        if day not in next_day:
            continue
        # Match production exactly: inspect the last N archive records first,
        # then average whichever of those records has a valid balance. Do not
        # reach farther back to replace a missing observation.
        window_dates = option_dates[max(0, day_index - lookback + 1):day_index + 1]
        window = [daily[item] for item in window_dates if daily[item] is not None]
        if not window:
            continue
        mean_score = sum(item["score"] for item in window) / len(window)
        if mean_score == 0:
            continue
        next_session = next_day[day]
        change = (closes[next_session] / closes[day] - 1) * 100
        if not math.isfinite(change) or change == 0:
            continue
        predicted = "UP" if mean_score > 0 else "DOWN"
        actual = "UP" if change > 0 else "DOWN"
        rows.append({
            "signal_date": day, "next_session": next_session,
            "lookback_sessions": lookback,
            "valid_observations_in_window": len(window),
            "expiry_dates_in_window": [item["expiry"] for item in window],
            "daily_scores": [round(item["score"], 6) for item in window],
            "mean_score": round(mean_score, 6),
            "predicted_direction": predicted,
            "next_session_return_pct": round(change, 5),
            "actual_direction": actual, "correct": predicted == actual,
        })
    return rows


def validate(option_archive, close_archive, min_holdout_samples=30, lookback=5):
    if min_holdout_samples < 1 or lookback < 1:
        raise ValueError("minimum samples and lookback must be positive")
    assets = {}
    for symbol in ("NIFTY", "BANKNIFTY"):
        rows = _samples(option_archive, close_archive, symbol, lookback)
        split = int(len(rows)*0.60)
        train, holdout = rows[:split], rows[split:]
        assets[symbol] = {
            "total_samples": len(rows), "training": _metrics(train),
            "holdout": _metrics(holdout),
            "training_first_date": train[0]["signal_date"] if train else None,
            "training_last_date": train[-1]["signal_date"] if train else None,
            "holdout_first_date": holdout[0]["signal_date"] if holdout else None,
            "holdout_last_date": holdout[-1]["signal_date"] if holdout else None,
            "minimum_holdout_samples_required": min_holdout_samples,
            "status": "holdout_sample_ready_for_review" if len(holdout) >= min_holdout_samples else "insufficient_holdout_samples",
            "observations": rows,
            "score_eligible": False,
        }
    return {
        "schema_version": 1,
        "method": "production_nearest_unexpired_expiry_PE_CE_OI_balance_5_session_mean_vs_next_official_NSE_close",
        "formula": "mean of 5 daily values: 10*(nearest-expiry PE OI - CE OI)/(PE OI + CE OI)",
        "chronological_split": "first 60% train / final 40% holdout",
        "lookback_sessions": lookback, "minimum_holdout_samples_required": min_holdout_samples,
        "indices": assets, "research_only": True, "score_eligible": False,
        "production_data_modified": False, "production_score_modified": False,
        "limitations": [
            "Tests next-session index close direction, not option-premium P&L or executable returns.",
            "ATM window research uses the same NSE option-contract archive; it is not independent evidence.",
            "Expiry is selected per session exactly as the production component does; the rolling 5-session window can cross expiry rolls.",
            "No parameter optimization or production promotion is performed.",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oi", default="nse_index_option_oi.json")
    parser.add_argument("--closes", default="nse_index_close_archive.json")
    parser.add_argument("--min-holdout-samples", type=int, default=30)
    parser.add_argument("--lookback", type=int, default=5)
    parser.add_argument("--out", default="eod-option-oi-forward-validation-report.json")
    args = parser.parse_args()
    oi = json.loads(Path(args.oi).read_text(encoding="utf-8"))
    closes = json.loads(Path(args.closes).read_text(encoding="utf-8"))
    report = validate(oi, closes, args.min_holdout_samples, args.lookback)
    target = Path(args.out)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(target)
    for symbol, item in report["indices"].items():
        hold = item["holdout"]
        print(f"{symbol}: total={item['total_samples']} holdout={hold['sample_count']} "
              f"accuracy={hold['accuracy_pct']}% baseline={hold['majority_direction_baseline_accuracy_pct']}% "
              f"status={item['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
