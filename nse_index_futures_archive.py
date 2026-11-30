#!/usr/bin/env python3
"""Archive official NSE UDiFF FUTIDX rows for index-futures research.

The archive is deliberately diagnostic-only. It never creates a trading signal
or marks the Index Futures score component as validated.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
import time
import zipfile
from pathlib import Path

import requests

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
ARCHIVE_PATH = Path("nse_index_futures_archive.json")
CALENDAR_PATH = Path("exchange_calendar.json")
BASE_URL = "https://nsearchives.nseindia.com/content/fo/BhavCopy_NSE_FO_0_0_0_{date}_F_0000.csv.zip"
SOURCE = "NSE official F&O UDiFF Common Bhavcopy Final · FUTIDX"
SYMBOLS = ("NIFTY", "BANKNIFTY", "FINNIFTY", "MIDCPNIFTY", "NIFTYNXT50")
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
    "Accept": "application/zip,application/octet-stream,*/*",
    "Referer": "https://www.nseindia.com/all-reports-derivatives",
}


def parse_date(value):
    raw = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%Y", "%d %b %Y", "%d%b%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"invalid exchange date: {raw!r}")


def parse_number(value, integer=False):
    raw = str(value if value is not None else "").replace(",", "").strip()
    if not raw:
        return None
    try:
        number = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(number) or (integer and not number.is_integer()):
        return None
    return int(number) if integer else number


def normalized_headers(headers):
    return {re.sub(r"[^a-z0-9]", "", str(h or "").lower()): h for h in headers or []}


def parse_udiff_zip(payload, expected_date, symbols=SYMBOLS):
    if not isinstance(payload, (bytes, bytearray)) or not payload:
        raise ValueError("empty NSE UDiFF ZIP payload")
    if not zipfile.is_zipfile(io.BytesIO(payload)):
        raise ValueError("NSE UDiFF response is not a valid ZIP")
    expected = parse_date(expected_date)
    selected = set(symbols)
    records = []
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(csv_names) != 1:
            raise ValueError("UDiFF ZIP must contain exactly one CSV")
        raw = archive.read(csv_names[0]).decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(raw))
    headers = normalized_headers(reader.fieldnames)
    required = ("bizdt", "sgmt", "src", "fininstrmtp", "tckrsymb", "xprydt",
                "opnintrst", "chnginopnintrst", "clspric")
    missing = [name for name in required if name not in headers]
    if missing:
        raise ValueError("UDiFF CSV missing required columns: " + ", ".join(missing))

    seen = set()
    for row in reader:
        get = lambda key: row.get(headers[key])
        if str(get("sgmt") or "").strip().upper() != "FO":
            continue
        if str(get("src") or "").strip().upper() != "NSE":
            continue
        if str(get("fininstrmtp") or "").strip().upper() != "FUTIDX":
            continue
        symbol = str(get("tckrsymb") or "").strip().upper()
        if symbol not in selected:
            continue
        trade_day = parse_date(get("bizdt"))
        if trade_day != expected:
            raise ValueError(f"UDiFF BizDt mismatch for {symbol}: {trade_day} != {expected}")
        expiry = parse_date(get("xprydt"))
        oi = parse_number(get("opnintrst"), integer=True)
        oi_change = parse_number(get("chnginopnintrst"), integer=True)
        close = parse_number(get("clspric"))
        if oi is None or oi < 0 or oi_change is None or close is None or close <= 0:
            raise ValueError(f"invalid FUTIDX OI/change/close for {symbol} {expiry}")
        key = (symbol, expiry.isoformat())
        if key in seen:
            raise ValueError(f"duplicate FUTIDX contract row: {key}")
        seen.add(key)
        records.append({
            "symbol": symbol, "instrument_type": "FUTIDX",
            "expiry": expiry.isoformat(), "open_interest": oi,
            "change_in_oi": oi_change, "close": round(close, 6),
        })
    if not records:
        raise ValueError("no NSE FUTIDX rows found for configured index symbols")
    counts = {symbol: sum(1 for row in records if row["symbol"] == symbol) for symbol in selected}
    # NIFTY and BANKNIFTY are mandatory for the requested index-futures pipeline.
    absent = [symbol for symbol in ("NIFTY", "BANKNIFTY") if counts.get(symbol, 0) == 0]
    if absent:
        raise ValueError("required index FUTIDX symbols absent: " + ", ".join(absent))
    return sorted(records, key=lambda row: (row["symbol"], row["expiry"]))


def fetch_official_bhavcopy(day, session=None):
    client = session or requests.Session()
    url = BASE_URL.format(date=parse_date(day).strftime("%Y%m%d"))
    response = client.get(url, headers=HEADERS, timeout=(10, 30))
    if response.status_code == 404:
        raise FileNotFoundError(f"NSE UDiFF FO Bhavcopy not published for {day}")
    if response.status_code != 200 or not response.content:
        raise RuntimeError(f"NSE UDiFF FO Bhavcopy HTTP {response.status_code}")
    return response.content, url


def append_session(archive, day, source_url, payload, rows, captured_at=None):
    day_text = parse_date(day).isoformat()
    digest = hashlib.sha256(payload).hexdigest()
    records = archive.setdefault("records", [])
    existing = next((row for row in records if row.get("date") == day_text), None)
    if existing:
        if existing.get("sha256") != digest:
            raise ValueError(f"different NSE UDiFF snapshot already archived for {day_text}")
        return False
    records.append({
        "date": day_text, "source": SOURCE, "source_url": source_url,
        "sha256": digest,
        "captured_at": captured_at or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "contract_count": len(rows), "symbols": sorted({row["symbol"] for row in rows}),
        "contracts": rows, "research_only": True, "score_eligible": False,
    })
    records.sort(key=lambda row: row["date"])
    archive["records"] = records
    return True


def load_json(path, fallback):
    target = Path(path)
    if not target.exists():
        return fallback
    try:
        return json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"invalid JSON at {target}; refusing overwrite: {exc}")


def write_archive(path, archive):
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(str(target) + ".tmp")
    temp.write_text(json.dumps(archive, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(target)



def is_exchange_session(day, calendar):
    """Return True only for dates confirmed as sessions by the supplied NSE calendar."""
    if not isinstance(calendar, dict) or calendar.get("calendar_year") != day.year:
        return False
    special = calendar.get("special_sessions") or {}
    if day.isoformat() in special:
        return True
    holidays = {
        str(row.get("date")) for row in calendar.get("holidays", [])
        if isinstance(row, dict)
    }
    return day.weekday() < 5 and day.isoformat() not in holidays

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", help="NSE trade date YYYY-MM-DD; defaults to current IST date")
    parser.add_argument("--archive", default=str(ARCHIVE_PATH))
    args = parser.parse_args()
    day = parse_date(args.date) if args.date else dt.datetime.now(IST).date()
    calendar = load_json(CALENDAR_PATH, {})
    if not is_exchange_session(day, calendar):
        status = "skipped_non_session" if day.weekday() >= 5 else "skipped_holiday"
        print(json.dumps({"date": day.isoformat(), "status": status}))
        return
    archive = load_json(args.archive, {"version": 1, "records": []})
    payload, url = fetch_official_bhavcopy(day)
    rows = parse_udiff_zip(payload, day)
    changed = append_session(archive, day, url, payload, rows)
    archive["updated_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    write_archive(args.archive, archive)
    print(json.dumps({
        "date": day.isoformat(), "status": "captured" if changed else "already_captured",
        "source": SOURCE, "contracts": len(rows),
        "symbols": sorted({row["symbol"] for row in rows}),
        "score_eligible": False, "archive": args.archive,
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
