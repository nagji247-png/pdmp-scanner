#!/usr/bin/env python3
"""Read-only TRINETRA master validation report; never changes production scores."""
from __future__ import annotations

import datetime as dt
import json
import os
import urllib.request

UTC = dt.timezone.utc
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))
REQUIRED = {
    "PDMP Scan": 45,
    "Verify Published Pages Data Freshness": 45,
}
OBSERVED = {
    "NSE CM Cash Bhavcopy EOD Archive": 36 * 60,
    "NSE Index Option OI EOD Archive": 36 * 60,
    "NSE Index Futures UDiFF EOD Archive": 36 * 60,
    "OI Research Validation": 7 * 24 * 60,
    "Stock Basket EOD Recovery": 36 * 60,
    "Refresh Daily Stock Buying Activity after OI Archive": 36 * 60,
    "Refresh FPI fortnightly sector tilt": 14 * 24 * 60,
    "Refresh independent sector analysis": 7 * 24 * 60,
    "Official Index Constituent Roster Refresh": 8 * 24 * 60,
    "Build TRINETRA company data": 36 * 60,
    "MCX EOD Bhavcopy Archive": 36 * 60,
}

def parse_time(value: str) -> dt.datetime:
    parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)

def age_minutes(value: str, now: dt.datetime) -> float:
    return (now.astimezone(UTC) - parse_time(value)).total_seconds() / 60

def latest_runs_by_name(runs: list[dict]) -> dict:
    result = {}
    for run in runs:
        name = run.get("name")
        if not name:
            continue
        stamp = run.get("created_at") or ""
        if name not in result or stamp > (result[name].get("created_at") or ""):
            result[name] = run
    return result


SNAPSHOT_FILES = {
    "daily_stock_buying_activity.json": {"date_path": ("as_of",), "list_path": ("rows",), "min_rows": 0, "max_age_days": 4},
    "fpi-sector-data.json": {"date_path": ("history", 0, "end_date"), "list_path": ("history",), "min_rows": 1, "max_age_days": 35},
    "sector-analysis.json": {"date_path": ("expected_market_date",), "list_path": ("companies",), "min_rows": 5, "max_age_days": 7},
    "index_constituent_rosters.json": {"date_path": ("captured_at",), "rosters": {"NIFTY": 50, "BANKNIFTY": 14, "SENSEX": 30}, "max_age_days": 14},
    "mcx_bhavcopy_archive.json": {"date_path": ("records", -1, "date"), "list_path": ("records",), "min_rows": 1, "max_age_days": 3},
}

def _nested_value(payload: dict, path: tuple):
    value = payload
    for part in path:
        if isinstance(part, int):
            if not isinstance(value, list):
                return None
            # Support negative indexes such as -1, but treat an empty list
            # as missing data instead of raising IndexError.
            if not value or (part >= 0 and len(value) <= part) or (part < 0 and len(value) < abs(part)):
                return None
            value = value[part]
        else:
            if not isinstance(value, dict):
                return None
            value = value.get(part)
    return value

def latest_completed_nse_session(now: dt.datetime, calendar: dict | None) -> dt.date | None:
    """Return the latest completed NSE equity session using the checked-in holiday calendar."""
    if not isinstance(calendar, dict):
        return None
    holidays = {
        str(item.get("date")) for item in calendar.get("holidays", [])
        if isinstance(item, dict) and item.get("date")
    }
    special = calendar.get("special_sessions") or {}
    local_now = now.astimezone(IST)
    local_date = local_now.date()
    # Once the regular NSE cash session is complete, today's EOD is the
    # expected source date; before close, require the previous completed session.
    candidate = local_date if local_now.time().replace(tzinfo=None) >= dt.time(15, 45) else local_date - dt.timedelta(days=1)
    # Walk back across weekends and official holidays; special sessions count as sessions.
    for _ in range(15):
        key = candidate.isoformat()
        if candidate.weekday() < 5 and (key not in holidays or key in special):
            return candidate
        candidate -= dt.timedelta(days=1)
    return None


