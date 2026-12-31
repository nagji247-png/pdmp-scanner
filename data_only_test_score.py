"""Research-only data-only TEST score gate.

Only six market-data component names are accepted. NEWS, Google Trends,
Search, headlines and sentiment are never score inputs. No default weights
are invented and no component is eligible without explicit validation.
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

# Equal base weights approved for the six market-data categories. The score
# gate renormalizes only across components that independently pass validation.
DATA_ONLY_WEIGHTS = {name: 1.0 for name in DATA_ONLY_COMPONENTS}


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
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def _positive_integer(value):
    if isinstance(value, bool):
        return None
    number = _finite_number(value)
    if number is None or number < 1 or not number.is_integer():
        return None
    return int(number)


def build_data_only_test_score(
    components,
    weights,
    scan_date,
    minimum_observations=60,
    max_age_days=3,
):
    """Build a weighted score from validated market-data components only.

    Every included component must have an exact ISO source date, explicit
    VALIDATED status, a positive caller-supplied weight, an integer observation
    count meeting the threshold, and a finite score in -10..+10.
    """
    supplied = components if isinstance(components, dict) else {}
    configured = weights if isinstance(weights, dict) else {}
    scanned = _valid_iso_date(scan_date)
    min_obs = _positive_integer(minimum_observations)
    max_age = _finite_number(max_age_days)
    if scanned is None:
        reason = "scan_date must be an exact YYYY-MM-DD date"
    elif min_obs is None:
        reason = "minimum_observations must be a positive integer"
    elif max_age is None or max_age < 0 or not max_age.is_integer():
        reason = "max_age_days must be a non-negative integer"
    else:
        reason = None
    if reason:
        return {
            "status": "unavailable",
            "score": None,
            "reason": reason,
            "included_components": [],
            "normalized_weights_pct": {},
            "withheld_components": list(DATA_ONLY_COMPONENTS),
        }

    eligible = {}
    withheld = {}
    for name in DATA_ONLY_COMPONENTS:
        item = supplied.get(name)
        weight = _finite_number(configured.get(name))
        why = None
        if not isinstance(item, dict):
            why = "component data missing"
        elif item.get("eligible") is not True or item.get("validation_status") != "VALIDATED":
            why = "component has not passed explicit validation"
        elif weight is None or weight <= 0:
            why = "positive configured weight missing"
        else:
            score = _finite_number(item.get("score"))
            observations = _positive_integer(item.get("observations"))
            source = item.get("source")
            source_date = _valid_iso_date(item.get("source_date"))
            if score is None or not -10.0 <= score <= 10.0:
                why = "score missing or outside -10..+10"
            elif observations is None or observations < min_obs:
                why = "observations must be an integer meeting the minimum"
            elif not isinstance(source, str) or not source.strip():
                why = "source missing"
            elif source_date is None:
                why = "source_date must be an exact YYYY-MM-DD date"
            else:
                age = (scanned - source_date).days
                if age < 0 or age > int(max_age):
                    why = "source date is future-dated or stale"
                else:
                    eligible[name] = {
                        "score": score,
                        "weight": weight,
                        "source": source.strip(),
                        "source_date": source_date.isoformat(),
                        "observations": observations,
                    }
        if why:
            withheld[name] = why

    # Both option features share one archive. Prefer the explicitly requested
    # ATM CE/PE feature when it is available; retain EOD OI only as a fallback.
    if "atm_ce_pe" in eligible and "eod_option_oi" in eligible:
        eligible.pop("eod_option_oi")
        withheld["eod_option_oi"] = (
            "overlap guard: ATM CE/PE is the selected option-chain feature; "
            "EOD option OI is retained as a diagnostic, not a second contribution"
        )

    # Scale weights before summing so very large but finite caller-supplied
    # weights cannot overflow the denominator or corrupt normalization.
    max_weight = max((row["weight"] for row in eligible.values()), default=0.0)
    scaled_weights = {
        name: row["weight"] / max_weight
        for name, row in eligible.items()
    } if max_weight > 0 else {}
    scaled_total = sum(scaled_weights.values())
    if scaled_total <= 0:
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
        name: round(scaled_weights[name] * 100.0 / scaled_total, 2)
        for name in eligible
    }
    score = sum(
        row["score"] * scaled_weights[name]
        for name, row in eligible.items()
    ) / scaled_total
    raw_weight_total = sum(row["weight"] for row in eligible.values())
    return {
        "status": "available",
        "score": round(max(-10.0, min(10.0, score)), 2),
        "included_components": list(eligible),
        "normalized_weights_pct": normalized,
        "withheld_components": withheld,
        "component_evidence": eligible,
        "weight_total": round(raw_weight_total, 4) if isfinite(raw_weight_total) else None,
        "minimum_observations": min_obs,
        "scan_date": scanned.isoformat(),
    }


def build_exploratory_data_only_score(components, weights, scan_date, max_age_days=3):
    """Research-only score from current usable data; never claims validation."""
    supplied = components if isinstance(components, dict) else {}
    configured = weights if isinstance(weights, dict) else {}
    scanned = _valid_iso_date(scan_date)
    max_age = _finite_number(max_age_days)
    if scanned is None or max_age is None or max_age < 0 or not max_age.is_integer():
        return {"status": "unavailable", "score": None, "research_only": True,
                "validation_status": "NOT_VALIDATED", "included_components": [],
                "normalized_weights_pct": {}, "withheld_components": list(DATA_ONLY_COMPONENTS)}
    included, withheld = {}, {}
    for name in DATA_ONLY_COMPONENTS:
        item = supplied.get(name)
        why = None
        if not isinstance(item, dict):
            why = "component data missing"
        else:
            value = _finite_number(item.get("score"))
            observations = _positive_integer(item.get("observations"))
            source, source_date = item.get("source"), _valid_iso_date(item.get("source_date"))
            weight = _finite_number(configured.get(name))
            if value is None or not -10.0 <= value <= 10.0: why = "score missing or outside -10..+10"
            elif observations is None: why = "at least one usable observation is required"
            elif not isinstance(source, str) or not source.strip(): why = "source missing"
            elif source_date is None: why = "exact source date missing"
            elif (scanned - source_date).days < 0 or (scanned - source_date).days > int(max_age): why = "source date is future-dated or stale"
            elif weight is None or weight <= 0: why = "positive research weight missing"
            else:
                included[name] = {"score": value, "weight": weight, "source": source.strip(),
                                  "source_date": source_date.isoformat(), "observations": observations,
                                  "validation_status": "NOT_VALIDATED",
                                  "scope": item.get("scope"),
                                  "display_only": item.get("display_only") is True,
                                  "method": item.get("method")}
        if why: withheld[name] = why
    # Prefer ATM CE/PE over EOD OI when both are available from the same
    # option-chain archive. This keeps one, not two, option-derived inputs.
    if "atm_ce_pe" in included and "eod_option_oi" in included:
        included.pop("eod_option_oi")
        withheld["eod_option_oi"] = (
            "overlap guard: ATM CE/PE selected; shared archive is not counted twice"
        )
    max_weight = max((row["weight"] for row in included.values()), default=0.0)
    scaled = {name: row["weight"] / max_weight for name, row in included.items()} if max_weight else {}
    total = sum(scaled.values())
    if total <= 0:
        return {"status": "no_usable_data", "score": None, "research_only": True,
                "validation_status": "NOT_VALIDATED", "included_components": [],
                "normalized_weights_pct": {}, "withheld_components": withheld}
    normalized = {name: round(value * 100.0 / total, 2) for name, value in scaled.items()}
    value = sum(included[name]["score"] * scaled[name] for name in included) / total
    return {"status": "exploratory", "score": round(max(-10.0, min(10.0, value)), 2),
            "research_only": True, "validation_status": "NOT_VALIDATED",
            "label": "EXPLORATORY · UNVALIDATED · EDUCATIONAL ONLY",
            "included_components": list(included), "normalized_weights_pct": normalized,
            "component_evidence": included, "withheld_components": withheld,
            "scan_date": scanned.isoformat(), "adaptive_weights_applied": False}
