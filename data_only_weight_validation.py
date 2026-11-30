"""Prospective per-component validation and guarded adaptive weights.

Reads only committed EOD snapshots from market_signal_history.json. A component
is promoted only after at least 60 completed next-session observations, enough
signals in both directions, >=55% direct-direction accuracy, and a 95% Wilson
lower bound above 50%. Otherwise its validation remains pending and its base
weight stays equal. No provider calls and no production score mutation.
"""
from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path

from data_only_test_score import DATA_ONLY_COMPONENTS, DATA_ONLY_WEIGHTS
from stock_basket_freshness import load_exchange_calendar, is_exchange_session

INDEX_ASSETS = ("NIFTY", "SENSEX", "BANKNIFTY")
MIN_SESSIONS = 60
MIN_PER_SIDE = 15
MIN_HIT_RATE_PCT = 55.0
MIN_WILSON_LOWER_PCT = 50.0
SCORE_THRESHOLD = 1.0
MAX_WEIGHT_MULTIPLIER = 1.5
# Research-only weights begin adapting before the full validation gate closes.
MIN_PROGRESSIVE_SESSIONS = 10
MIN_PROGRESSIVE_PER_SIDE = 3
MIN_PROGRESSIVE_MULTIPLIER = 0.80
MAX_PROGRESSIVE_MULTIPLIER = 1.20


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _iso_day(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def _snapshot_is_eod(record, market_day):
    raw = record.get("captured_at_ist")
    if not isinstance(raw, str):
        return False
    try:
        stamp = datetime.fromisoformat(raw)
    except ValueError:
        return False
    if stamp.date() != market_day:
        return False
    return stamp.hour * 60 + stamp.minute >= 15 * 60 + 30


def wilson_lower_bound(successes, trials):
    if (isinstance(successes, bool) or isinstance(trials, bool)
            or not isinstance(successes, int) or not isinstance(trials, int)
            or trials <= 0 or successes < 0 or successes > trials):
        return None
    z = 1.959963984540054
    p = successes / trials
    z2 = z * z
    denominator = 1.0 + z2 / trials
    center = p + z2 / (2.0 * trials)
    margin = z * math.sqrt(p * (1.0 - p) / trials + z2 / (4.0 * trials * trials))
    return max(0.0, (center - margin) / denominator * 100.0)


def _asset_row(record, asset):
    return (record.get("indices") or {}).get(asset)


def _close_day(value):
    """Parse index close dates from both ISO and NSE-style DD/MM/YYYY fields."""
    day = _iso_day(value)
    if day is not None:
        return day
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.strptime(value, "%d/%m/%Y").date()
    except ValueError:
        return None
    return parsed if parsed.strftime("%d/%m/%Y") == value else None


def _basket_diagnostic(row):
    breakdown = row.get("component_breakdown") if isinstance(row, dict) else None
    diagnostic = breakdown.get("stock_basket_diagnostic") if isinstance(breakdown, dict) else None
    if not isinstance(diagnostic, dict):
        return None
    try:
        expected = int(diagnostic.get("expected"))
        matched = int(diagnostic.get("matched"))
        coverage = float(diagnostic.get("coverage_pct"))
    except (TypeError, ValueError, OverflowError):
        return None
    details = diagnostic.get("constituents")
    if (
        diagnostic.get("status") != "complete_diagnostic"
        or expected <= 0 or matched != expected
        or not isinstance(details, list) or len(details) != expected
        or not math.isfinite(coverage) or abs(coverage - 100.0) > 0.01
    ):
        return None
    returns = {}
    for item in details:
        if not isinstance(item, dict):
            return None
        symbol = str(item.get("symbol") or item.get("instrument_id") or "").strip().upper()
        change = _number(item.get("change_pct"))
        if not symbol or symbol in returns or change is None:
            return None
        returns[symbol] = change
    return returns if len(returns) == expected else None


def _next_session_returns(records, calendar):
    closes = {asset: [] for asset in INDEX_ASSETS}
    basket_rows = {asset: [] for asset in INDEX_ASSETS}
    for record in records:
        market_day = _iso_day(record.get("date"))
        if market_day is None:
            continue
        for asset in INDEX_ASSETS:
            row = _asset_row(record, asset)
            if not isinstance(row, dict):
                continue
            close = _number(row.get("close"))
            close_day = _close_day(row.get("close_as_of"))
            if (row.get("close_valid") is True and close is not None and close > 0
                    and close_day == market_day):
                closes[asset].append((market_day, close))
            diagnostic = _basket_diagnostic(row)
            breakdown = row.get("component_breakdown")
            basket = breakdown.get("stock_basket_diagnostic") if isinstance(breakdown, dict) else None
            if diagnostic is not None and isinstance(basket, dict) and _iso_day(
                basket.get("source_date")
            ) == market_day:
                basket_rows[asset].append((market_day, diagnostic))

    result = {}
    if not isinstance(calendar, dict):
        return result

    def is_immediately_next_session(signal_day, target_day):
        if calendar.get("calendar_year") != signal_day.year:
            return False
        expected_day = signal_day
        for _ in range(10):
            expected_day = date.fromordinal(expected_day.toordinal() + 1)
            if is_exchange_session(expected_day, calendar):
                return target_day == expected_day
        return False

    for asset, rows in closes.items():
        rows.sort(key=lambda item: item[0])
        for index in range(len(rows) - 1):
            signal_day, base = rows[index]
            target_day, target = rows[index + 1]
            if is_immediately_next_session(signal_day, target_day) and base > 0:
                result[(asset, signal_day)] = (target / base - 1.0) * 100.0

    # Score Stock Basket against next-session constituent cash returns, not
    # against the broad index close used by the other five components.
    for asset, rows in basket_rows.items():
        rows.sort(key=lambda item: item[0])
        for index in range(len(rows) - 1):
            signal_day, signal_constituents = rows[index]
            target_day, target_constituents = rows[index + 1]
            if not is_immediately_next_session(signal_day, target_day):
                continue
            if set(signal_constituents) != set(target_constituents) or not target_constituents:
                continue
            result[("stock_basket", asset, signal_day)] = (
                sum(target_constituents.values()) / len(target_constituents)
            )
    return result


def _component_sample(record, component_name):
    market_day = _iso_day(record.get("date"))
    if market_day is None or not _snapshot_is_eod(record, market_day):
        return None
    scores = []
    sources = []
    source_days = []
    for asset in INDEX_ASSETS:
        row = _asset_row(record, asset)
        breakdown = row.get("component_breakdown") if isinstance(row, dict) else None
        components = (
            breakdown.get("experimental_combined_components")
            if isinstance(breakdown, dict) else None
        )
        component = components.get(component_name) if isinstance(components, dict) else None
        if not isinstance(component, dict):
            continue
        score = _number(component.get("score"))
        source = component.get("source")
        source_day = _iso_day(component.get("source_date"))
        if (score is None or not -10.0 <= score <= 10.0
                or not isinstance(source, str) or not source.strip()
                or source_day is None or source_day > market_day
                or (market_day - source_day).days > 3):
            continue
        if abs(score) < SCORE_THRESHOLD:
            continue
        scores.append(score)
        sources.append(source.strip())
        source_days.append(source_day)
    if len(scores) < 2:
        return None
    return {
        "score": sum(scores) / len(scores),
        "source_count": len(set(sources)),
        "source_date": max(source_days).isoformat(),
    }


def _evaluate_component(records, next_returns, component_name):
    samples = []
    for record in records:
        market_day = _iso_day(record.get("date"))
        if market_day is None:
            continue
        signal = _component_sample(record, component_name)
        if signal is None:
            continue
        if component_name == "stock_basket":
            outcomes = [
                next_returns[("stock_basket", asset, market_day)]
                for asset in INDEX_ASSETS
                if ("stock_basket", asset, market_day) in next_returns
            ]
        else:
            outcomes = [
                next_returns[(asset, market_day)]
                for asset in INDEX_ASSETS
                if (asset, market_day) in next_returns
            ]
        if len(outcomes) < 2:
            continue
        actual_return = sum(outcomes) / len(outcomes)
        actual = 1 if actual_return > 0 else -1 if actual_return < 0 else 0
        forecast = 1 if signal["score"] > 0 else -1
        if actual == 0:
            continue
        samples.append({
            "date": market_day.isoformat(),
            "score": round(signal["score"], 4),
            "forecast": "BULLISH" if forecast > 0 else "BEARISH",
            "actual": "BULLISH" if actual > 0 else "BEARISH",
            "return_pct": round(actual_return, 6),
            "correct": forecast == actual,
        })

    bullish = sum(row["forecast"] == "BULLISH" for row in samples)
    bearish = sum(row["forecast"] == "BEARISH" for row in samples)
    hits = sum(row["correct"] for row in samples)
    count = len(samples)
    hit_rate = hits / count * 100.0 if count else None
    lower = wilson_lower_bound(hits, count)
    validated = (
        count >= MIN_SESSIONS
        and bullish >= MIN_PER_SIDE
        and bearish >= MIN_PER_SIDE
        and hit_rate is not None and hit_rate >= MIN_HIT_RATE_PCT
        and lower is not None and lower > MIN_WILSON_LOWER_PCT
    )
    multiplier = 1.0
    if validated:
        multiplier = min(
            MAX_WEIGHT_MULTIPLIER,
            1.0 + max(0.0, lower - MIN_WILSON_LOWER_PCT) / 30.0,
        )
    return {
        "status": "VALIDATED" if validated else "VALIDATION_PENDING",
        "sample_sessions": count,
        "bullish_sessions": bullish,
        "bearish_sessions": bearish,
        "hits": hits,
        "hit_rate_pct": round(hit_rate, 2) if hit_rate is not None else None,
        "wilson_95_lower_pct": round(lower, 2) if lower is not None else None,
        "weight_multiplier": round(multiplier, 4),
        "latest_sample_date": samples[-1]["date"] if samples else None,
        "reason": (
            "60+ prospective EOD next-session samples passed both-direction and Wilson confidence gates"
            if validated else
            "60 prospective samples, 15 signals per direction, >=55% accuracy and Wilson lower bound >50% are all required"
        ),
    }


def build_data_only_weight_validation(archive, as_of_date):
    as_of = _iso_day(as_of_date)
    records = archive.get("records") if isinstance(archive, dict) else None
    if as_of is None or not isinstance(records, list):
        return {
            "status": "equal_weight_fallback",
            "as_of_date": as_of_date if isinstance(as_of_date, str) else None,
            "weights": dict(DATA_ONLY_WEIGHTS),
            "components": {},
            "reason": "dated EOD archive unavailable; retain equal base weights",
        }

    ordered = sorted(
        [row for row in records if isinstance(row, dict)
         and _iso_day(row.get("date")) is not None
         and _iso_day(row.get("date")) <= as_of],
        key=lambda row: row["date"],
    )[-260:]
    exchange_calendar = load_exchange_calendar()
    next_returns = _next_session_returns(ordered, exchange_calendar)
    component_reports = {
        name: _evaluate_component(ordered, next_returns, name)
        for name in DATA_ONLY_COMPONENTS
    }
    # Strict weights remain unchanged until the complete 60-session gate passes.
    # Research weights adjust cautiously as prospective samples accumulate.
    weights = dict(DATA_ONLY_WEIGHTS)
    research_weights = dict(DATA_ONLY_WEIGHTS)
    for name, report in component_reports.items():
        if report["status"] == "VALIDATED":
            weights[name] = report["weight_multiplier"]
            research_weights[name] = report["weight_multiplier"]
            report["research_weight_multiplier"] = report["weight_multiplier"]
            report["research_weight_status"] = "60_SESSION_VALIDATED"
            continue
        count = int(report.get("sample_sessions") or 0)
        bullish = int(report.get("bullish_sessions") or 0)
        bearish = int(report.get("bearish_sessions") or 0)
        hit_rate = _number(report.get("hit_rate_pct"))
        multiplier = 1.0
        status = "BASE_WEIGHT_INSUFFICIENT_SAMPLES"
        if (count >= MIN_PROGRESSIVE_SESSIONS
                and bullish >= MIN_PROGRESSIVE_PER_SIDE
                and bearish >= MIN_PROGRESSIVE_PER_SIDE
                and hit_rate is not None):
            confidence = min(1.0, count / MIN_SESSIONS)
            multiplier = 1.0 + ((hit_rate - 50.0) / 50.0) * confidence
            multiplier = max(
                MIN_PROGRESSIVE_MULTIPLIER,
                min(MAX_PROGRESSIVE_MULTIPLIER, multiplier),
            )
            status = "PROGRESSIVE_RESEARCH_ONLY"
        multiplier = round(multiplier, 4)
        research_weights[name] = multiplier
        report["research_weight_multiplier"] = multiplier
        report["research_weight_status"] = status

    ready = any(row["status"] == "VALIDATED" for row in component_reports.values())
    progressive = any(
        row.get("research_weight_status") == "PROGRESSIVE_RESEARCH_ONLY"
        for row in component_reports.values()
    )
    return {
        "status": "adaptive_weights_ready" if ready else (
            "progressive_research_weights" if progressive else "equal_weight_fallback"
        ),
        "research_status": "progressive_research_weights" if progressive else (
            "validated_weights" if ready else "equal_base_weights"
        ),
        "research_weights": research_weights,
        "research_weight_multipliers": {
            name: report["research_weight_multiplier"]
            for name, report in component_reports.items()
        },
        "progressive_minimum_sessions": MIN_PROGRESSIVE_SESSIONS,
        "progressive_minimum_per_direction": MIN_PROGRESSIVE_PER_SIDE,
        "progressive_multiplier_range": [
            MIN_PROGRESSIVE_MULTIPLIER, MAX_PROGRESSIVE_MULTIPLIER
        ],
        "as_of_date": as_of.isoformat(),
        "window_sessions": len(ordered),
        "minimum_sessions": MIN_SESSIONS,
        "minimum_per_direction": MIN_PER_SIDE,
        "minimum_hit_rate_pct": MIN_HIT_RATE_PCT,
        "minimum_wilson_95_lower_pct_exclusive": MIN_WILSON_LOWER_PCT,
        "score_threshold": SCORE_THRESHOLD,
        "weights": weights,
        "components": component_reports,
        "method": "prospective EOD signal -> next available index-session close; direct directional accuracy; one market-wide sample per date",
        "news_google_trends_excluded": True,
        "production_score_modified": False,
    }


def load_data_only_weight_validation(path, as_of_date):
    try:
        archive = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        archive = {}
    return build_data_only_weight_validation(archive, as_of_date)


def apply_backtest_validation(component_rows, report):
    """Only promote a component when both its own evidence and backtest pass."""
    rows = component_rows if isinstance(component_rows, dict) else {}
    reports = report.get("components") if isinstance(report, dict) else {}
    for name in DATA_ONLY_COMPONENTS:
        row = rows.get(name)
        validation = reports.get(name) if isinstance(reports, dict) else None
        if not isinstance(row, dict) or not isinstance(validation, dict):
            continue
        if validation.get("status") != "VALIDATED":
            row["eligible"] = False
            if row.get("validation_status") != "VALIDATED":
                row["validation_status"] = "VALIDATION_PENDING"
            row["backtest_validation_status"] = validation.get("status", "VALIDATION_PENDING")
            continue
        # Backtest is necessary but not sufficient: keep the upstream evidence
        # gate, exact source/date, freshness, and minimum observation requirement.
        score = _number(row.get("score"))
        observations = _number(row.get("observations"))
        source = row.get("source")
        source_date = _iso_day(row.get("source_date"))
        upstream_status = row.get("upstream_validation_status")
        evidence_ok = (
            score is not None and -10.0 <= score <= 10.0
            and observations is not None and observations >= 60
            and observations.is_integer()
            and isinstance(source, str) and bool(source.strip())
            and source_date is not None
            and upstream_status not in ("FAILED", "REJECTED", "INVALID")
        )
        row["eligible"] = evidence_ok
        row["validation_status"] = "VALIDATED" if evidence_ok else "VALIDATION_PENDING"
        row["backtest_validation_status"] = "VALIDATED"
    return rows