def validate_snapshot_files(files: dict, now: dt.datetime | None = None) -> dict:
    """Validate actual committed JSON payloads, not merely the workflow run timestamps."""
    now = now or dt.datetime.now(UTC)
    result = {}
    for filename, spec in SNAPSHOT_FILES.items():
        payload = files.get(filename)
        status, reason, record_date, age_days, row_count = "MISSING", "file_missing_or_unreadable", None, None, None
        valid_rows = None
        if isinstance(payload, dict):
            if "rosters" in spec:
                rosters = payload.get("rosters")
                row_count = sum(len(v.get("members", [])) for v in rosters.values() if isinstance(v, dict)) if isinstance(rosters, dict) else 0
                bad = []
                if isinstance(rosters, dict):
                    for key, expected in spec["rosters"].items():
                        roster = rosters.get(key)
                        members = roster.get("members") if isinstance(roster, dict) else None
                        if not isinstance(members, list) or len(members) != expected:
                            bad.append(key)
                else:
                    bad = list(spec["rosters"])
                stamp = _nested_value(payload, spec["date_path"])
                if stamp:
                    try:
                        record_date = parse_time(stamp).date()
                    except (TypeError, ValueError):
                        record_date = None
                reason = "roster_count_mismatch:" + ",".join(bad) if bad else "valid_roster_bundle"
                valid_shape = not bad and record_date is not None
            else:
                rows = _nested_value(payload, spec["list_path"])
                row_count = len(rows) if isinstance(rows, list) else 0
                stamp = _nested_value(payload, spec["date_path"])
                try:
                    record_date = dt.date.fromisoformat(str(stamp)[:10]) if stamp else None
                except ValueError:
                    record_date = None
                valid_shape = row_count >= spec["min_rows"] and record_date is not None
                valid_rows = row_count
                if filename == "fpi-sector-data.json":
                    sectors = _nested_value(payload, ("history", 0, "sectors"))
                    valid_rows = len(sectors) if isinstance(sectors, list) else 0
                    valid_shape = valid_shape and valid_rows >= 18
                elif filename == "sector-analysis.json":
                    companies = rows if isinstance(rows, list) else []
                    valid_rows = sum(1 for item in companies
                                     if isinstance(item, dict) and item.get("ok") is True
                                     and item.get("date") == str(stamp)[:10])
                    valid_shape = valid_shape and valid_rows == row_count
                elif filename == "daily_stock_buying_activity.json":
                    universe = payload.get("universe") or {}
                    coverage = payload.get("coverage_counts") or {}
                    diagnostics = payload.get("strong_diagnostics") or {}
                    valid_shape = (
                        record_date is not None
                        and int(universe.get("nse_eq_symbols_scanned") or 0) > 0
                        and int(coverage.get("cash_quote_valid_symbols") or 0) > 0
                        and diagnostics.get("current_fo_record_date") == str(stamp)[:10]
                    )
                    valid_rows = int(universe.get("nse_eq_symbols_scanned") or 0)
                elif filename == "mcx_bhavcopy_archive.json":
                    latest_record = _nested_value(payload, ("records", -1))
                    valid_shape = valid_shape and isinstance(latest_record, dict) and int(latest_record.get("contract_count") or 0) > 0
                reason = "valid_payload" if valid_shape else "date_or_record_coverage_incomplete"
            if valid_shape and record_date:
                age_days = (now.astimezone(UTC).date() - record_date).days
                if age_days < 0:
                    status, reason = "INVALID", "future_source_date"
                elif age_days <= spec["max_age_days"]:
                    status, reason = "FRESH", "source_date_and_structure_valid"
                else:
                    status, reason = "STALE", "source_date_exceeds_limit"
                if filename == "daily_stock_buying_activity.json":
                    expected_session = latest_completed_nse_session(
                        now, files.get("exchange_calendar.json")
                    )
                    if expected_session is None:
                        status, reason = "INCOMPLETE", "nse_exchange_calendar_missing_or_invalid"
                    elif record_date < expected_session:
                        status, reason = "STALE", "source_date_behind_latest_completed_nse_session"
            elif not valid_shape:
                status = "INCOMPLETE"
        result[filename] = {
            "status": status, "reason": reason,
            "source_date": record_date.isoformat() if record_date else None,
            "age_days": age_days, "max_age_days": spec["max_age_days"],
            "row_count": row_count,
            "valid_row_count": valid_rows if valid_rows is not None else row_count,
        }
    return result

