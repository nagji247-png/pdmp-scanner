#!/usr/bin/env python3
"""Backfill NSE index-futures UDiFF rows for archived NSE spot sessions.

Captured rows remain research-only. Existing archived dates are never fetched
again, preventing repeat requests and avoiding unnecessary exchange load.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import time
from pathlib import Path

import requests

from nse_index_futures_archive import (
    ARCHIVE_PATH, HEADERS, SOURCE, append_session, fetch_official_bhavcopy,
    load_json, parse_date, parse_udiff_zip, write_archive,
)

SPOT_ARCHIVE_PATH = Path("nse_index_close_archive.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, default=60)
    parser.add_argument("--end-date", help="latest session YYYY-MM-DD")
    parser.add_argument("--archive", default=str(ARCHIVE_PATH))
    parser.add_argument("--spot-archive", default=str(SPOT_ARCHIVE_PATH))
    parser.add_argument("--delay", type=float, default=1.2)
    args = parser.parse_args()
    if args.sessions < 1 or args.sessions > 260:
        parser.error("--sessions must be between 1 and 260")
    if args.delay < 0:
        parser.error("--delay cannot be negative")

    spot_data = load_json(args.spot_archive, {})
    spot_dates = sorted({
        str(row.get("date")) for row in (spot_data.get("records") or [])
        if isinstance(row, dict) and row.get("date")
    })
    if args.end_date:
        end_date = parse_date(args.end_date).isoformat()
        spot_dates = [day for day in spot_dates if day <= end_date]
    if not spot_dates:
        raise SystemExit("No NSE spot archive dates available for futures backfill")

    target_dates = spot_dates[-args.sessions:]
    archive = load_json(args.archive, {"version": 1, "records": []})
    existing = {
        str(row.get("date")) for row in (archive.get("records") or [])
        if isinstance(row, dict) and row.get("date")
    }
    missing_dates = [day for day in target_dates if day not in existing]

    session = requests.Session()
    session.headers.update(HEADERS)
    captured, unavailable, failures = [], [], []
    for index, day in enumerate(missing_dates):
        try:
            payload, url = fetch_official_bhavcopy(day, session=session)
            rows = parse_udiff_zip(payload, day)
            if append_session(archive, day, url, payload, rows):
                captured.append(day)
        except FileNotFoundError:
            unavailable.append(day)
        except Exception as exc:
            failures.append({"date": day, "error": str(exc)[:240]})
        if index + 1 < len(missing_dates) and args.delay:
            time.sleep(args.delay)

    if captured:
        archive["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        write_archive(args.archive, archive)

    result = {
        "status": "partial" if failures or unavailable else "complete",
        "requested_sessions": args.sessions,
        "spot_sessions_available": len(target_dates),
        "already_archived": len(target_dates) - len(missing_dates),
        "newly_captured": len(captured),
        "unpublished_or_unavailable": unavailable,
        "failures": failures,
        "source": SOURCE,
        "score_eligible": False,
        "archive": args.archive,
    }
    print(json.dumps(result, ensure_ascii=False))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
