"""Research-only data-only TEST score gate.

This module deliberately accepts only six market-data component names.
NEWS and Google Trends are not inputs to this scoring path. A component is
eligible only after an explicit validation pass, sufficient observations,
a dated source, and an explicit positive weight supplied by the caller.
No default weights are invented here.
"""
from datetime import date
from math import isfinite

DATA_ONLY_COMPONENTS = (
    "eod_option_oi",
    "atm_ce_pe",
    "client_ce_pe",
    "client_futures",
    "index_futures",
    "stock_basket",
)


def _finite_number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if isfinite(number) else None


def _valid_iso_date(value):
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None


def build_data_only_test_score(
    components,
    weights,
    scan_date,
    minimum_observations=60,
    max_age_days=3,
):
    """Build a weighted score from validated market-data components only.

    Each component must explicitly set eligible=True and
    validation_status='VALIDATED'. Its observation count must meet the
    minimum, and its source date must be fresh and not future-dated.
    Weights are caller-supplied; this function does not invent weight shares.
    """
    supplied = components if isinstance(components, dict) else {}
    configured = weights if isinstance(weights, dict) else {}
    scanned = _valid_iso_date(scan_date)
    if scanned is None:
        return {
            "status": "unavailable",
            "score": None,
            "reason": "scan_date must be a valid YYYY-MM-DD date",
            "included_components": [],
            "normalized_weights_pct": {},
            "withheld_components": list(DATA_ONLY_COMPONENTS),
        }

    eligible = {}
    withheld = {}
    for name in DATA_ONLY_COMPONENTS:
        item = supplied.get(name)
        weight = _finite_number(configured.get(name))
        reason = None
        if not isinstance(item, dict):
            reason = "component data missing"
        elif item.get("eligible") is not True or item.get("validation_status") != "VALIDATED":
            reason = "component has not passed explicit validation"
        elif weight is None or weight <= 0:
            reason = "positive configured weight missing"
        else:
            score = _finite_number(item.get("score"))
            observations = _finite_number(item.get("observations"))
            source = item.get("source")
            source_date = _valid_iso_date(item.get("source_date"))
            if score is None or not -10.0 <= score <= 10.0:
                reason = "score missing or outside -10..+10"
            elif observations is None or observations < minimum_observations:
                reason = "insufficient validated observations"
            elif not isinstance(source, str) or not source.strip():
                reason = "source missing"
            elif source_date is None:
                reason = "valid source_date missing"
            else:
                age = (scanned - source_date).days
                if age < 0 or age > max_age_days:
                    reason = "source date is future-dated or stale"
                else:
                    eligible[name] = {
                        "score": score,
                        "weight": weight,
                        "source": source.strip(),
                        "source_date": source_date.isoformat(),
                        "observations": int(observations),
                    }
        if reason:
            withheld[name] = reason

    total_weight = sum(row["weight"] for row in eligible.values())
    if total_weight <= 0:
        return {
            "status": "not_yet_eligible",
            "score": None,
            "reason": "no market-data component passed all eligibility gates",
            "included_components": [],
            "normalized_weights_pct": {},
            "withheld_components": withheld,
            "weight_total": 0.0,
        }

    normalized = {
        name: round(row["weight"] * 100.0 / total_weight, 2)
        for name, row in eligible.items()
    }
    score = sum(row["score"] * row["weight"] for row in eligible.values()) / total_weight
    return {
        "status": "available",
        "score": round(max(-10.0, min(10.0, score)), 2),
        "included_components": list(eligible),
        "normalized_weights_pct": normalized,
        "withheld_components": withheld,
        "component_evidence": eligible,
        "weight_total": round(total_weight, 4),
        "minimum_observations": int(minimum_observations),
        "scan_date": scanned.isoformat(),
    }
