"""Exploratory directional scores for NSE index option and futures diagnostics.

These scores are research-only, point-in-time features. They are not production
PDMP components and are not considered validated until the prospective
next-session holdout gate passes.
"""
from __future__ import annotations

from datetime import date


def _day(value):
    try:
        parsed = date.fromisoformat(str(value)[:10])
    except (TypeError, ValueError):
        return None
    return parsed


def _finite(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if number != number or abs(number) == float("inf"):
        return None
    return number


def build_atm_ce_pe_research_component(diagnostic):
    """Build a bounded CE/PE positioning score from classified OI quantities.

    Bullish: CE long build-up/short covering + PE short build-up/long unwinding.
    Bearish: CE short build-up/long unwinding + PE long build-up/short covering.
    Score = 10 * (bullish OI quantity - bearish OI quantity) / total quantity.
    """
    if not isinstance(diagnostic, dict) or diagnostic.get("available") is not True:
        return None
    categories = diagnostic.get("categories")
    if not isinstance(categories, dict):
        return None

    def qty(category, side):
        row = categories.get(category)
        if not isinstance(row, dict):
            return None
        value = _finite(row.get(f"{side.lower()}_oi_quantity"))
        return value if value is not None and value >= 0 else None

    required = (
        ("long_build_up", "ce"), ("short_covering", "ce"),
        ("short_build_up", "pe"), ("long_unwinding", "pe"),
        ("short_build_up", "ce"), ("long_unwinding", "ce"),
        ("long_build_up", "pe"), ("short_covering", "pe"),
    )
    values = {(category, side): qty(category, side) for category, side in required}
    if any(value is None for value in values.values()):
        return None
    bullish = sum(values[key] for key in required[:4])
    bearish = sum(values[key] for key in required[4:])
    total = bullish + bearish
    classified = diagnostic.get("classified_contracts")
    source_date = _day(diagnostic.get("source_date"))
    if (total <= 0 or isinstance(classified, bool)
            or not isinstance(classified, int) or classified <= 0 or source_date is None):
        return None
    score = max(-10.0, min(10.0, 10.0 * (bullish - bearish) / total))
    return {
        "score": round(score, 2),
        "source": diagnostic.get("source") or "NSE F&O UDiFF EOD option-chain archive",
        "source_date": source_date.isoformat(),
        "observations": classified,
        "available": True,
        "validation_status": "VALIDATION_PENDING",
        "scope": "index-specific CE/PE option build-up; exploratory only",
        "method": "10 × (bullish classified CE/PE OI quantity − bearish classified CE/PE OI quantity) ÷ total classified OI quantity",
        "bullish_oi_quantity": int(bullish),
        "bearish_oi_quantity": int(bearish),
        "matched_contracts": diagnostic.get("matched_contracts"),
        "classified_contracts": classified,
        "display_only": False,
    }


def build_index_futures_research_component(
    archive, symbol, scan_date, max_age_days=3, expected_source_date=None
):
    """Score the nearest exact expiry common to the latest two NSE IDF snapshots.

    The sign follows the futures price change. Magnitude is the matched
    contract's OI percentage change, capped at 10 score points. Expiries are
    never rolled or mixed within the comparison.
    """
    unavailable = {
        "available": False,
        "source": "NSE official F&O UDiFF Common Bhavcopy Final · IDF",
        "scope": "symbol-specific nearest common expiry; exploratory only",
        "validation_status": "VALIDATION_PENDING",
        "display_only": False,
    }
    scanned = _day(scan_date)
    age_limit = _finite(max_age_days)
    records = archive.get("records") if isinstance(archive, dict) else None
    if scanned is None or age_limit is None or age_limit < 0 or not age_limit.is_integer() or not isinstance(records, list):
        return {**unavailable, "reason": "scan date, age limit or IDF archive invalid"}
    ordered = []
    for record in records:
        if not isinstance(record, dict):
            continue
        day = _day(record.get("date"))
        if day is None or day > scanned:
            continue
        contracts = record.get("contracts")
        if not isinstance(contracts, list):
            continue
        rows = [row for row in contracts if isinstance(row, dict)
                and str(row.get("symbol") or "").upper() == str(symbol).upper()
                and str(row.get("instrument_type") or "").upper() == "IDF"]
        if rows:
            ordered.append((day, record, rows))
    ordered.sort(key=lambda item: item[0])
    if len(ordered) < 2:
        return {**unavailable, "reason": "दो तुलनीय NSE IDF सत्र उपलब्ध नहीं"}
    previous_day, previous_record, previous_rows = ordered[-2]
    current_day, current_record, current_rows = ordered[-1]
    if expected_source_date is not None:
        expected = _day(expected_source_date)
        if expected is None or current_day != expected:
            return {**unavailable, "source_date": current_day.isoformat(),
                    "expected_source_date": str(expected_source_date),
                    "reason": "नवीनतम NSE IDF archive अपेक्षित EOD सत्र से मेल नहीं खाता"}
    if (scanned - current_day).days > int(age_limit):
        return {**unavailable, "source_date": current_day.isoformat(),
                "reason": "NSE IDF archive पुराना है"}
    old = {}
    new = {}
    for row in previous_rows:
        expiry = _day(row.get("expiry"))
        if expiry and expiry >= current_day:
            old[expiry.isoformat()] = row
    for row in current_rows:
        expiry = _day(row.get("expiry"))
        if expiry and expiry >= current_day:
            new[expiry.isoformat()] = row
    common = sorted(set(old) & set(new))
    if not common:
        return {**unavailable, "source_date": current_day.isoformat(),
                "reason": "दोनों सत्रों में समान expiry वाला IDF contract नहीं मिला"}
    expiry = common[0]
    before, after = old[expiry], new[expiry]
    previous_oi = _finite(before.get("open_interest"))
    current_oi = _finite(after.get("open_interest"))
    previous_close = _finite(before.get("close"))
    current_close = _finite(after.get("close"))
    if (previous_oi is None or previous_oi <= 0 or current_oi is None or current_oi < 0
            or previous_close is None or previous_close <= 0
            or current_close is None or current_close <= 0):
        return {**unavailable, "source_date": current_day.isoformat(),
                "expiry": expiry, "reason": "exact expiry के OI/close fields invalid"}
    oi_change = current_oi - previous_oi
    price_change = current_close - previous_close
    magnitude = min(10.0, abs(oi_change) / previous_oi * 100.0)
    score = 0.0 if price_change == 0 or oi_change == 0 else (magnitude if price_change > 0 else -magnitude)
    if price_change > 0 and oi_change > 0:
        regime = "LONG_BUILD_UP"
    elif price_change < 0 and oi_change > 0:
        regime = "SHORT_BUILD_UP"
    elif price_change > 0 and oi_change < 0:
        regime = "SHORT_COVERING"
    elif price_change < 0 and oi_change < 0:
        regime = "LONG_UNWINDING"
    else:
        regime = "UNCHANGED"
    return {
        **unavailable,
        "available": True,
        "score": round(max(-10.0, min(10.0, score)), 2),
        "source_date": current_day.isoformat(),
        "previous_source_date": previous_day.isoformat(),
        "observations": 1,
        "matched_contracts": 1,
        "expiry": expiry,
        "regime": regime,
        "price_change": round(price_change, 6),
        "oi_change": int(oi_change),
        "oi_change_pct": round(oi_change / previous_oi * 100.0, 4),
        "method": "sign of exact-expiry futures close change × absolute OI percentage change; capped at ±10",
        "reason": None,
    }
