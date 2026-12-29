#!/usr/bin/env python3
"""Research-only paired test: broad EOD option OI versus ATM premium/OI.

Uses the same official NSE option archive and next official index close for
all methods. EOD OI is nearest unexpired exact expiry PE change minus CE
change. ATM methods reuse the audited same-expiry/same-strike CE+PE window
classifier. No production score or dashboard data is modified.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from atm_option_window_backtest import score_window, _index_close, _direction

SYMBOLS = ("NIFTY", "BANKNIFTY")
WINDOWS = (5, 10)


def _valid_number(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def eod_oi_signal(record, symbol, expiry=None):
    """Use PE-vs-CE OI change on the exact expiry used by the ATM comparison."""
    symbols = record.get("symbols") if isinstance(record, dict) else None
    item = symbols.get(symbol) if isinstance(symbols, dict) else None
    by_expiry = item.get("by_expiry") if isinstance(item, dict) else None
    if not isinstance(by_expiry, dict):
        return {"available": False, "reason": "missing_expiry_oi"}
    signal_date = str(record.get("date") or "")
    candidate_expiries = [expiry] if expiry else sorted(by_expiry)
    for candidate_expiry in candidate_expiries:
        if not candidate_expiry or candidate_expiry <= signal_date:
            continue
        sides = by_expiry.get(candidate_expiry)
        if not isinstance(sides, dict):
            continue
        ce = sides.get("CE") or {}
        pe = sides.get("PE") or {}
        ce_delta = _valid_number(ce.get("change_in_oi"))
        pe_delta = _valid_number(pe.get("change_in_oi"))
        ce_count = _valid_number(ce.get("contracts"))
        pe_count = _valid_number(pe.get("contracts"))
        if None in (ce_delta, pe_delta, ce_count, pe_count) or ce_count <= 0 or pe_count <= 0:
            continue
        net = pe_delta - ce_delta
        return {
            "available": net != 0,
            "reason": None if net != 0 else "equal_ce_pe_oi_change",
            "expiry": candidate_expiry,
            "ce_change_in_oi": int(ce_delta),
            "pe_change_in_oi": int(pe_delta),
            "net_pe_minus_ce_change": int(net),
            "signal": "BULLISH" if net > 0 else "BEARISH" if net < 0 else "NEUTRAL",
        }
    return {"available": False, "reason": "no_valid_common_nearest_expiry"}


def _wilson(correct, total, z=1.959963984540054):
    if not total:
        return None
    p = correct / total
    den = 1 + z*z/total
    center = (p + z*z/(2*total))/den
    half = z*math.sqrt((p*(1-p)+z*z/(4*total))/total)/den
    return [round(100*(center-half), 2), round(100*(center+half), 2)]


def _metrics(rows, field):
    selected = [r for r in rows if r["actual"] in ("UP", "DOWN")
                and r.get(field) in ("BULLISH", "BEARISH")]
    correct = sum((r[field] == "BULLISH" and r["actual"] == "UP")
                  or (r[field] == "BEARISH" and r["actual"] == "DOWN")
                  for r in selected)
    n = len(selected)
    return {
        "directional_calls": n,
        "correct": correct,
        "accuracy_pct": round(100*correct/n, 2) if n else None,
        "wilson_95_ci_pct": _wilson(correct, n),
        "coverage_pct": round(100*n/len(rows), 2) if rows else None,
        "contrarian_accuracy_pct": round(100*(n-correct)/n, 2) if n else None,
    }


def _paired_exact_test(rows, left, right):
    """Exact two-sided McNemar/binomial test on discordant correctness pairs."""
    a_better = b_better = 0
    for row in rows:
        if row["actual"] not in ("UP", "DOWN"):
            continue
        x, y = row.get(left), row.get(right)
        if x not in ("BULLISH", "BEARISH") or y not in ("BULLISH", "BEARISH"):
            continue
        x_ok = (x == "BULLISH" and row["actual"] == "UP") or (x == "BEARISH" and row["actual"] == "DOWN")
        y_ok = (y == "BULLISH" and row["actual"] == "UP") or (y == "BEARISH" and row["actual"] == "DOWN")
        if x_ok and not y_ok:
            a_better += 1
        elif y_ok and not x_ok:
            b_better += 1
    n = a_better + b_better
    if not n:
        p = 1.0
    else:
        tail = sum(math.comb(n, k) for k in range(min(a_better, b_better)+1)) / (2**n)
        p = min(1.0, 2*tail)
    return {"left_only_correct": a_better, "right_only_correct": b_better,
            "discordant_pairs": n, "exact_two_sided_p_value": round(p, 6)}


def build_report(oi_archive, close_archive, min_holdout_samples=30):
    oi_rows = oi_archive.get("records") if isinstance(oi_archive, dict) else None
    close_rows = close_archive.get("records") if isinstance(close_archive, dict) else None
    if not isinstance(oi_rows, list) or not isinstance(close_rows, list):
        raise ValueError("archives must contain records arrays")
    oi_by_date = {}
    for row in oi_rows:
        day = str(row.get("date") or "")
        if len(day) == 10:
            if day in oi_by_date:
                raise ValueError(f"duplicate OI date: {day}")
            oi_by_date[day] = row
    closes = {}
    for row in close_rows:
        day = str(row.get("date") or "")
        if len(day) == 10:
            if day in closes:
                raise ValueError(f"duplicate close date: {day}")
            closes[day] = row
    dates = sorted(closes)
    output = {}
    for symbol in SYMBOLS:
        observations = []
        skipped = {"missing_adjacent_oi_pair": 0, "missing_close": 0,
                   "flat_outcome": 0, "atm5_unavailable": 0, "atm10_unavailable": 0}
        for i in range(1, len(dates)-1):
            prev_day, signal_day, next_day = dates[i-1], dates[i], dates[i+1]
            previous, signal_record = oi_by_date.get(prev_day), oi_by_date.get(signal_day)
            if previous is None or signal_record is None:
                skipped["missing_adjacent_oi_pair"] += 1
                continue
            spot = _index_close(closes[signal_day], symbol)
            next_close = _index_close(closes[next_day], symbol)
            if spot is None or next_close is None:
                skipped["missing_close"] += 1
                continue
            change = next_close - spot
            actual = _direction(change)
            if actual == "FLAT":
                skipped["flat_outcome"] += 1
                continue
            atm_results = {
                steps: score_window(previous, signal_record, symbol, spot, steps)
                for steps in WINDOWS
            }
            # Anchor broad EOD OI to the exact expiry selected by the ATM
            # window; never compare a weekly expiry with a different expiry.
            comparison_expiry = atm_results[5].get("expiry")
            eod = eod_oi_signal(signal_record, symbol, comparison_expiry)
            row = {
                "signal_date": signal_day, "next_session_date": next_day,
                "spot_close": spot, "next_close": next_close,
                "next_change_pct": round(100*change/spot, 5), "actual": actual,
                "comparison_expiry": comparison_expiry,
                "eod_expiry": eod.get("expiry"),
                "eod_oi_signal": eod.get("signal") if eod.get("available") else None,
                "eod_oi_detail": eod,
            }
            for steps in WINDOWS:
                result = atm_results[steps]
                field = f"atm{steps}_signal"
                row[field] = result.get("signal") if result.get("available") else None
                row[f"atm{steps}_expiry"] = result.get("expiry")
                row[f"atm{steps}_reason"] = result.get("reason")
            if row["atm5_signal"] is None:
                skipped["atm5_unavailable"] += 1
            if row["atm10_signal"] is None:
                skipped["atm10_unavailable"] += 1
            # A combined call is issued only when independent methods agree.
            for steps in WINDOWS:
                atm = row[f"atm{steps}_signal"]
                eod_signal = row["eod_oi_signal"]
                row[f"combined{steps}_signal"] = (
                    eod_signal if eod_signal == atm and eod_signal in ("BULLISH", "BEARISH")
                    else None
                )
            observations.append(row)

        split = int(len(observations) * 0.60)
        train, holdout = observations[:split], observations[split:]
        fields = ("eod_oi_signal", "atm5_signal", "atm10_signal",
                  "combined5_signal", "combined10_signal")
        holdout_metrics = {field: _metrics(holdout, field) for field in fields}
        train_metrics = {field: _metrics(train, field) for field in fields}
        paired = {}
        for steps in WINDOWS:
            atm_field = f"atm{steps}_signal"
            paired[f"eod_vs_atm{steps}"] = _paired_exact_test(holdout, "eod_oi_signal", atm_field)
        eligible = all(holdout_metrics[field]["directional_calls"] >= min_holdout_samples
                       for field in ("eod_oi_signal", "atm5_signal"))
        output[symbol] = {
            "observations": observations,
            "chronological_split": {"train_observations": len(train), "holdout_observations": len(holdout),
                                    "train_fraction": 0.60, "holdout_fraction": 0.40},
            "train_metrics": train_metrics, "holdout_metrics": holdout_metrics,
            "paired_holdout_tests": paired, "skipped": skipped,
            "minimum_holdout_samples_required": min_holdout_samples,
            "research_status": "MINIMUM_HOLDOUT_MET" if eligible else "INSUFFICIENT_HOLDOUT",
        }
    return {
        "status": "research_only",
        "method": "EOD total PE change_in_oi minus CE change_in_oi on the exact same expiry selected by the audited ATM window; compared with the same-expiry/same-strike ATM premium+OI classifier.",
        "outcome": "Immediately next official archived NSE index close versus signal-day close.",
        "split": "Chronological 60% train / 40% holdout; no random shuffle.",
        "combined_rule": "Combined signal is emitted only when EOD OI and ATM signal agree; disagreement is NO CALL, not a forced directional vote.",
        "paired_test": "Exact two-sided McNemar/binomial test on holdout correctness disagreements; exploratory, no multiple-testing claim.",
        "production_score_changed": False, "eligible_for_live_score": False,
        "source_archive_sessions": len(oi_by_date),
        "source_archive_first_date": min(oi_by_date) if oi_by_date else None,
        "source_archive_last_date": max(oi_by_date) if oi_by_date else None,
        "close_archive_sessions": len(dates),
        "by_asset": output,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--oi-archive", default="nse_index_option_oi.json")
    parser.add_argument("--close-archive", default="nse_index_close_archive.json")
    parser.add_argument("--out", default="eod_oi_atm_incremental_report.json")
    parser.add_argument("--min-holdout-samples", type=int, default=30)
    args = parser.parse_args()
    report = build_report(json.loads(Path(args.oi_archive).read_text()),
                          json.loads(Path(args.close_archive).read_text()),
                          args.min_holdout_samples)
    Path(args.out).write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(json.dumps({
        "status": report["status"], "oi_sessions": report["source_archive_sessions"],
        "last_date": report["source_archive_last_date"],
        "holdout": {symbol: report["by_asset"][symbol]["holdout_metrics"] for symbol in SYMBOLS},
        "paired_tests": {symbol: report["by_asset"][symbol]["paired_holdout_tests"] for symbol in SYMBOLS},
        "production_score_changed": False, "report": args.out,
    }, sort_keys=True))


if __name__ == "__main__":
    main()