def fetch_main_snapshot_files(repo: str, token: str) -> dict:
    """Fetch small, schema-known production snapshots from main; large files are phased separately."""
    files = {}
    for filename in SNAPSHOT_FILES:
        try:
            files[filename] = github_get(f"https://raw.githubusercontent.com/{repo}/main/{filename}", token)
        except Exception as exc:
            files[filename] = None
            print(f"Snapshot read failed for {filename}: {type(exc).__name__}")
    try:
        files["exchange_calendar.json"] = github_get(
            f"https://raw.githubusercontent.com/{repo}/main/exchange_calendar.json", token
        )
    except Exception as exc:
        files["exchange_calendar.json"] = None
        print(f"NSE exchange calendar read failed: {type(exc).__name__}")
    return files


def validate_google_trends(data: dict, now: dt.datetime | None = None) -> dict:
    """Check the actual Google Trends reading embedded in the published data.json."""
    now = now or dt.datetime.now(UTC)
    trends = data.get("trends") if isinstance(data, dict) else None
    if not isinstance(trends, dict):
        return {"status": "MISSING", "reason": "trends_object_missing", "source_date": None}
    stamp = trends.get("as_of")
    scores = ("bull_score_pct", "bear_score_pct", "neutral_score_pct")
    terms = trends.get("crowd_terms")
    if not trends.get("ok") or trends.get("stale"):
        return {"status": "STALE" if trends.get("stale") else "INCOMPLETE",
                "reason": trends.get("error") or "trends_not_successful",
                "source_date": stamp}
    if not stamp or not all(trends.get(key) is not None for key in scores):
        return {"status": "INCOMPLETE", "reason": "missing_timestamp_or_sentiment_scores",
                "source_date": stamp}
    if not isinstance(terms, list) or not terms:
        return {"status": "INCOMPLETE", "reason": "crowd_terms_missing",
                "source_date": stamp}
    try:
        age = age_minutes(stamp, now)
    except (TypeError, ValueError):
        return {"status": "INVALID", "reason": "invalid_trends_timestamp",
                "source_date": stamp}
    if age < -5:
        status, reason = "INVALID", "future_trends_timestamp"
    elif age > 150:
        status, reason = "STALE", "google_trends_reading_exceeds_150_minutes"
    else:
        status, reason = "FRESH", "successful_timestamped_trends_reading"
    return {"status": status, "reason": reason, "source_date": stamp,
            "age_minutes": round(age, 1), "max_age_minutes": 150,
            "crowd_term_count": len(terms)}

