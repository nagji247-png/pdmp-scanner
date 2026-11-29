#!/usr/bin/env python3
"""Leakage-safe next-session holdout validation for NSE index FUTIDX OI.

Reads committed NSE archives only. Research output is descriptive and never
eligible for production scoring. One observation per index/session is retained
(the nearest unexpired exact contract) to avoid expiry-level pseudo-replication.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path

from index_oi_expiry_research import summarize_index_futures_same_expiry

ALIASES = {
    "NIFTY": {"NIFTY50"},
    "BANKNIFTY": {"NIFTYBANK", "BANKNIFTY"},
}


def _norm(value):
    return "".join(ch for ch in str(value or "").upper() if ch.isalnum())


def _close_series(payload, symbol):
    if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
        raise ValueError("invalid NSE index close archive")
    aliases = ALIASES[symbol]
    result = {}
    for row in payload["records"]:
        if not isinstance(row, dict):
            continue
        day = str(row.get("date") or "")
        try:
            dt.date.fromisoformat(day)
        except ValueError:
            continue
        indices = row.get("indices")
        if not isinstance(indices, dict):
            continue
        matches = [v for k, v in indices.items() if _norm(k) in aliases]
        if len(matches) > 1:
            raise ValueError(f"ambiguous {symbol} close on {day}")
        if not matches:
            continue
        try:
            close = float(matches[0])
        except (TypeError, ValueError, OverflowError):
            continue
        if math.isfinite(close) and close > 0:
            if day in result:
                raise ValueError(f"duplicate {symbol} close on {day}")
            result[day] = close
    return result


def _wilson(successes, total):
    if total <= 0:
        return None
    z = 1.959963984540054
    p = successes / total
    den = 1 + z * z / total
    center = (p + z * z / (2 * total)) / den
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total) / den
    return [round(100 * (center - margin), 2), round(100 * (center + margin), 2)]


def _next_session_samples(oi_payload, close_payload, symbol):
    closes = _close_series(close_payload, symbol)
    dates = sorted(closes)
    next_day = {dates[i]: dates[i + 1] for i in range(len(dates) - 1)}
    summary = summarize_index_futures_same_expiry(oi_payload, symbols=(symbol,))[symbol]
    grouped = {}
    for row in summary["observations"]:
        day = row["to_date"]
        expiry = row["expiry"]
        # Keep only the nearest expiry on each signal date. Other expiry rows
        # are correlated contracts, not independent daily observations.
        if day not in closes or day not in next_day or expiry < day:
            continue
        current = grouped.get(day)
        if current is None or expiry < current["expiry"]:
            grouped[day] = {"expiry": expiry, "regime": row["regime"]}
    samples = []
    for day in sorted(grouped):
        following = next_day[day]
        signal = grouped[day]["regime"]
        if signal in ("long_buildup", "short_covering"):
            predicted = 1
        elif signal in ("short_buildup", "long_unwinding"):
            predicted = -1
        else:
            continue
        change = (closes[following] / closes[day] - 1) * 100
        if not math.isfinite(change) or change == 0:
            continue
        actual = 1 if change > 0 else -1
        samples.append({
            "signal_date": day,
            "next_session": following,
            "expiry": grouped[day]["expiry"],
            "regime": signal,
            "predicted_direction": "UP" if predicted > 0 else "DOWN",
            "next_session_return_pct": round(change, 5),
            "actual_direction": "UP" if actual > 0 else "DOWN",
            "correct": predicted == actual,
        })
    return samples


def _metrics(rows):
    n = len(rows)
    hits = sum(bool(row["correct"]) for row in rows)
    ups = sum(row["actual_direction"] == "UP" for row in rows)
    downs = n - ups
    return {
        "sample_count": n,
        "correct": hits,
        "accuracy_pct": round(100 * hits / n, 2) if n else None,
        "wilson_95_ci_pct": _wilson(hits, n),
        "actual_up_samples": ups,
        "actual_down_samples": downs,
    }


def validate(oi_payload, close_payload, min_holdout_samples=60):
    if min_holdout_samples < 1:
        raise ValueError("min_holdout_samples must be positive")
    output = {}
    for symbol in ("NIFTY", "BANKNIFTY"):
        samples = _next_session_samples(oi_payload, close_payload, symbol)
        # Chronological 60/40 split. The final 40% is never used to define
        # the signal or tune thresholds; it is the untouched holdout segment.
        split = int(len(samples) * 0.60)
        train, holdout = samples[:split], samples[split:]
        output[symbol] = {
            "total_samples": len(samples),
            "training": _metrics(train),
            "holdout": _metrics(holdout),
            "minimum_holdout_samples_required": min_holdout_samples,
            "status": "holdout_sample_ready_for_review" if len(holdout) >= min_holdout_samples else "insufficient_holdout_samples",
            "observations": samples,
            "score_eligible": False,
        }
    return {
        "schema_version": 1,
        "method": "nearest_unexpired_exact_expiry_FUTIDX_regime_vs_next_available_official_NSE_index_close",
        "chronological_split": "first 60% train / final 40% holdout",
        "one_observation_per_index_session": True,
        "minimum_holdout_samples_required": min_holdout_samples,
        "indices": output,
        "research_only": True,
        "score_eligible": False,
        "production_data_modified": False,
        "production_score_modified": False,
        "limitations": [
            "The holdout tests next captured NSE close direction, not option-premium profitability.",
            "FUTIDX regime uses same-session price and OI changes; the outcome is strictly the next available close.",
            "No score or eligibility promotion is performed by this report.",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oi", default="nse_index_option_oi.json")
    parser.add_argument("--closes", default="nse_index_close_archive.json")
    parser.add_argument("--min-holdout-samples", type=int, default=60)
    parser.add_argument("--out", default="index_oi_forward_validation_report.json")
    args = parser.parse_args()
    oi = json.loads(Path(args.oi).read_text(encoding="utf-8"))
    closes = json.loads(Path(args.closes).read_text(encoding="utf-8"))
    report = validate(oi, closes, args.min_holdout_samples)
    target = Path(args.out)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temp.replace(target)
    for symbol, item in report["indices"].items():
        print(f"{symbol}: total={item['total_samples']} holdout={item['holdout']['sample_count']} "
              f"accuracy={item['holdout']['accuracy_pct']}% status={item['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
