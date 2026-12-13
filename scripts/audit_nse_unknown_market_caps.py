#!/usr/bin/env python3
"""Read-only audit of current market_cap_unknown_symbols against NSE daily PR MCAP CSV."""
import csv, datetime as dt, io, json, pathlib, sys, time, zipfile
import requests

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "trinetra-data.json"
OUT = ROOT / "nse-435-market-cap-audit.json"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
    "Accept": "*/*", "Referer": "https://www.nseindia.com/"
}

def norm(row):
    return {"".join(ch.lower() for ch in str(k or "") if ch.isalnum()): v for k, v in row.items()}

def main():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    unknown = sorted(set(str(x).strip().upper() for x in data.get("stock_filter", {}).get("market_cap_unknown_symbols", []) if x))
    if not unknown:
        raise SystemExit("No market_cap_unknown_symbols found in trinetra-data.json")
    today = dt.datetime.now(dt.timezone.utc).date()
    session = requests.Session()
    session.headers.update(HEADERS)
    errors, report = [], None
    for offset in range(14):
        day = today - dt.timedelta(days=offset)
        if day.weekday() >= 5:
            continue
        d2, d4, mon = day.strftime("%d%m%y"), day.strftime("%d%m%Y"), day.strftime("%b").upper()
        urls = [
            f"https://nsearchives.nseindia.com/archives/equities/bhavcopy/pr/PR{d2}.zip",
            f"https://nsearchives.nseindia.com/content/historical/EQUITIES/{day.year}/{mon}/PR{d2}.zip",
        ]
        for url in urls:
            try:
                response = session.get(url, timeout=35)
                if response.status_code == 404:
                    continue
                response.raise_for_status()
                if not response.content.startswith(b"PK"):
                    errors.append(f"{url}: response is not ZIP")
                    continue
                with zipfile.ZipFile(io.BytesIO(response.content)) as zf:
                    names = zf.namelist()
                    member = next((n for n in names if n.rsplit("/", 1)[-1].lower() == f"mcap{d4}.csv"), None)
                    if not member:
                        errors.append(f"{url}: MCAP member absent; members={','.join(n.rsplit('/',1)[-1] for n in names[:20])}")
                        continue
                    raw = zf.read(member).decode("utf-8-sig", errors="replace")
                found = {s: [] for s in unknown}
                for row in csv.DictReader(io.StringIO(raw)):
                    r = norm(row)
                    sym = str(r.get("symbol") or "").strip().upper()
                    if sym in found:
                        found[sym].append({
                            "symbol": sym,
                            "series": str(r.get("series") or "").strip().upper(),
                            "category": str(r.get("category") or "").strip().upper(),
                            "security_name": r.get("securityname") or r.get("nameofcompany") or "",
                            "market_cap_rs": r.get("marketcaprs") or r.get("marketcapitalisationrs") or r.get("marketcapitalizationrs") or "",
                            "trade_date": r.get("tradedate") or ""
                        })
                report = {"report_date": day.isoformat(), "zip_url": url, "zip_member": member, "csv_rows": sum(1 for _ in csv.DictReader(io.StringIO(raw))), "unknown_symbols_count": len(unknown), "matches": found}
                break
            except Exception as exc:
                errors.append(f"{url}: {type(exc).__name__}: {str(exc)[:240]}")
        if report:
            break
        time.sleep(0.5)
    if not report:
        raise SystemExit("Could not retrieve a valid recent NSE MCAP report. Errors: " + " | ".join(errors[-8:]))
    buckets = {"EQ_LISTED": [], "OTHER_SERIES_LISTED": [], "PERMITTED": [], "OTHER_CATEGORY": [], "ABSENT": []}
    for sym, rows in report["matches"].items():
        if not rows:
            buckets["ABSENT"].append(sym)
            continue
        for row in rows:
            cat, series = row["category"], row["series"]
            if cat in ("LISTED", "L") and series == "EQ":
                bucket = "EQ_LISTED"
            elif cat in ("LISTED", "L"):
                bucket = "OTHER_SERIES_LISTED"
            elif cat in ("PERMITTED", "P"):
                bucket = "PERMITTED"
            else:
                bucket = "OTHER_CATEGORY"
            buckets[bucket].append(row)
    report["summary"] = {k: len(v) for k, v in buckets.items()}
    report["classified_rows"] = buckets
    report["fetch_errors"] = errors[-20:]
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"report_date": report["report_date"], "zip_member": report["zip_member"], "csv_rows": report["csv_rows"], "unknown_symbols_count": len(unknown), "summary": report["summary"], "report_file": str(OUT)}, ensure_ascii=False))
if __name__ == "__main__":
    main()
