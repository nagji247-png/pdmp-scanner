#!/usr/bin/env python3
"""Chronological holdout audit for ATM +/-5/+/-10 option OI windows.

Consumes the existing research-only ATM report. It does not change source
archives, production score, or eligibility. The option archive is shared with
the EOD option OI component, so results are not independent evidence.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def wilson(successes: int, total: int):
    if total <= 0:
        return None
    z = 1.959963984540054
    p = successes / total
    den = 1 + z * z / total
    center = (p + z * z / (2 * total)) / den
    margin = z * math.sqrt((p * (1 - p) + z * z / (4 * total)) / total) / den
    return [round(100 * (center - margin), 2), round(100 * (center + margin), 2)]


def _metrics(rows, window):
    valid = [
        row for row in rows
        if row.get("actual_direction") in ("UP", "DOWN")
        and isinstance(row.get("windows"), dict)
        and isinstance(row["windows"].get(window), dict)
        and row["windows"][window].get("available") is True
        and row["windows"][window].get("signal") in ("BULLISH", "BEARISH")
    ]
    n = len(valid)
    hits = sum(
        (row["windows"][window]["signal"] == "BULLISH" and row["actual_direction"] == "UP")
        or (row["windows"][window]["signal"] == "BEARISH" and row["actual_direction"] == "DOWN")
        for row in valid
    )
    up_n = sum(row["actual_direction"] == "UP" for row in valid)
    down_n = n - up_n
    up_hits = sum(
        row["windows"][window]["signal"] == "BULLISH" and row["actual_direction"] == "UP"
        for row in valid
    )
    down_hits = sum(
        row["windows"][window]["signal"] == "BEARISH" and row["actual_direction"] == "DOWN"
        for row in valid
    )
    majority = max(up_n, down_n)
    return {
        "sample_count": n,
        "correct": hits,
        "accuracy_pct": round(100 * hits / n, 2) if n else None,
        "wilson_95_ci_pct": wilson(hits, n),
        "actual_up_samples": up_n,
        "actual_down_samples": down_n,
        "up_direction_accuracy_pct": round(100 * up_hits / up_n, 2) if up_n else None,
        "down_direction_accuracy_pct": round(100 * down_hits / down_n, 2) if down_n else None,
        "majority_direction_baseline_accuracy_pct": round(100 * majority / n, 2) if n else None,
        "contrarian_accuracy_pct": round(100 * (n - hits) / n, 2) if n else None,
    }


def build_report(source, train_fraction=0.60, min_holdout_samples=30):
    if not 0.5 <= train_fraction < 1:
        raise ValueError("train_fraction must be >= 0.5 and < 1")
    if min_holdout_samples < 1:
        raise ValueError("min_holdout_samples must be positive")
    if not isinstance(source, dict) or not isinstance(source.get("by_asset"), dict):
        raise ValueError("invalid ATM backtest report")
    assets = {}
    for asset in ("NIFTY", "BANKNIFTY"):
        block = source["by_asset"].get(asset)
        if not isinstance(block, dict) or not isinstance(block.get("observations"), list):
            raise ValueError(f"missing ATM observations for {asset}")
        rows = sorted(block["observations"], key=lambda row: str(row.get("signal_date") or ""))
        dates = [str(row.get("signal_date") or "") for row in rows]
        if any(not dates[i] < dates[i + 1] for i in range(len(dates) - 1)):
            raise ValueError(f"duplicate or invalid chronological dates for {asset}")
        split = int(len(rows) * train_fraction)
        train, holdout = rows[:split], rows[split:]
        assets[asset] = {
            "total_observations": len(rows),
            "training_observations": len(train),
            "holdout_observations": len(holdout),
            "training_first_date": train[0]["signal_date"] if train else None,
            "training_last_date": train[-1]["signal_date"] if train else None,
            "holdout_first_date": holdout[0]["signal_date"] if holdout else None,
            "holdout_last_date": holdout[-1]["signal_date"] if holdout else None,
            "windows": {},
        }
        for window in ("atm_plus_minus_5", "atm_plus_minus_10"):
            train_metrics = _metrics(train, window)
            holdout_metrics = _metrics(holdout, window)
            assets[asset]["windows"][window] = {
                "training": train_metrics,
                "holdout": holdout_metrics,
                "minimum_holdout_samples_required": min_holdout_samples,
                "status": "holdout_sample_ready_for_review"
                if holdout_metrics["sample_count"] >= min_holdout_samples
                else "insufficient_holdout_samples",
            }
    return {
        "schema_version": 1,
        "method": "chronological first 60 percent training / final 40 percent holdout of ATM backtest observations",
        "signal": "precomputed same-expiry same-strike CE/PE premium and OI changes, quantity weighted",
        "outcome": "next official NSE session index close direction",
        "minimum_holdout_samples_required": min_holdout_samples,
        "by_asset": assets,
        "source_archive_sessions": source.get("oi_archive_sessions"),
        "source_first_date": source.get("oi_archive_first_date"),
        "source_last_date": source.get("oi_archive_last_date"),
        "production_score_changed": False,
        "score_eligible": False,
        "research_only": True,
        "shared_source_warning": "ATM windows and NSE EOD Option OI use the same underlying NSE option-contract archive; do not count them as independent score components.",
        "limitations": [
            "Close-to-close direction only; not option premium P&L, execution, slippage, or brokerage.",
            "Holdout sample readiness is not evidence of a statistically significant or tradable edge.",
            "No parameter optimization or production promotion is performed.",
        ],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="atm_option_window_backtest_report.json")
    parser.add_argument("--out", default="atm_option_window_holdout_report.json")
    parser.add_argument("--min-holdout-samples", type=int, default=30)
    args = parser.parse_args()
    source = json.loads(Path(args.input).read_text(encoding="utf-8"))
    report = build_report(source, min_holdout_samples=args.min_holdout_samples)
    target = Path(args.out)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\\n", encoding="utf-8")
    temp.replace(target)
    for asset, block in report["by_asset"].items():
        for window, result in block["windows"].items():
            hold = result["holdout"]
            print(f"{asset} {window}: n={hold['sample_count']} accuracy={hold['accuracy_pct']}% "
                  f"CI={hold['wilson_95_ci_pct']} status={result['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
