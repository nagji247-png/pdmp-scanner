#!/usr/bin/env python3
"""Archive official BSE SENSEX index-futures OI from the BSE UDiFF bhavcopy."""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import math
import re
from pathlib import Path

import requests

ARCHIVE = Path("bse_sensex_futures_archive.json")
BASE_URL = "https://www.bseindia.com/download/Bhavcopy/Derivative/BhavCopy_BSE_FO_0_0_0_{date}_F_0000.CSV"
SOURCE = "BSE official F&O UDiFF Common Bhavcopy · SENSEX IDF"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/155.0.0.0 Safari/537.36",
    "Accept": "text/csv,text/plain,application/octet-stream,*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.bseindia.com/",
    "Origin": "https://www.bseindia.com",
}


def parse_date(value):
    raw = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%d-%b-%y", "%d/%m/%Y", "%d %b %Y", "%d%b%Y"):
        try:
            return dt.datetime.strptime(raw, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"invalid BSE UDiFF date: {raw!r}")


def number(value, integer=False):
    raw = str(value if value is not None else "").replace(",", "").strip()
    if not raw:
        return None
    try:
        result = float(raw)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(result) or (integer and not result.is_integer()):
        return None
    return int(result) if integer else result


def normalized_headers(headers):
    return {re.sub(r"[^a-z0-9]", "", str(h or "").lower()): h for h in headers or []}


def parse_bse_udiff_csv(payload, expected_date):
    if not isinstance(payload, (bytes, bytearray, str)) or not payload:
        raise ValueError("empty BSE UDiFF payload")
    raw = payload.decode("utf-8-sig", errors="replace") if isinstance(payload, (bytes, bytearray)) else payload
    if raw.lstrip().startswith(("<", "{", "[")):
        raise ValueError("BSE UDiFF response is HTML/JSON, not CSV")
    reader = csv.DictReader(io.StringIO(raw))
    headers = normalized_headers(reader.fieldnames)
    required = ("bizdt", "sgmt", "src", "fininstrmtp", "tckrsymb", "xprydt",
                "opnintrst", "chnginopnintrst", "clspric")
    missing = [key for key in required if key not in headers]
    if missing:
        raise ValueError("BSE UDiFF CSV missing columns: " + ", ".join(missing))
    expected = parse_date(expected_date)
    records, seen = [], set()
    for row in reader:
        get = lambda key: row.get(headers[key])
        if str(get("sgmt") or "").strip().upper() != "FO":
            continue
        if str(get("src") or "").strip().upper() not in ("BSE", "BFO"):
            continue
        if str(get("fininstrmtp") or "").strip().upper() != "IDF":
            continue
        if str(get("tckrsymb") or "").strip().upper() != "SENSEX":
            continue
        trade_date = parse_date(get("bizdt"))
        if trade_date != expected:
            raise ValueError(f"BSE UDiFF BizDt mismatch: {trade_date} != {expected}")
        expiry = parse_date(get("xprydt"))
        oi = number(get("opnintrst"), integer=True)
        change = number(get("chnginopnintrst"), integer=True)
        close = number(get("clspric"))
        if oi is None or oi < 0 or change is None or close is None or close <= 0:
            raise ValueError(f"invalid BSE SENSEX IDF values for {expiry}")
        key = expiry.isoformat()
        if key in seen:
            raise ValueError(f"duplicate BSE SENSEX IDF expiry: {key}")
        seen.add(key)
        records.append({
            "symbol": "SENSEX", "instrument_type": "IDF", "expiry": key,
            "open_interest": oi, "change_in_oi": change, "close": round(close, 6),
        })
    if not records:
        raise ValueError("no BSE SENSEX IDF rows found")
    return sorted(records, key=lambda row: row["expiry"])


def fetch_bhavcopy(day, session=None):
    target = parse_date(day)
    url = BASE_URL.format(date=target.strftime("%Y%m%d"))
    client = session or requests.Session()
    response = client.get(url, headers=HEADERS, timeout=(10, 30))
    if response.status_code == 404:
        raise FileNotFoundError(f"BSE SENSEX futures bhavcopy not published for {target.isoformat()}")
    if response.status_code != 200 or not response.content:
        raise RuntimeError(f"BSE SENSEX futures bhavcopy HTTP {response.status_code}")
    if response.content.lstrip().startswith(b"<"):
        raise FileNotFoundError(f"BSE returned its not-published page for {target.isoformat()}")
    return response.content, response.url or url


def append_record(path, day, source_url, payload, contracts, captured_at=None):
    target = Path(path)
    data = json.loads(target.read_text(encoding="utf-8")) if target.is_file() else {"schema_version": 1, "records": []}
    records = [row for row in data.get("records", []) if row.get("date") != str(day)]
    records.append({
        "date": str(day), "source": SOURCE, "source_url": source_url,
        "sha256": hashlib.sha256(payload).hexdigest(),
        "captured_at": captured_at or dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        "contract_count": len(contracts), "contracts": contracts,
        # Diagnostic-only until the live endpoint and historical series are validated.
        "research_only": True, "score_eligible": False,
    })
    records.sort(key=lambda row: row["date"])
    data["records"] = records[-260:]
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_suffix(target.suffix + ".tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(target)
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    parser.add_argument("--output", default=str(ARCHIVE))
    args = parser.parse_args()
    day = parse_date(args.date)
    payload, url = fetch_bhavcopy(day)
    contracts = parse_bse_udiff_csv(payload, day)
    append_record(args.output, day.isoformat(), url, payload, contracts)
    print(json.dumps({"date": day.isoformat(), "contract_count": len(contracts), "source": SOURCE}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
