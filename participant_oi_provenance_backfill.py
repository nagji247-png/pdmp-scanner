#!/usr/bin/env python3
"""Verify the participant OI records used by the current MMI window.

Only legacy records inside the current 22-session MMI window are eligible.
Existing archived participant values are never overwritten.
"""
import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import time
from pathlib import Path

import requests

ARCHIVE_PATH = Path("participant_oi_history.json")
MMI_PATH = Path("market_mood_index.json")
MAX_REQUESTS_PER_RUN = 15
NSE_URL = "https://archives.nseindia.com/content/nsccl/fao_participant_oi_{date}.csv"
HEADERS = {
    "User-Agent": "Mozilla/5.0",
    "Accept": "text/csv,text/plain,*/*",
    "Referer": "https://www.nseindia.com/",
}
GROUPS = ("FII", "DII", "PRO", "CLIENT")
REQUIRED_FIELDS = ("future_index_long", "future_index_short")


def _norm(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").replace("\ufeff", "").lower())


def _integer(value):
    raw = str(value or "").replace(",", "").strip()
    if not raw:
        raise ValueError("blank numeric field")
    number = float(raw)
    if not number.is_integer() or number < 0:
        raise ValueError("invalid non-negative integer")
    return int(number)


def parse_nse_participant_csv(raw_bytes):
    """Parse the two MMI-required index-futures columns for all four participants."""
    text = raw_bytes.decode("utf-8-sig", errors="strict")
    lines = [line for line in text.splitlines() if line.strip()]
    header_at = next(
        (i for i, line in enumerate(lines)
         if "clienttype" in _norm(line) or "participanttype" in _norm(line)),
        None,
    )
    if header_at is None:
        raise ValueError("NSE participant CSV header not found")
    reader = csv.DictReader(lines[header_at:])
    if not reader.fieldnames:
        raise ValueError("NSE participant CSV has no header")
    fields = {_norm(name): name for name in reader.fieldnames if name}
    type_key = next(
        (fields[key] for key in ("clienttype", "participant", "participanttype")
         if key in fields),
        None,
    )
    long_key = fields.get("futureindexlong")
    short_key = fields.get("futureindexshort")
    if not type_key or not long_key or not short_key:
        raise ValueError("NSE CSV missing participant or required index-futures columns")

    parsed = {}
    for row in reader:
        group = str(row.get(type_key, "")).strip().upper()
        if group not in GROUPS:
            continue
        if group in parsed:
            raise ValueError(f"duplicate participant row: {group}")
        parsed[group] = {
            "future_index_long": _integer(row.get(long_key)),
            "future_index_short": _integer(row.get(short_key)),
        }
    if set(parsed) != set(GROUPS):
        raise ValueError("NSE CSV does not contain all four participant rows")
    return parsed


def compare_index_futures(existing, official):
    """Return field paths whose stored values differ from the official CSV."""
    mismatches = []
    participants = existing.get("participants", {}) if isinstance(existing, dict) else {}
    for group in GROUPS:
        row = participants.get(group, {})
        for field in REQUIRED_FIELDS:
            if row.get(field) != official[group][field]:
                mismatches.append(f"{group}.{field}")
    return mismatches


def _fetch_exact_date(date, getter=None):
    getter = getter or requests.get
    url = NSE_URL.format(date=dt.date.fromisoformat(date).strftime("%d%m%Y"))
    response = getter(url, headers=HEADERS, timeout=15)
    if response.status_code != 200 or not response.content:
        raise RuntimeError(f"NSE HTTP {response.status_code} or empty response")
    raw = bytes(response.content)
    official = parse_nse_participant_csv(raw)
    return {
        "url": url,
        "sha256": hashlib.sha256(raw).hexdigest(),
        "bytes": len(raw),
        "retrieved_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "participants": official,
    }


def audit_archive(archive, max_requests=MAX_REQUESTS_PER_RUN, getter=None, now=None,
                  pause_seconds=2.0, start_date=None, end_date=None):
    if not isinstance(archive, dict) or not isinstance(archive.get("records"), list):
        raise ValueError("participant_oi_history.json has an invalid structure")
    limit = max(0, min(int(max_requests), MAX_REQUESTS_PER_RUN))
    now = now or dt.datetime.now(dt.timezone.utc)
    records = archive["records"]
    # Fail closed: never audit the full archive. Only dates explicitly supplied
    # from the current MMI calculation window are eligible.
    if not start_date or not end_date:
        raise ValueError("current MMI window start_date/end_date are required")
    dt.date.fromisoformat(start_date)
    dt.date.fromisoformat(end_date)
    if start_date > end_date:
        raise ValueError("invalid MMI verification window")
    in_window = [
        row for row in records
        if isinstance(row, dict) and row.get("date")
        and start_date <= str(row["date"]) <= end_date
    ]
    pending = [
        row for row in in_window
        if row.get("provenance_status", "legacy_unverified")
            in ("legacy_unverified", None, "", "source_unavailable")
    ]
    checked = verified = mismatched = unavailable = 0

    for index, record in enumerate(pending[:limit]):
        checked += 1
        date = record["date"]
        try:
            fetched = _fetch_exact_date(date, getter=getter)
            mismatch_fields = compare_index_futures(record, fetched["participants"])
            record.update({
                "source_url": fetched["url"],
                "source_sha256": fetched["sha256"],
                "source_bytes": fetched["bytes"],
                "retrieved_at": fetched["retrieved_at"],
                "provenance_status": "sha256_verified" if not mismatch_fields else "mismatch",
                "verification_status": "participant_values_match" if not mismatch_fields else "participant_values_mismatch",
                "verification_scope": "FII_DII_PRO_CLIENT.future_index_long_and_short",
                "verified_at": fetched["retrieved_at"],
            })
            if mismatch_fields:
                record["verification_mismatch_fields"] = mismatch_fields
                mismatched += 1
            else:
                record.pop("verification_mismatch_fields", None)
                verified += 1
        except Exception as exc:
            record["provenance_status"] = "source_unavailable"
            record["verification_status"] = "not_verified"
            record["verification_error"] = str(exc)[:240]
            record["verification_attempted_at"] = now.isoformat()
            unavailable += 1
        if index + 1 < min(limit, len(pending)) and pause_seconds > 0:
            time.sleep(pause_seconds)

    archive["updated_at"] = now.isoformat()
    remaining = sum(
        1 for row in records
        if isinstance(row, dict)
        and row.get("provenance_status", "legacy_unverified") in ("legacy_unverified", None, "")
    )
    verified_total = sum(
        1 for row in records
        if isinstance(row, dict) and row.get("provenance_status") == "sha256_verified"
    )
    mismatched_total = sum(
        1 for row in records
        if isinstance(row, dict) and row.get("provenance_status") == "mismatch"
    )
    unavailable_total = sum(
        1 for row in records
        if isinstance(row, dict) and row.get("provenance_status") == "source_unavailable"
    )
    archive["provenance_backfill"] = {
        "last_run_at": now.isoformat(),
        "max_requests_per_run": MAX_REQUESTS_PER_RUN,
        "verification_scope": "current_mmi_window_only",
        "window_start_date": start_date,
        "window_end_date": end_date,
        "window_record_count": len(in_window),
        "checked_this_run": checked,
        "verified_this_run": verified,
        "mismatched_this_run": mismatched,
        "unavailable_this_run": unavailable,
        "verified_total": verified_total,
        "mismatched_total": mismatched_total,
        "source_unavailable_total": unavailable_total,
        "remaining_legacy_unverified": remaining,
        "remaining_unverified_total": len(records) - verified_total,
        "policy": "exact-date NSE official CSV; compare FII/DII/PRO/CLIENT index-futures long and short; never overwrite archived values",
    }
    return archive


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-requests", type=int, default=MAX_REQUESTS_PER_RUN)
    parser.add_argument("--pause-seconds", type=float, default=2.0)
    args = parser.parse_args()
    archive = json.loads(ARCHIVE_PATH.read_text(encoding="utf-8"))
    mmi = json.loads(MMI_PATH.read_text(encoding="utf-8"))
    calculation = mmi.get("calculation", {})
    start_date = calculation.get("start_date")
    end_date = calculation.get("end_date")
    updated = audit_archive(
        archive, max_requests=args.max_requests, pause_seconds=args.pause_seconds,
        start_date=start_date, end_date=end_date,
    )
    ARCHIVE_PATH.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(updated["provenance_backfill"], ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
