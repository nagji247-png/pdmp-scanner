#!/usr/bin/env python3
"""Audit Eligible companies against NSE's four-level company classification.

This is an evidence collector only. It never edits production sector maps.
Only exact-symbol matches with all four NSE fields populated are marked verified.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import time
from pathlib import Path
from urllib.parse import quote_plus

from curl_cffi import requests

ROOT = Path(__file__).resolve().parent
ELIGIBLE_PATH = ROOT / "trinetra-eligible-data.json"
OVERRIDES_PATH = ROOT / "sector-mapping-overrides.json"
OUTPUT_PATH = ROOT / "nse-eligible-sector-audit.json"
FIELDS = ("macro", "sector", "industryInfo", "basicIndustry")
BASE_URL = "https://www.nseindia.com"
PAUSE_SECONDS = 1.5
RETRY_429_SECONDS = 120
TIMEOUT_SECONDS = 20


def load_json(path: Path, default):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def target_symbols(eligible: dict, overrides: dict) -> list[str]:
    stocks = overrides.get("stocks") if isinstance(overrides, dict) else {}
    stocks = stocks if isinstance(stocks, dict) else {}
    result = []
    seen = set()
    for company in eligible.get("companies", []):
        if not isinstance(company, dict):
            continue
        symbol = str(company.get("symbol") or "").strip().upper()
        if not symbol or symbol in seen:
            continue
        seen.add(symbol)
        current_sector = company.get("sector")
        already_mapped = isinstance(current_sector, str) and current_sector.strip()
        has_override = symbol in stocks and isinstance(stocks[symbol], dict)
        if not already_mapped and not has_override:
            result.append(symbol)
    return result


def extract_classification(payload: dict, symbol: str) -> dict:
    rows = payload.get("equityResponse") if isinstance(payload, dict) else None
    entry = next(
        (
            row for row in (rows or [])
            if isinstance(row, dict)
            and str(
                (row.get("metaData") or {}).get("symbol")
                or (row.get("secInfo") or {}).get("symbol")
                or ""
            ).strip().upper() == symbol
        ),
        None,
    )
    if not entry:
        return {"symbol": symbol, "symbol_matched": False, "verified": False,
                "error": "Exact NSE symbol match not found"}
    sec = entry.get("secInfo") or {}
    values = {key: sec.get(key) for key in FIELDS}
    complete = all(isinstance(values[key], str) and values[key].strip() for key in FIELDS)
    return {
        "symbol": symbol,
        "symbol_matched": True,
        "verified": complete,
        "classification": values,
        **({} if complete else {"error": "One or more NSE classification fields are empty"}),
    }


def main():
    eligible = load_json(ELIGIBLE_PATH, {})
    overrides = load_json(OVERRIDES_PATH, {"stocks": {}})
    symbols = target_symbols(eligible, overrides)
    limit = max(0, int(os.environ.get("NSE_SECTOR_AUDIT_LIMIT", "0") or "0"))
    if limit:
        symbols = symbols[:limit]

    session = requests.Session(impersonate="chrome")
    headers = {
        "Accept": "application/json, text/plain, */*",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36",
        "Cache-Control": "no-cache",
        "Referer": BASE_URL + "/",
    }
    warm = session.get(BASE_URL, headers=headers, timeout=TIMEOUT_SECONDS)
    warm.raise_for_status()
    print(f"NSE_HOME_STATUS {warm.status_code}")
    print(f"NSE_SECTOR_AUDIT_TARGETS {len(symbols)}")

    results = []
    for index, symbol in enumerate(symbols, start=1):
        url = (
            BASE_URL + "/api/NextApi/apiClient/GetQuoteApi"
            "?functionName=getSymbolData&marketType=N&series=EQ&symbol=" + quote_plus(symbol)
        )
        result = None
        for attempt in range(2):
            try:
                response = session.get(url, headers=headers, timeout=TIMEOUT_SECONDS)
                if response.status_code == 429 and attempt == 0:
                    print(f"NSE_HTTP_429_WAIT symbol={symbol} seconds={RETRY_429_SECONDS}")
                    time.sleep(RETRY_429_SECONDS)
                    continue
                response.raise_for_status()
                result = extract_classification(response.json(), symbol)
                result["http_status"] = response.status_code
                break
            except Exception as exc:
                result = {
                    "symbol": symbol,
                    "symbol_matched": False,
                    "verified": False,
                    "error": f"{type(exc).__name__}: {str(exc)[:220]}",
                }
                break
        if result is None:
            result = {"symbol": symbol, "symbol_matched": False, "verified": False,
                      "error": "NSE request did not complete after one retry"}
        results.append(result)
        print("NSE_SECTOR_AUDIT " + json.dumps(result, ensure_ascii=False))
        if index < len(symbols):
            time.sleep(PAUSE_SECONDS)

    verified = [row for row in results if row.get("verified")]
    matched = [row for row in results if row.get("symbol_matched")]
    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "source": "NSE India GetQuoteApi secInfo",
        "eligible_generated_at": eligible.get("generated_at"),
        "requested_count": len(symbols),
        "symbol_matched_count": len(matched),
        "four_level_verified_count": len(verified),
        "failed_or_incomplete_count": len(results) - len(verified),
        "results": results,
        "note": "Audit artifact only. No production mapping, F&O master, or dashboard file is changed.",
    }
    OUTPUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("NSE_SECTOR_AUDIT_SUMMARY " + json.dumps({
        key: payload[key] for key in (
            "requested_count", "symbol_matched_count",
            "four_level_verified_count", "failed_or_incomplete_count",
        )
    }))


if __name__ == "__main__":
    main()
