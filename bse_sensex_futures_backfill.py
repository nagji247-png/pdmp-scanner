#!/usr/bin/env python3
"""Backfill official BSE SENSEX IDF futures OI for archived BSE spot sessions.

Existing dates are never requested again. Historical dates that BSE no longer
publishes are reported separately; the latest BSE spot session is mandatory.
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from bse_sensex_futures_archive import append_record, fetch_bhavcopy, parse_bse_udiff_csv

SPOT_ARCHIVE_PATH = Path("bse_sensex_close_archive.json")
FUTURES_ARCHIVE_PATH = Path("bse_sensex_futures_archive.json")


def load_json(path):
    target = Path(path)
    if not target.is_file():
        return {}
    return json.loads(target.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, default=60)
    parser.add_argument("--spot-archive", default=str(SPOT_ARCHIVE_PATH))
    parser.add_argument("--archive", default=str(FUTURES_ARCHIVE_PATH))
    parser.add_argument("--delay", type=float, default=1.2)
    args = parser.parse_args()
    if args.sessions < 1 or args.sessions > 260:
        parser.error("--sessions must be between 1 and 260")
    if args.delay < 0:
        parser.error("--delay cannot be negative")

    spot_data = load_json(args.spot_archive)
    spot_dates = sorted({
        str(row.get("date")) for row in (spot_data.get("records") or [])
        if isinstance(row, dict) and row.get("date")
    })[-args.sessions:]
    if not spot_dates:
        raise SystemExit("No BSE SENSEX spot archive dates available")

    archive = load_json(args.archive) or {"schema_version": 1, "records": []}
    existing = {
        str(row.get("date")) for row in (archive.get("records") or [])
        if isinstance(row, dict) and row.get("date")
    }
    missing = [day for day in spot_dates if day not in existing]
    captured, unavailable, failures = [], [], []

    for index, day in enumerate(missing):
        try:
            payload, url = fetch_bhavcopy(day)
            contracts = parse_bse_udiff_csv(payload, day)
            append_record(args.archive, day, url, payload, contracts)
            captured.append(day)
        except FileNotFoundError:
            unavailable.append(day)
        except Exception as exc:
            failures.append({"date": day, "error": str(exc)[:240]})
        if index + 1 < len(missing) and args.delay:
            time.sleep(args.delay)

    final_archive = load_json(args.archive) or {"records": []}
    final_dates = {
        str(row.get("date")) for row in (final_archive.get("records") or [])
        if isinstance(row, dict) and row.get("date")
    }
    latest_spot_date = spot_dates[-1]
    latest_ready = latest_spot_date in final_dates
    result = {
        "status": "complete" if not unavailable and not failures else "partial",
        "requested_sessions": args.sessions,
        "spot_sessions_available": len(spot_dates),
        "already_archived": len(spot_dates) - len(missing),
        "newly_captured": len(captured),
        "unpublished_or_unavailable": unavailable,
        "failures": failures,
        "latest_spot_date": latest_spot_date,
        "latest_session_ready": latest_ready,
        "source": "BSE official F&O UDiFF Common Bhavcopy · SENSEX IDF",
        "score_eligible": False,
        "archive": args.archive,
    }
    print(json.dumps(result, ensure_ascii=False))
    if failures or not latest_ready:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