def validate_external_watchdog_heartbeat(runs: list[dict], now: dt.datetime, in_market_window: bool) -> dict:
    """Validate successful Cloudflare-triggered relay runs, separate from GitHub cron."""
    limit = 15 if in_market_window else 40
    minimum = 8 if in_market_window else 2
    max_gap = 10 if in_market_window else 40
    cutoff = now.astimezone(UTC) - dt.timedelta(minutes=60)
    current = [
        item for item in runs
        if item.get("event") == "repository_dispatch"
        and item.get("created_at")
        and parse_time(item["created_at"]) <= now.astimezone(UTC)
    ]
    latest = max(current, key=lambda item: item.get("created_at") or "", default=None)
    successful = [
        item for item in current
        if item.get("status") == "completed"
        and item.get("conclusion") == "success"
        and cutoff <= parse_time(item["created_at"]) <= now.astimezone(UTC)
    ]
    stamps = sorted(parse_time(item["created_at"]) for item in successful)
    gaps = [(right - left).total_seconds() / 60 for left, right in zip(stamps, stamps[1:])]
    largest_gap = max(gaps) if gaps else None
    age = age_minutes(latest["created_at"], now) if latest else None
    latest_ok = bool(
        latest
        and latest.get("status") == "completed"
        and latest.get("conclusion") == "success"
        and age is not None
        and 0 <= age <= limit
    )
    cadence_ok = (
        len(successful) >= minimum
        and largest_gap is not None
        and largest_gap <= max_gap
    )
    passed = latest_ok and cadence_ok
    status = "HEALTHY" if passed else (
        "MISSING" if latest is None else
        "FAILED" if latest.get("conclusion") == "failure" else
        "STALE" if age is None or age > limit else "INCOMPLETE"
    )
    return {
        "status": status,
        "event": latest.get("event") if latest else None,
        "age_minutes": round(age, 1) if age is not None else None,
        "max_age_minutes": limit,
        "successful_heartbeats_last_60m": len(successful),
        "minimum_successful_heartbeats_last_60m": minimum,
        "max_interval_gap_minutes": round(largest_gap, 1) if largest_gap is not None else None,
        "max_allowed_interval_gap_minutes": max_gap,
        "cadence_passed": cadence_ok,
        "required": True,
        "passed": passed,
        "url": latest.get("html_url") if latest else None,
    }


def build_score_component_progress(data: dict) -> dict:
    """Separate source-data availability from the prospective validation gate."""
    labels = {"eod_option_oi": "EOD Option OI", "atm_ce_pe": "ATM CE/PE",
              "client_ce_pe": "CLIENT CE/PE", "client_futures": "CLIENT Futures",
              "index_futures": "Index Futures", "stock_basket": "Stock Basket"}
    instruments = data.get("instruments") if isinstance(data.get("instruments"), dict) else {}
    indices = {}
    for index in ("NIFTY", "BANKNIFTY", "SENSEX"):
        breakdown = (instruments.get(index) or {}).get("component_breakdown") or {}
        experimental = breakdown.get("experimental_combined_final") or {}
        exploratory = experimental.get("exploratory_score") or {}
        evidence = exploratory.get("component_evidence") or {}
        withheld = exploratory.get("withheld_components") or {}
        validation = breakdown.get("data_only_weight_validation") or {}
        validation_rows = validation.get("components") or {}
        rows = {}
        for key, label in labels.items():
            item = evidence.get(key) if isinstance(evidence.get(key), dict) else {}
            score = item.get("score")
            available = isinstance(score, (int, float)) and not isinstance(score, bool) and -10 <= score <= 10
            gate = validation_rows.get(key) or {}
            rows[key] = {
                "label": label, "data_status": "AVAILABLE" if available else "MISSING_OR_INVALID",
                "score": score if available else None, "source_date": item.get("source_date"),
                "source": item.get("source"),
                "validation_status": gate.get("status") or item.get("validation_status") or "NOT_REPORTED",
                "sample_sessions": gate.get("sample_sessions", 0),
                "minimum_sessions": validation.get("minimum_sessions", 60),
                "reason": gate.get("reason") or withheld.get(key) or "उपयुक्त source score उपलब्ध नहीं; upstream evidence की जाँच आवश्यक।",
            }
        indices[index] = {
            "available_count": sum(row["data_status"] == "AVAILABLE" for row in rows.values()),
            "applicable_count": len(labels),
            "validation_pending_count": sum(row["validation_status"] != "VALIDATED" for row in rows.values()),
            "exploratory_score": exploratory.get("score"),
            "exploratory_status": exploratory.get("validation_status") or exploratory.get("status"),
            "components": rows,
        }
    return {"scope": "TEST ONLY · diagnostic progress; does not authorize score promotion", "indices": indices}

