#!/usr/bin/env python3
"""Prequential, research-only walk-forward evaluator for ATM OI direction."""
from __future__ import annotations
import argparse, csv, json
from pathlib import Path

ASSETS = ("NIFTY", "BANKNIFTY")
WINDOWS = ("atm_plus_minus_5", "atm_plus_minus_10")


def _actual(value):
    value = str(value or "").upper()
    return value if value in ("UP", "DOWN") else None


def _signal(value):
    value = str(value or "").upper()
    return "UP" if value == "BULLISH" else "DOWN" if value == "BEARISH" else None


def evaluate(report, start_after="2026-11-27", lookback=20):
    if not isinstance(lookback, int) or lookback < 1:
        raise ValueError("lookback must be a positive integer")
    results = {"status": "research_only", "start_after": start_after,
               "lookback_matched_sessions": lookback,
               "production_score_changed": False, "eligible_for_live_score": False,
               "by_asset": {}}
    for asset in ASSETS:
        observations = report.get("by_asset", {}).get(asset, {}).get("observations", [])
        asset_result = {}
        for window in WINDOWS:
            history, rows = [], []
            for obs in sorted(observations, key=lambda x: x.get("signal_date", "")):
                signal_date = str(obs.get("signal_date") or "")
                actual = _actual(obs.get("actual_direction"))
                win = (obs.get("windows") or {}).get(window) or {}
                signal = _signal(win.get("signal")) if win.get("available") else None
                if not signal_date or not actual or not signal:
                    continue
                if signal_date <= start_after:
                    history.append({"signal": signal, "actual": actual})
                    continue
                if len(history) < lookback:
                    # Forward observations before the first eligible decision are
                    # warm-up only, but must enter history so the evaluator can
                    # start once it has accumulated the required matched sessions.
                    history.append({"signal": signal, "actual": actual})
                    continue
                prior = history[-lookback:]
                follow_hits = sum(x["signal"] == x["actual"] for x in prior)
                contra_hits = lookback - follow_hits
                if follow_hits > contra_hits:
                    policy, prediction = "CROWD_FOLLOW", signal
                elif contra_hits > follow_hits:
                    policy, prediction = "CONTRARIAN", "DOWN" if signal == "UP" else "UP"
                else:
                    policy, prediction = "ABSTAIN_TIE", None
                majority_up = sum(x["actual"] == "UP" for x in prior)
                majority = "UP" if majority_up > lookback / 2 else "DOWN" if majority_up < lookback / 2 else None
                rows.append({
                    "index": asset, "window": window, "signal_date": signal_date,
                    "next_session_date": obs.get("next_session_date"),
                    "oi_signal": signal, "actual_direction": actual,
                    "policy": policy, "prediction": prediction,
                    "prior20_follow_hits": follow_hits,
                    "prior20_contrarian_hits": contra_hits,
                    "prior20_majority_direction": majority or "TIE",
                    "selected_correct": int(prediction == actual) if prediction else None,
                    "crowd_follow_correct": int(signal == actual),
                    "contrarian_correct": int(("DOWN" if signal == "UP" else "UP") == actual),
                    "majority_correct": int(majority == actual) if majority else None,
                })
                history.append({"signal": signal, "actual": actual})
            acted = [r for r in rows if r["prediction"]]
            def summary(key):
                vals = [r[key] for r in acted if r[key] is not None]
                return {"correct": sum(vals), "evaluated": len(vals),
                        "accuracy_pct": round(100 * sum(vals) / len(vals), 2) if vals else None}
            asset_result[window] = {
                "forward_observations_after_warmup": len(rows),
                "acted_observations": len(acted), "abstentions": len(rows) - len(acted),
                "selected_policy": summary("selected_correct"),
                "fixed_crowd_follow_same_dates": summary("crowd_follow_correct"),
                "fixed_contrarian_same_dates": summary("contrarian_correct"),
                "prior20_majority_same_dates": summary("majority_correct"), "rows": rows,
            }
        results["by_asset"][asset] = asset_result
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default="atm_index_direction_backtest_report.json")
    ap.add_argument("--start-after", default="2026-11-27")
    ap.add_argument("--lookback", type=int, default=20)
    ap.add_argument("--out", default="atm_forward_validation_report.json")
    ap.add_argument("--csv", default="atm_forward_validation_rows.csv")
    args = ap.parse_args()
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    result = evaluate(report, args.start_after, args.lookback)
    Path(args.out).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    rows = [row for asset in ASSETS for window in WINDOWS
            for row in result["by_asset"][asset][window]["rows"]]
    fields = ["index", "window", "signal_date", "next_session_date", "oi_signal",
              "actual_direction", "policy", "prediction", "prior20_follow_hits",
              "prior20_contrarian_hits", "prior20_majority_direction", "selected_correct",
              "crowd_follow_correct", "contrarian_correct", "majority_correct"]
    with Path(args.csv).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"status": result["status"], "start_after": args.start_after,
                      "forward_rows": len(rows), "json": args.out, "csv": args.csv}, indent=2))


if __name__ == "__main__":
    main()
