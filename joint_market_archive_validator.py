#!/usr/bin/env python3
"""Read-only reconciliation of four TRINETRA index archives against exchange files."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, json, math, time
from pathlib import Path
from nse_index_close_archive import fetch_official_index_snapshot, parse_index_snapshot_csv
from nse_index_futures_archive import fetch_official_bhavcopy as fetch_nse_futures, parse_udiff_zip
from bse_sensex_close_archive import fetch_sensex_history, parse_sensex_history_csv
from bse_sensex_futures_archive import fetch_bhavcopy as fetch_bse_futures, parse_bse_udiff_csv

ARCHIVES = {
    "nse_spot": Path("nse_index_close_archive.json"),
    "nse_futures": Path("nse_index_futures_archive.json"),
    "bse_spot": Path("bse_sensex_close_archive.json"),
    "bse_futures": Path("bse_sensex_futures_archive.json"),
}
EXPECTED_SOURCES = {
    "nse_spot": "NSE official Daily Snapshot (ind_close_all)",
    "nse_futures": "NSE official F&O UDiFF Common Bhavcopy Final · IDF",
    "bse_spot": "BSE official SENSEX historical index archive",
    "bse_futures": "BSE official F&O UDiFF Common Bhavcopy · SENSEX IDF",
}
NSE_SPOT_ALIASES = {
    "NIFTY50": ("NIFTY50", "NIFTY 50"),
    "NIFTYBANK": ("NIFTYBANK", "NIFTY BANK"),
}
NSE_FUTURES_SYMBOLS = {"NIFTY", "BANKNIFTY"}
TOLERANCE = 1e-6

def load_archive(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("records"), list):
        raise ValueError(f"invalid archive structure: {path}")
    return data

def index_records(data):
    result = {}
    for row in data["records"]:
        day = str(row.get("date") or "")
        if day:
            if day in result:
                raise ValueError(f"duplicate archive date {day}")
            result[day] = row
    return result

def choose_audit_dates(archives, sessions):
    dates = set()
    for data in archives.values():
        dates.update(index_records(data))
    return sorted(dates)[-sessions:]

def numeric_equal(left, right):
    try:
        return math.isclose(float(left), float(right), rel_tol=0.0, abs_tol=TOLERANCE)
    except (TypeError, ValueError, OverflowError):
        return False

def normalize(value):
    return "".join(ch for ch in str(value).upper() if ch.isalnum())

def compare_spot_values(archived, official, required_names):
    normalized = {normalize(k): v for k, v in official.items()}
    checks = []
    for label, aliases in required_names.items():
        value = next((normalized.get(normalize(name)) for name in aliases
                      if normalized.get(normalize(name)) is not None), None)
        old = archived.get(label)
        checks.append({"field": label, "archived": old, "official": value,
                       "status": "PASS" if value is not None and numeric_equal(old, value) else "FAIL"})
    return checks

def contract_map(rows, symbols):
    result = {}
    for row in rows:
        symbol = str(row.get("symbol") or "").upper()
        if symbol not in symbols:
            continue
        key = (symbol, str(row.get("expiry") or ""))
        if key in result:
            raise ValueError(f"duplicate contract: {key}")
        result[key] = row
    return result

def compare_contracts(archived_rows, official_rows, symbols):
    old, new = contract_map(archived_rows, symbols), contract_map(official_rows, symbols)
    checks = []
    for symbol in sorted(symbols):
        oe = sorted(exp for sym, exp in old if sym == symbol)
        ne = sorted(exp for sym, exp in new if sym == symbol)
        checks.append({"field": f"{symbol}.expiry_set", "archived": oe, "official": ne,
                       "status": "PASS" if oe == ne and bool(ne) else "FAIL"})
        if oe and ne:
            checks.append({"field": f"{symbol}.front_expiry", "archived": oe[0], "official": ne[0],
                           "status": "PASS" if oe[0] == ne[0] else "FAIL"})
    for key in sorted(set(old) | set(new)):
        a, b = old.get(key), new.get(key)
        for field in ("open_interest", "change_in_oi", "close"):
            av, bv = (a.get(field) if a else None), (b.get(field) if b else None)
            checks.append({"field": f"{key[0]}.{key[1]}.{field}", "archived": av, "official": bv,
                           "status": "PASS" if a is not None and b is not None and numeric_equal(av, bv) else "FAIL"})
    return checks

def add_result(report, source, day, status, checks=None, detail=None, sha_match=None):
    item = {"source": source, "date": day, "status": status, "checks": checks or []}
    if detail:
        item["detail"] = str(detail)[:240]
    if sha_match is not None:
        item["raw_sha256_match"] = bool(sha_match)
    report["results"].append(item)

def run_audit(sessions=22, pause_seconds=1.0):
    archives = {name: load_archive(path) for name, path in ARCHIVES.items()}
    rows = {name: index_records(data) for name, data in archives.items()}
    dates = choose_audit_dates(archives, sessions)
    if not dates:
        raise ValueError("no archive dates available")
    report = {
        "schema_version": 1,
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "mode": "read_only_official_reconciliation",
        "requested_sessions": sessions,
        "audit_dates": dates,
        "source_requests": {"nse_spot": 0, "nse_futures": 0, "bse_spot": 0, "bse_futures": 0},
        "metadata_checks": [], "results": [],
        "limitations": [
            "BSE SENSEX history request specifies strIndex=SENSEX, but its CSV contains Date/Close only and no row-level index identifier.",
            "BSE SENSEX spot archive stores one SHA-256 for the complete downloaded range, not one hash per session.",
            "Raw SHA-256 differences are reported separately and do not alone constitute numeric mismatches."
        ]
    }
    for name, data in archives.items():
        source_ok = (data.get("source") == EXPECTED_SOURCES[name] if name in ("nse_spot", "bse_spot") else
                      all(r.get("source") == EXPECTED_SOURCES[name] for r in rows[name].values()))
        top_research = data.get("research_only", True) is True
        top_ineligible = data.get("score_eligible", False) is False
        record_flags = all(x.get("research_only") is True and x.get("score_eligible") is False for x in rows[name].values())
        report["metadata_checks"].append({
            "source": name, "status": "PASS" if source_ok and top_research and top_ineligible and record_flags else "FAIL",
            "source_label_ok": source_ok, "research_only": top_research,
            "score_eligible_false": top_ineligible, "record_flags_ok": record_flags
        })

    bse_prices, bse_error = None, None
    try:
        bse_data = archives["bse_spot"]
        start = str(bse_data.get("requested_from") or dates[0])
        end = str(bse_data.get("requested_to") or dates[-1])
        payload, _ = fetch_sensex_history(start, end)
        report["source_requests"]["bse_spot"] += 1
        bse_prices = parse_sensex_history_csv(payload, start, end)
        report["bse_spot_raw_sha256_match"] = hashlib.sha256(payload).hexdigest() == bse_data.get("sha256")
    except Exception as exc:
        report["source_requests"]["bse_spot"] += 1
        bse_error = f"{type(exc).__name__}: {exc}"

    for day in dates:
        a = rows["nse_spot"].get(day)
        if a is None:
            add_result(report, "nse_spot", day, "FAIL", detail="archive record missing")
        else:
            try:
                payload, _ = fetch_official_index_snapshot(dt.date.fromisoformat(day))
                report["source_requests"]["nse_spot"] += 1
                official = parse_index_snapshot_csv(payload, day)
                old_norm = {normalize(k): v for k, v in (a.get("indices") or {}).items()}
                selected = {}
                for label, aliases in NSE_SPOT_ALIASES.items():
                    selected[label] = next((old_norm.get(normalize(x)) for x in aliases if old_norm.get(normalize(x)) is not None), None)
                checks = compare_spot_values(selected, official, NSE_SPOT_ALIASES)
                sha = hashlib.sha256(payload).hexdigest() == a.get("sha256")
                add_result(report, "nse_spot", day, "PASS" if all(x["status"] == "PASS" for x in checks) else "FAIL", checks, sha_match=sha)
            except Exception as exc:
                add_result(report, "nse_spot", day, "SOURCE UNAVAILABLE", detail=f"{type(exc).__name__}: {exc}")

        a = rows["nse_futures"].get(day)
        if a is None:
            add_result(report, "nse_futures", day, "FAIL", detail="archive record missing")
        else:
            try:
                payload, _ = fetch_nse_futures(dt.date.fromisoformat(day))
                report["source_requests"]["nse_futures"] += 1
                official = parse_udiff_zip(payload, day)
                checks = compare_contracts(a.get("contracts") or [], official, NSE_FUTURES_SYMBOLS)
                sha = hashlib.sha256(payload).hexdigest() == a.get("sha256")
                add_result(report, "nse_futures", day, "PASS" if checks and all(x["status"] == "PASS" for x in checks) else "FAIL", checks, sha_match=sha)
            except Exception as exc:
                add_result(report, "nse_futures", day, "SOURCE UNAVAILABLE", detail=f"{type(exc).__name__}: {exc}")

        a = rows["bse_spot"].get(day)
        if a is None:
            add_result(report, "bse_spot", day, "FAIL", detail="archive record missing")
        elif bse_error:
            add_result(report, "bse_spot", day, "SOURCE UNAVAILABLE", detail=bse_error)
        else:
            value = bse_prices.get(day)
            checks = [{"field": "SENSEX.close", "archived": a.get("close"), "official": value,
                       "status": "PASS" if value is not None and numeric_equal(a.get("close"), value) else "FAIL"}]
            add_result(report, "bse_spot", day, "PASS" if checks[0]["status"] == "PASS" else "FAIL", checks)

        a = rows["bse_futures"].get(day)
        if a is None:
            add_result(report, "bse_futures", day, "FAIL", detail="archive record missing")
        else:
            try:
                payload, _ = fetch_bse_futures(dt.date.fromisoformat(day))
                report["source_requests"]["bse_futures"] += 1
                official = parse_bse_udiff_csv(payload, day)
                checks = compare_contracts(a.get("contracts") or [], official, {"SENSEX"})
                sha = hashlib.sha256(payload).hexdigest() == a.get("sha256")
                add_result(report, "bse_futures", day, "PASS" if checks and all(x["status"] == "PASS" for x in checks) else "FAIL", checks, sha_match=sha)
            except Exception as exc:
                add_result(report, "bse_futures", day, "SOURCE UNAVAILABLE", detail=f"{type(exc).__name__}: {exc}")
        if pause_seconds:
            time.sleep(pause_seconds)

    statuses = [x["status"] for x in report["results"]]
    meta_fail = sum(x["status"] == "FAIL" for x in report["metadata_checks"])
    report["summary"] = {
        "pass": statuses.count("PASS"),
        "fail": statuses.count("FAIL") + meta_fail,
        "source_unavailable": statuses.count("SOURCE UNAVAILABLE"),
        "metadata_failures": meta_fail,
        "overall_status": "FAIL" if "FAIL" in statuses or meta_fail else (
            "SOURCE UNAVAILABLE" if "SOURCE UNAVAILABLE" in statuses else "PASS")
    }
    return report

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sessions", type=int, default=22, help="latest archive dates (1-22)")
    parser.add_argument("--pause-seconds", type=float, default=1.0)
    parser.add_argument("--report", default="joint_market_archive_validation_report.json")
    args = parser.parse_args()
    if not 1 <= args.sessions <= 22:
        parser.error("--sessions must be between 1 and 22")
    if not 0 <= args.pause_seconds <= 30:
        parser.error("--pause-seconds must be between 0 and 30")
    try:
        report = run_audit(args.sessions, args.pause_seconds)
    except Exception as exc:
        report = {"schema_version": 1, "mode": "read_only_official_reconciliation",
                  "summary": {"overall_status": "FAIL", "fatal_error": f"{type(exc).__name__}: {exc}"},
                  "results": []}
    Path(args.report).write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(report.get("summary", {}), ensure_ascii=False, sort_keys=True))
    return 0 if report.get("summary", {}).get("overall_status") == "PASS" else 1

if __name__ == "__main__":
    raise SystemExit(main())