def build_report(data: dict, runs: list[dict], now: dt.datetime | None = None, cloudflare: dict | None = None, watchdog_runs: list[dict] | None = None, snapshot_files: dict | None = None, external_watchdog_runs: list[dict] | None = None) -> dict:
    now = now or dt.datetime.now(UTC)
    latest = latest_runs_by_name(runs)
    updated = data.get("updated")
    data_age = age_minutes(updated, now) if updated else None
    checks = {}
    blockers = []
    for name, limit in REQUIRED.items():
        run = latest.get(name)
        age = age_minutes(run["created_at"], now) if run and run.get("created_at") else None
        passed = bool(run and run.get("status") == "completed"
                      and run.get("conclusion") == "success"
                      and age is not None and 0 <= age <= limit)
        checks[name] = {
            "status": run.get("status") if run else "missing",
            "conclusion": run.get("conclusion") if run else None,
            "age_minutes": round(age, 1) if age is not None else None,
            "max_age_minutes": limit,
            "passed": passed,
            "url": run.get("html_url") if run else None,
        }
        if not passed:
            blockers.append(name)

    for name, limit in OBSERVED.items():
        run = latest.get(name)
        age = age_minutes(run["created_at"], now) if run and run.get("created_at") else None
        checks[name] = {
            "status": run.get("status") if run else "missing",
            "conclusion": run.get("conclusion") if run else None,
            "age_minutes": round(age, 1) if age is not None else None,
            "max_age_minutes": limit,
            "within_window": bool(run and age is not None and 0 <= age <= limit),
            "url": run.get("html_url") if run else None,
        }

    data_fresh = data_age is not None and 0 <= data_age <= 45
    if not data_fresh:
        blockers.append("data.json freshness")
    trends_check = validate_google_trends(data, now)
    # Pass the published same-day slot ledger to guarded recovery. Without this
    # evidence, the recovery selector cannot distinguish missed, stale, and fresh slots.
    trends_payload = data.get("trends") if isinstance(data.get("trends"), dict) else {}
    trends_check["daily_slots"] = trends_payload.get("daily_slots")
    if trends_check["status"] != "FRESH":
        blockers.append("Google Trends source data")

    # Verify the watchdog heartbeat every weekday, even while published
    # data is fresh. This detects a silently inactive schedule before
    # stale data makes a recovery necessary.
    local_now = now.astimezone(IST)
    weekday = local_now.weekday() < 5
    in_market_watch_window = (
        local_now.time().replace(tzinfo=None) >= dt.time(8, 30)
        and local_now.time().replace(tzinfo=None) <= dt.time(16, 55)
    )
    watchdog_required = weekday
    watchdog_limit = 15 if in_market_watch_window else 40
    # Prefer the workflow-specific Actions endpoint. The repository-wide
    # first 100 runs can be crowded out by frequent unrelated workflows.
    watchdog_source_runs = watchdog_runs if watchdog_runs is not None else runs
    # Heartbeat age/status must come from the latest cron-triggered run;
    # a recent manual dispatch must never mask a stale or failed schedule.
    scheduled_watchdog_history = [
        item for item in watchdog_source_runs
        if (watchdog_runs is not None or item.get("name") == "PDMP Scan Watchdog")
        and item.get("event") == "schedule"
        and item.get("created_at")
        and parse_time(item["created_at"]) <= now.astimezone(UTC)
    ]
    watchdog_run = max(
        scheduled_watchdog_history,
        key=lambda item: item.get("created_at") or "",
        default=None,
    )
    # One recent run does not prove the scheduled watchdog is recurring.
    watchdog_window_minutes = 60
    watchdog_min_runs = 8 if in_market_watch_window else 2
    watchdog_cutoff = now.astimezone(UTC) - dt.timedelta(minutes=watchdog_window_minutes)
    scheduled_watchdog_runs = [
        item for item in watchdog_source_runs
        if (watchdog_runs is not None or item.get("name") == "PDMP Scan Watchdog")
        and item.get("event") == "schedule"
        and item.get("created_at")
        and watchdog_cutoff <= parse_time(item["created_at"]) <= now.astimezone(UTC)
        and item.get("status") == "completed"
        and item.get("conclusion") == "success"
    ]
    scheduled_watchdog_times = sorted(
        parse_time(item["created_at"]) for item in scheduled_watchdog_runs
    )
    watchdog_interval_gaps = [
        (right - left).total_seconds() / 60
        for left, right in zip(scheduled_watchdog_times, scheduled_watchdog_times[1:])
    ]
    max_watchdog_interval_gap = max(watchdog_interval_gaps) if watchdog_interval_gaps else None
    max_allowed_watchdog_gap = 10 if in_market_watch_window else 40
    watchdog_cadence_passed = (
        len(scheduled_watchdog_runs) >= watchdog_min_runs
        and max_watchdog_interval_gap is not None
        and max_watchdog_interval_gap <= max_allowed_watchdog_gap
    )
    watchdog_age = (
        age_minutes(watchdog_run["created_at"], now)
        if watchdog_run and watchdog_run.get("created_at") else None
    )
    internal_watchdog_passed = (
        not watchdog_required
        or bool(
            watchdog_run
            and watchdog_run.get("status") == "completed"
            and watchdog_run.get("conclusion") == "success"
            and watchdog_age is not None
            and 0 <= watchdog_age <= watchdog_limit
            and watchdog_cadence_passed
        )
    )
    external_watchdog_check = None
    external_watchdog_passed = False
    if external_watchdog_runs is not None:
        external_watchdog_check = validate_external_watchdog_heartbeat(
            external_watchdog_runs, now, in_market_watch_window
        )
        external_watchdog_passed = external_watchdog_check["passed"]
        checks["External Watchdog Heartbeat"] = external_watchdog_check
    # Either the original GitHub schedule or the independent Cloudflare
    # heartbeat must be healthy. A healthy external heartbeat can therefore
    # cover a missed GitHub cron without treating manual runs as cron evidence.
    watchdog_passed = not watchdog_required or internal_watchdog_passed or external_watchdog_passed
    checks["PDMP Scan Watchdog"] = {
        "status": watchdog_run.get("status") if watchdog_run else "missing",
        "conclusion": watchdog_run.get("conclusion") if watchdog_run else None,
        "age_minutes": round(watchdog_age, 1) if watchdog_age is not None else None,
        "max_age_minutes": watchdog_limit,
        "scheduled_successes_last_60m": len(scheduled_watchdog_runs),
        "minimum_scheduled_successes_last_60m": watchdog_min_runs,
        "cadence_window_minutes": watchdog_window_minutes,
        "max_interval_gap_minutes": round(max_watchdog_interval_gap, 1) if max_watchdog_interval_gap is not None else None,
        "max_allowed_interval_gap_minutes": max_allowed_watchdog_gap,
        "cadence_passed": watchdog_cadence_passed if watchdog_required else None,
        "required": watchdog_required,
        "passed": watchdog_passed,
        "internal_schedule_passed": internal_watchdog_passed,
        "external_fallback_passed": external_watchdog_passed if external_watchdog_runs is not None else None,
        "url": watchdog_run.get("html_url") if watchdog_run else None,
    }
    if watchdog_required and not watchdog_passed:
        blockers.append("PDMP Scan Watchdog")

    # Snapshot checks are enforced in production runs. Unit callers may omit
    # snapshot_files to test the workflow gates independently.
    snapshot_checks = validate_snapshot_files(snapshot_files or {}, now)
    # Trends is a first-class recoverable source, not merely a report blocker.
    snapshot_checks["google_trends"] = trends_check
    if snapshot_files is not None:
        for filename, result in snapshot_checks.items():
            if result["status"] != "FRESH":
                blockers.append(f"source snapshot: {filename} ({result['status']})")

    ready = not blockers
    cloudflare = cloudflare or {"status": "NOT_CONFIGURED", "kv": "NOT_CHECKED", "blocks_score": False}
    return {
        "generated_at": now.astimezone(UTC).isoformat(),
        "generated_at_ist": now.astimezone(IST).isoformat(),
        "overall": "READY_FOR_REVIEW" if ready else "BLOCKED",
        "pipeline_checks_passed": ready,
        "score_update_allowed": False,
        "production_score_changed": False,
        "data_json": {
            "updated": updated,
            "age_minutes": round(data_age, 1) if data_age is not None else None,
            "max_age_minutes": 45,
            "fresh": data_fresh,
        },
        "checks": checks,
        "snapshot_file_checks": snapshot_checks,
        "google_trends": {**trends_check, "daily_slots": (data.get("trends").get("daily_slots") if isinstance(data.get("trends"), dict) else None)},
        "score_component_progress": build_score_component_progress(data),
        "cloudflare": cloudflare,
        "blockers": blockers,
        "policy": "Read-only audit only. READY_FOR_REVIEW means freshness gates passed; it is not permission to update scores. This controller never fabricates data, changes component weights, or writes production scores.",
    }

