#!/usr/bin/env python3
"""Export and audit the P4 (ATM_6_10) CE/PE legs from the ATM research report.

Research-only. Reads atm_option_window_backtest_report.json; never changes
production data or scores. Pair identity is exact index + signal date +
next-session date + expiry + strike. CE and PE are never substituted.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ASSETS = ("NIFTY", "BANKNIFTY")
WINDOW = "atm_plus_minus_10"
BAND = "ATM_6_10"

LEG_FIELDS = [
    "index", "signal_date", "next_session_date", "expiry", "strike", "side",
    "distance_from_atm_steps", "distance_band", "classified",
    "contract_oi_direction", "category", "oi_change", "oi_change_quantity",
    "premium_change", "previous_premium", "current_premium", "unclassified_reason",
]
PAIR_FIELDS = [
    "index", "signal_date", "next_session_date", "expiry", "strike",
    "pair_status", "ce_classified", "pe_classified", "ce_oi_direction",
    "pe_oi_direction", "oi_direction_match", "ce_category", "pe_category",
    "ce_oi_change", "pe_oi_change", "ce_premium_change", "pe_premium_change",
    "ce_unclassified_reason", "pe_unclassified_reason",
]


def build_p4_audit(report):
    if report.get("status") != "exploratory_only":
        raise ValueError("input report is not marked exploratory_only")
    legs = []
    seen = set()
    expected_pairs = set()
    for asset in ASSETS:
        observations = (report.get("by_asset", {}).get(asset, {}).get("observations") or [])
        for obs in observations:
            window = (obs.get("windows") or {}).get(WINDOW) or {}
            # Build the pair universe from the independent expected grid, not
            # from observed legs. This preserves CE+PE pairs when both are absent.
            for expected in window.get("expected_contracts") or []:
                if expected.get("distance_band") != BAND:
                    continue
                side = str(expected.get("side") or "").upper()
                if side not in ("CE", "PE"):
                    raise ValueError(f"invalid expected option side in P4 grid: {side!r}")
                expected_pairs.add((
                    asset, str(obs.get("signal_date") or ""),
                    str(obs.get("next_session_date") or ""),
                    str(expected.get("expiry") or ""), float(expected.get("strike")),
                ))
            for detail in window.get("contract_details") or []:
                if detail.get("distance_band") != BAND:
                    continue
                side = str(detail.get("side") or "").upper()
                if side not in ("CE", "PE"):
                    raise ValueError(f"invalid option side in P4 detail: {side!r}")
                key = (
                    asset, str(obs.get("signal_date") or ""),
                    str(obs.get("next_session_date") or ""),
                    str(detail.get("expiry") or ""), float(detail.get("strike")),
                    side,
                )
                if key in seen:
                    raise ValueError(f"duplicate P4 contract leg: {key}")
                seen.add(key)
                legs.append({
                    "index": asset,
                    "signal_date": key[1],
                    "next_session_date": key[2],
                    "expiry": key[3],
                    "strike": key[4],
                    "side": side,
                    "distance_from_atm_steps": detail.get("distance_from_atm_steps"),
                    "distance_band": BAND,
                    "classified": bool(detail.get("classified")),
                    "contract_oi_direction": detail.get("direction"),
                    "category": detail.get("category"),
                    "oi_change": detail.get("oi_change"),
                    "oi_change_quantity": detail.get("oi_change_quantity"),
                    "premium_change": detail.get("premium_change"),
                    "previous_premium": detail.get("previous_premium"),
                    "current_premium": detail.get("current_premium"),
                    "unclassified_reason": detail.get("reason"),
                })

    if not expected_pairs:
        raise ValueError("P4 expected-contract grid missing; cannot claim pair completeness")
    groups = {key: {} for key in expected_pairs}
    for leg in legs:
        key = (leg["index"], leg["signal_date"], leg["next_session_date"],
               leg["expiry"], leg["strike"])
        side = leg["side"]
        if side in groups[key]:
            raise ValueError(f"duplicate side in P4 CE/PE pair: {key} {side}")
        groups[key][side] = leg

    pair_rows = []
    status_counts = Counter()
    by_asset = {asset: Counter() for asset in ASSETS}
    for key in sorted(groups):
        sides = groups[key]
        ce, pe = sides.get("CE"), sides.get("PE")
        if ce is None and pe is None:
            status = "BOTH_MISSING"
        elif ce is None:
            status = "MISSING_CE"
        elif pe is None:
            status = "MISSING_PE"
        elif ce["classified"] and pe["classified"]:
            status = "BOTH_CLASSIFIED"
        elif ce["classified"]:
            status = "CE_ONLY_CLASSIFIED"
        elif pe["classified"]:
            status = "PE_ONLY_CLASSIFIED"
        else:
            status = "BOTH_UNCLASSIFIED"
        status_counts[status] += 1
        by_asset[key[0]][status] += 1
        ce_dir = ce.get("contract_oi_direction") if ce else None
        pe_dir = pe.get("contract_oi_direction") if pe else None
        pair_rows.append({
            "index": key[0], "signal_date": key[1], "next_session_date": key[2],
            "expiry": key[3], "strike": key[4], "pair_status": status,
            "ce_classified": ce["classified"] if ce else None,
            "pe_classified": pe["classified"] if pe else None,
            "ce_oi_direction": ce_dir, "pe_oi_direction": pe_dir,
            "oi_direction_match": (ce_dir == pe_dir) if ce and pe and ce_dir and pe_dir else None,
            "ce_category": ce.get("category") if ce else None,
            "pe_category": pe.get("category") if pe else None,
            "ce_oi_change": ce.get("oi_change") if ce else None,
            "pe_oi_change": pe.get("oi_change") if pe else None,
            "ce_premium_change": ce.get("premium_change") if ce else None,
            "pe_premium_change": pe.get("premium_change") if pe else None,
            "ce_unclassified_reason": ce.get("unclassified_reason") if ce else "MISSING_CE_LEG",
            "pe_unclassified_reason": pe.get("unclassified_reason") if pe else "MISSING_PE_LEG",
        })

    classified_legs = [row for row in legs if row["classified"]]
    unclassified_legs = [row for row in legs if not row["classified"]]
    summary = {
        "status": "exploratory_only",
        "source_report": "atm_option_window_backtest_report.json",
        "scope": "P4 FAR (ATM_6_10), exact CE/PE contracts, NIFTY and BANKNIFTY",
        "pair_key": ["index", "signal_date", "next_session_date", "expiry", "strike"],
        "leg_count": len(legs),
        "classified_leg_count": len(classified_legs),
        "unclassified_leg_count": len(unclassified_legs),
        "pair_count": len(pair_rows),
        "expected_pair_count": len(expected_pairs),
        "expected_leg_count": 2 * len(expected_pairs),
        "observed_leg_count": len(legs),
        "missing_leg_count": 2 * len(expected_pairs) - len(legs),
        "pair_status_counts": dict(sorted(status_counts.items())),
        "by_asset": {asset: {
            "leg_count": sum(1 for row in legs if row["index"] == asset),
            "classified_leg_count": sum(1 for row in legs if row["index"] == asset and row["classified"]),
            "unclassified_leg_count": sum(1 for row in legs if row["index"] == asset and not row["classified"]),
            "pair_count": sum(1 for row in pair_rows if row["index"] == asset),
            "pair_status_counts": dict(sorted(by_asset[asset].items())),
        } for asset in ASSETS},
        "oi_direction_match_limit": "A matching CE/PE direction is a shared OI classification, not independent confirmation.",
        "performance_limit": "This export audits signal-day EOD OI classification only; it does not establish intraday first-touch or executable P&L.",
        "production_score_changed": False,
        "eligible_for_live_score": False,
    }
    return legs, pair_rows, summary


def write_csv(path, rows, fields):
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", default="atm_option_window_backtest_report.json")
    parser.add_argument("--classified-out", default="P4_FAR_classified.csv")
    parser.add_argument("--unclassified-out", default="P4_FAR_unclassified.csv")
    parser.add_argument("--pairs-out", default="P4_CE_PE_pair_audit.csv")
    parser.add_argument("--summary-out", default="P4_pair_audit_summary.json")
    args = parser.parse_args()
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    legs, pairs, summary = build_p4_audit(report)
    write_csv(args.classified_out, [row for row in legs if row["classified"]], LEG_FIELDS)
    write_csv(args.unclassified_out, [row for row in legs if not row["classified"]], LEG_FIELDS)
    write_csv(args.pairs_out, pairs, PAIR_FIELDS)
    Path(args.summary_out).write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
