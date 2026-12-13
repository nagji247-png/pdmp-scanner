"""Early TRINETRA stock-universe filters based on official NSE data.

Market-cap exclusions require a current NSE PR MCAP value. Liquidity is
measured as positive-volume sessions in the latest 45 validated NSE CM
Bhavcopy sessions. Until 45 sessions are available, liquidity is pending and
is never guessed.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

MARKET_CAP_FLOOR_RUPEES = 1_000 * 10_000_000
ACTIVITY_WINDOW_SESSIONS = 45
MIN_ACTIVE_SESSIONS = 20


def load_nse_activity_archive(path="nse_cm_bhavcopy_archive.json"):
    target = Path(path)
    if not target.exists():
        return {"records": []}
    try:
        archive = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cannot read NSE activity archive safely: {exc}") from exc
    if not isinstance(archive, dict) or not isinstance(archive.get("records"), list):
        raise RuntimeError("NSE activity archive has an invalid structure")
    return archive


def _validated_window(archive, window=ACTIVITY_WINDOW_SESSIONS):
    records = archive.get("records", []) if isinstance(archive, dict) else []
    by_date = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        day = str(record.get("date") or "")
        try:
            dt.date.fromisoformat(day)
        except ValueError:
            continue
        rows = record.get("equity_rows")
        if isinstance(rows, list) and rows:
            by_date[day] = record
    dates = sorted(by_date)[-window:]
    return dates, {day: by_date[day] for day in dates}


def build_stock_universe_filter(
    companies, archive, market_cap_as_of=None, market_cap_permitted_symbols=None
):
    """Return eligible symbols and an auditable summary; never infer missing data."""
    if not isinstance(companies, list):
        raise ValueError("companies must be a list")
    dates, sessions = _validated_window(archive)
    activity_ready = len(dates) == ACTIVITY_WINDOW_SESSIONS
    active_days = {}
    if activity_ready:
        for day in dates:
            active_symbols_today = set()
            for row in sessions[day]["equity_rows"]:
                if not isinstance(row, dict):
                    continue
                symbol = str(row.get("symbol") or "").strip().upper()
                series = str(row.get("series") or "EQ").strip().upper()
                if series not in ("EQ", "BE", "BZ"):
                    continue
                try:
                    volume = float(row.get("volume") or 0)
                except (TypeError, ValueError, OverflowError):
                    continue
                if symbol and volume > 0:
                    active_symbols_today.add(symbol)
            for symbol in active_symbols_today:
                active_days[symbol] = active_days.get(symbol, 0) + 1

    eligible = []
    excluded_cap = []
    excluded_activity = []
    cap_unknown = []
    cap_permitted = sorted({
        str(symbol).strip().upper()
        for symbol in (market_cap_permitted_symbols or [])
        if str(symbol).strip()
    })
    cap_permitted_set = set(cap_permitted)
    activity_unknown = []
    for company in companies:
        if not isinstance(company, dict) or not company.get("symbol"):
            continue
        symbol = str(company["symbol"]).strip().upper()
        # NSE PERMITTED securities are tracked separately and must never leak
        # into the main NSE LISTED eligible universe.
        if symbol in cap_permitted_set:
            continue
        fundamentals = company.get("fundamentals")
        fundamentals = fundamentals if isinstance(fundamentals, dict) else {}
        cap = fundamentals.get("market_cap")
        source = str(fundamentals.get("market_cap_source") or "")
        cap_date = fundamentals.get("market_cap_as_of")
        official_current_cap = (
            isinstance(cap, (int, float))
            and cap > 0
            and source.startswith("NSE official PR MCAP report")
            and market_cap_as_of
            and cap_date == market_cap_as_of
        )
        if official_current_cap and cap < MARKET_CAP_FLOOR_RUPEES:
            excluded_cap.append(symbol)
            continue
        if not official_current_cap and symbol not in cap_permitted_set:
            cap_unknown.append(symbol)

        if activity_ready:
            count = active_days.get(symbol, 0)
            if count < MIN_ACTIVE_SESSIONS:
                excluded_activity.append({"symbol": symbol, "active_days": count})
                continue
        else:
            activity_unknown.append(symbol)
        eligible.append(symbol)

    return {
        "eligible_symbols": eligible,
        "permitted_symbols": cap_permitted,
        "summary": {
            "market_cap_floor_rupees": MARKET_CAP_FLOOR_RUPEES,
            "market_cap_floor_crore": 1000,
            "market_cap_source_required": "NSE official PR MCAP report",
            "market_cap_as_of": market_cap_as_of,
            "market_cap_filter_applied": bool(market_cap_as_of),
            "market_cap_unknown_count": len(cap_unknown),
            "market_cap_unknown_symbols": cap_unknown,
            "market_cap_permitted_count": len(cap_permitted),
            "market_cap_permitted_symbols": cap_permitted,
            "activity_window_sessions": ACTIVITY_WINDOW_SESSIONS,
            "minimum_active_sessions": MIN_ACTIVE_SESSIONS,
            "activity_window_dates": dates,
            "activity_filter_applied": activity_ready,
            "activity_pending_sessions": max(0, ACTIVITY_WINDOW_SESSIONS - len(dates)),
            "activity_unknown_count": len(activity_unknown),
            "excluded_market_cap_below_floor_count": len(excluded_cap),
            "excluded_market_cap_below_floor_symbols": excluded_cap,
            "excluded_low_activity_count": len(excluded_activity),
            "excluded_low_activity": excluded_activity,
            "eligible_count": len(eligible),
            "source_company_count": len(companies),
        },
    }


def write_eligible_universe(path, companies, filter_result, generated_at):
    """Write a compact dashboard payload containing only eligible companies."""
    allowed = set(filter_result["eligible_symbols"])
    selected = [
        company for company in companies
        if isinstance(company, dict)
        and str(company.get("symbol") or "").strip().upper() in allowed
    ]
    permitted = set(filter_result.get("permitted_symbols", []))
    permitted_companies = [
        company for company in companies
        if isinstance(company, dict)
        and str(company.get("symbol") or "").strip().upper() in permitted
    ]
    payload = {
        "generated_at": generated_at,
        "companies_count": len(selected),
        "source_companies_count": len(companies),
        "companies": selected,
        "permitted_companies_count": len(permitted_companies),
        "permitted_companies": permitted_companies,
        "stock_filter": filter_result["summary"],
    }
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False),
        encoding="utf-8",
    )
    temporary.replace(target)
    return payload