def github_get(url: str, token: str) -> dict:
    request = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "trinetra-auto-validation-controller",
    })
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))

def fetch_main_data(repo: str, token: str) -> dict:
    """Read the current main-branch snapshot, never the PR checkout's stale copy."""
    url = f"https://raw.githubusercontent.com/{repo}/main/data.json"
    return github_get(url, token)

def check_cloudflare_health(url: str | None) -> dict:
    if not url:
        return {"status": "NOT_CONFIGURED", "kv": "NOT_CHECKED", "blocks_score": False}
    request = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "Cache-Control": "no-cache",
        "User-Agent": "trinetra-auto-validation-controller",
    })
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            if response.status != 200:
                return {"status": "FAILED", "http_status": response.status, "kv": "UNKNOWN", "blocks_score": False}
            payload = json.loads(response.read().decode("utf-8"))
        worker_ok = payload.get("status") == "ok"
        kv_ok = payload.get("kv") == "ok"
        return {
            "status": "HEALTHY" if worker_ok and kv_ok else "FAILED",
            "http_status": 200,
            "kv": "HEALTHY" if kv_ok else "FAILED_OR_UNVERIFIED",
            "blocks_score": False,
        }
    except Exception as exc:
        return {"status": "FAILED", "error": f"{type(exc).__name__}: {str(exc)[:160]}", "kv": "UNKNOWN", "blocks_score": False}

