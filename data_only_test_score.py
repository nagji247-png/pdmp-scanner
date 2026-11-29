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

    # NSE EOD option OI and ATM CE/PE are currently derived from the same
    # underlying option-chain archive. Until a non-overlapping feature split
    # is explicitly validated, never count both as independent score inputs.
    overlapping_pair = ("eod_option_oi", "atm_ce_pe")
    if all(name in eligible for name in overlapping_pair):
        for name in overlapping_pair:
            eligible.pop(name)
            withheld[name] = (
                "withheld with the other option-OI component: both currently "
                "derive from the same archive and independence is not validated"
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


def build_source_validated_progress_score(
    components,
    weights,
    scan_date,
    max_age_days=3,
):
    """Build an explicitly partial score from source-validated components only.

    This is a progress display, not predictive validation. It requires the
    upstream component's explicit eligible=True + VALIDATED decision, dated
    source evidence, a finite score, and at least one observation. The
    prospective 60-session next-session backtest remains a separate stricter
    gate for the final validated TEST score and adaptive weights.
    """
    supplied = components if isinstance(components, dict) else {}
    eligible = {}
    for name in DATA_ONLY_COMPONENTS:
        row = supplied.get(name)
        if not isinstance(row, dict):
            continue
        upstream_eligible = (
            row.get("upstream_eligible") is True
            if "upstream_eligible" in row else row.get("eligible") is True
        )
        upstream_status = (
            row.get("upstream_validation_status")
            if "upstream_validation_status" in row
            else row.get("validation_status")
        )
        if not upstream_eligible or upstream_status != "VALIDATED":
            continue
        eligible[name] = {
            "eligible": True,
            "validation_status": "VALIDATED",
            "score": row.get("score"),
            "source": row.get("source"),
            "source_date": row.get("source_date"),
            "observations": row.get("observations"),
        }
    result = build_data_only_test_score(
        eligible, weights, scan_date,
        minimum_observations=1,
        max_age_days=max_age_days,
    )
    result["score_type"] = "SOURCE_VALIDATED_PROGRESS_ONLY"
    result["predictive_backtest_required"] = True
    result["predictive_backtest_minimum_sessions"] = 60
    return result
