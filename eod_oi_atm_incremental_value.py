#!/usr/bin/env python3
"""Research-only incremental-value test: EOD index OI versus ATM option feature.

Uses only information available on each signal date and next NSE session close.
Chronological split; no score or production/dashboard writes.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from atm_option_window_backtest import build_report as build_atm_report
from provisional_component_scoring import index_oi_balance_component


def _direction(value):
    return "UP" if value > 0 else "DOWN" if value < 0 else "FLAT"


def _normalize_atm_signal(value):
    """Map the ATM backtest vocabulary onto the common UP/DOWN metric scale."""
    normalized = str(value or "").strip().upper()
    return {"BULLISH": "UP", "BEARISH": "DOWN"}.get(normalized)


def _metrics(rows, signal_key):
    valid = [r for r in rows if r.get("actual") in ("UP", "DOWN")
             and r.get(signal_key) in ("UP", "DOWN")]
    n = len(valid)
    hits = sum(r["actual"] == r[signal_key] for r in valid)
    up = [r for r in valid if r["actual"] == "UP"]
    down = [r for r in valid if r["actual"] == "DOWN"]
    up_recall = (sum(r["actual"] == r[signal_key] for r in up) / len(up)) if up else None
    down_recall = (sum(r["actual"] == r[signal_key] for r in down) / len(down)) if down else None
    balanced = ((up_recall + down_recall) / 2 * 100
                if up_recall is not None and down_recall is not None else None)
    return {"samples": n, "correct": hits,
            "accuracy_pct": round(100 * hits / n, 2) if n else None,
            "up_samples": len(up), "down_samples": len(down),
            "balanced_accuracy_pct": round(balanced, 2) if balanced is not None else None}


def evaluate(oi_archive, close_archive, min_holdout=30):
    atm = build_atm_report(oi_archive, close_archive)
    oi_dates = sorted({r.get("date") for r in oi_archive.get("records", [])
                       if isinstance(r, dict) and isinstance(r.get("date"), str)})
    by_asset = {}
    for symbol in ("NIFTY", "BANKNIFTY"):
        atm_rows = atm["by_asset"][symbol]["observations"]
        candidates = []
        for row in atm_rows:
            signal_date = row["signal_date"]
            spot_change = row["next_session_change"]
            eod = index_oi_balance_component(
                oi_archive, symbol, signal_date, weight=100.0, sessions=5,
                max_age_days=3650,
            )
            eod_score = eod.get("score") if isinstance(eod, dict) else None
            window = row["windows"].get("atm_plus_minus_5", {})
            atm_signal = window.get("signal") if window.get("available") else None
            eod_signal = "UP" if isinstance(eod_score, (int, float)) and eod_score > 0 else (
                "DOWN" if isinstance(eod_score, (int, float)) and eod_score < 0 else None)
            actual = _direction(spot_change)
            if actual not in ("UP", "DOWN"):
                continue
            candidates.append({
                "signal_date": signal_date, "next_session_date": row["next_session_date"],
                "actual": actual, "eod_oi_score": eod_score,
                "eod_oi_signal": eod_signal,
                "atm_5_signal": _normalize_atm_signal(atm_signal),
            })
        split = max(1, int(len(candidates) * 0.60))
        train, holdout = candidates[:split], candidates[split:]
        paired = [r for r in holdout if r["eod_oi_signal"] and r["atm_5_signal"]]
        for r in paired:
            r["combined_agreement_signal"] = (
                r["eod_oi_signal"] if r["eod_oi_signal"] == r["atm_5_signal"] else None
            )
        by_asset[symbol] = {
            "candidate_sessions": len(candidates), "training_samples": len(train),
            "holdout_samples": len(holdout), "minimum_holdout_samples": min_holdout,
            "eod_oi_only": _metrics(holdout, "eod_oi_signal"),
            "atm_plus_minus_5_only": _metrics(holdout, "atm_5_signal"),
            "both_available_common_subset": {
                "samples": len(paired),
                "eod_oi_only": _metrics(paired, "eod_oi_signal"),
                "atm_plus_minus_5_only": _metrics(paired, "atm_5_signal"),
                "combined_only_when_agree": _metrics(paired, "combined_agreement_signal"),
                "agreement_rate_pct": round(100 * sum(
                    r["eod_oi_signal"] == r["atm_5_signal"] for r in paired
                ) / len(paired), 2) if paired else None,
            },
            "holdout_dates": [r["signal_date"] for r in holdout],
            "holdout_observations": holdout,
            "validation_status": "DESCRIPTIVE_ONLY_INSUFFICIENT_HOLDOUT"
                if len(holdout) < min_holdout else "REQUIRES_PRE_REGISTERED_SIGNIFICANCE_AND_REPLICATION",
        }
    return {
        "mode": "eod_oi_vs_atm_incremental_value_holdout",
        "production_score_changed": False, "dashboard_changed": False,
        "chronological_split": "first 60% training / final 40% holdout; date ordered",
        "eod_oi_definition": "existing production-provisional nearest-unexpired-expiry PE/CE OI balance, mean of up to five signal-date-or-earlier sessions",
        "atm_definition": "existing exact-expiry ATM +/-5 option feature from prior-close to signal-day premium/OI changes",
        "outcome": "next official NSE session index close direction",
        "limitations": [
            "same underlying option-chain archive; features are not independent sources",
            "accuracy is descriptive; no causal or statistical-significance claim",
            "agreement-only combined signal abstains on disagreements; compare on common subset",
            "no threshold tuning or live-score eligibility decision is performed",
        ],
        "oi_archive_sessions": len(oi_dates),
        "assets": by_asset,
    }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--oi-archive", default="nse_index_option_oi.json")
    p.add_argument("--close-archive", default="nse_index_close_archive.json")
    p.add_argument("--out", default="eod_oi_atm_incremental_value_report.json")
    p.add_argument("--min-holdout", type=int, default=30)
    a = p.parse_args()
    oi = json.loads(Path(a.oi_archive).read_text(encoding="utf-8"))
    close = json.loads(Path(a.close_archive).read_text(encoding="utf-8"))
    report = evaluate(oi, close, a.min_holdout)
    Path(a.out).write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps({"mode": report["mode"], "assets": {
        k: {x: v[x] for x in ("training_samples", "holdout_samples", "eod_oi_only",
                               "atm_plus_minus_5_only", "both_available_common_subset",
                               "validation_status")}
        for k, v in report["assets"].items()
    }, "report": a.out}, ensure_ascii=False))


if __name__ == "__main__":
    main()