def main() -> None:
    repo = os.environ["GITHUB_REPOSITORY"]
    token = os.environ["GH_TOKEN"]
    # PR validation checks current production data, not the PR branch snapshot.
    data = fetch_main_data(repo, token)
    payload = github_get(f"https://api.github.com/repos/{repo}/actions/runs?branch=main&per_page=100", token)
    # Query Watchdog runs independently so unrelated high-volume workflows
    # cannot evict scheduled heartbeat records from the repository-wide page.
    watchdog_payload = github_get(
        f"https://api.github.com/repos/{repo}/actions/workflows/scan-watchdog.yml/runs?branch=main&per_page=100",
        token,
    )
    try:
        external_watchdog_payload = github_get(
            f"https://api.github.com/repos/{repo}/actions/workflows/external-watchdog-heartbeat.yml/runs?branch=main&per_page=100",
            token,
        )
        external_watchdog_runs = external_watchdog_payload.get("workflow_runs", [])
    except Exception as exc:
        # Before this feature is merged, the workflow file is absent from main.
        # Keep PR validation report generation alive; the heartbeat gate remains
        # BLOCKED until the external relay is actually deployed and producing runs.
        print(f"External Watchdog history unavailable: {type(exc).__name__}")
        external_watchdog_runs = []
    cloudflare = check_cloudflare_health(os.environ.get("CLOUDFLARE_HEALTH_URL"))
    report = build_report(
        data,
        payload.get("workflow_runs", []),
        cloudflare=cloudflare,
        watchdog_runs=watchdog_payload.get("workflow_runs", []),
        snapshot_files=fetch_main_snapshot_files(repo, token),
        external_watchdog_runs=external_watchdog_runs,
    )
    with open("auto_validation_report.json", "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["overall"] != "READY_FOR_REVIEW":
        print("Validation is BLOCKED; existing published score is left untouched.")
    else:
        print("Freshness gates passed; score update remains disabled in this read-only controller.")

if __name__ == "__main__":
    main()
