#!/usr/bin/env python3
"""Rate-limited, one-at-a-time recovery dispatch for validated production snapshots."""
from __future__ import annotations

import datetime as dt
import json
import os
import urllib.error
import urllib.request

UTC = dt.timezone.utc
COOLDOWN_MINUTES = 6 * 60
AUTO_RETRY_COOLDOWN_MINUTES = 10
TARGETS = {
    "daily_stock_buying_activity.json": {
        "workflow": "refresh-daily-stock-buying-activity.yml",
        "name": "Refresh Daily Stock Buying Activity after OI Archive",
    },
    "sector-analysis.json": {
        "workflow": "sector-analysis.yml",
        "name": "Refresh independent sector analysis",
    },
    "index_constituent_rosters.json": {
        "workflow": "index-constituent-roster-refresh.yml",
        "name": "Official Index Constituent Roster Refresh",
    },
    "mcx_bhavcopy_archive.json": {
        "workflow": "mcx-eod-archive.yml",
        "name": "MCX EOD Bhavcopy Archive",
    },
    "google_trends": {
        "workflow": "repository_dispatch:trends-slot-recovery",
        "name": "PDMP Scan Google Trends slot recovery",
    },
}
ACTIVE_STATUSES = {"queued", "in_progress", "waiting", "pending"}


def parse_time(value: str) -> dt.datetime:
    stamp = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC)


def choose_recovery_target(snapshot_checks: dict, run_history: dict,
                           now: dt.datetime | None = None) -> tuple[str | None, str]:
    """Select at most one eligible target; active runs and six-hour cooldowns are respected."""
    now = (now or dt.datetime.now(UTC)).astimezone(UTC)
    candidates = []
    for priority, (filename, target) in enumerate(TARGETS.items()):
        check = snapshot_checks.get(filename) or {}
        if check.get("status") not in {"MISSING", "INCOMPLETE", "STALE", "INVALID"}:
            continue
        history = run_history.get(filename) or []
        if any(item.get("status") in ACTIVE_STATUSES for item in history):
            continue
        # Human-triggered runs keep a longer safety cooldown. Scheduled/automatic
        # attempts use a 10-minute retry window so a failed or skipped source refresh cannot
        # suppress recovery for six hours while the published snapshot stays stale.
        manual_attempts = [
            item for item in history
            if item.get("event") == "workflow_dispatch" and item.get("created_at")
        ]
        automatic_attempts = [
            item for item in history
            if item.get("event") != "workflow_dispatch" and item.get("created_at")
        ]
        latest_manual = max(
            (parse_time(item["created_at"]) for item in manual_attempts), default=None
        )
        latest_automatic = max(
            (parse_time(item["created_at"]) for item in automatic_attempts), default=None
        )
        if latest_manual and (now - latest_manual).total_seconds() < COOLDOWN_MINUTES * 60:
            continue
        if latest_automatic and (
            now - latest_automatic
        ).total_seconds() < AUTO_RETRY_COOLDOWN_MINUTES * 60:
            continue
        latest_attempt = max(
            (stamp for stamp in (latest_manual, latest_automatic) if stamp is not None),
            default=None,
        )
        candidates.append((latest_attempt or dt.datetime.min.replace(tzinfo=UTC),
                           priority, filename, target["workflow"]))
    if not candidates:
        return None, "no eligible target: all snapshots fresh, active, or inside cooldown"
    _, _, filename, workflow = min(candidates, key=lambda item: (item[0], item[1]))
    return workflow, filename


def github_request(url: str, token: str, method: str = "GET", body: dict | None = None):
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + token,
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "trinetra-auto-validation-recovery",
    }
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise RuntimeError(f"GitHub API {exc.code}: {detail}") from exc


def run_recovery(repo: str, token: str, report: dict) -> dict:
    snapshots = report.get("snapshot_file_checks") or {}
    histories = {}
    for filename, target in TARGETS.items():
        workflow_file = (
            "scan.yml" if target["workflow"] == "repository_dispatch:trends-slot-recovery"
            else target["workflow"]
        )
        url = (f"https://api.github.com/repos/{repo}/actions/workflows/"
               f"{workflow_file}/runs?branch=main&per_page=30")
        payload = github_request(url, token)
        runs = payload.get("workflow_runs", [])
        if filename == "google_trends":
            # Only allowlisted dispatches count toward retry cooldown, but any active
            # PDMP Scan run blocks a second concurrent Trends request.
            runs = [
                item for item in runs
                if item.get("event") == "repository_dispatch"
                or item.get("status") in ACTIVE_STATUSES
            ]
        histories[filename] = runs

    workflow, reason = choose_recovery_target(snapshots, histories)
    if not workflow:
        return {"status": "SKIPPED", "reason": reason}
    target_filename = reason
    if workflow == "repository_dispatch:trends-slot-recovery":
        now_ist = dt.datetime.now(UTC).astimezone(dt.timezone(dt.timedelta(hours=5, minutes=30)))
        slots = (("0915", dt.time(9, 15)), ("1100", dt.time(11, 0)),
                 ("1300", dt.time(13, 0)), ("1900", dt.time(19, 0)))
        eligible = []
        for slot_id, slot_time in slots:
            expected = dt.datetime.combine(now_ist.date(), slot_time, tzinfo=now_ist.tzinfo)
            delay = (now_ist - expected).total_seconds() / 60
            if 0 <= delay <= 45:
                eligible.append((delay, slot_id))
        if not eligible:
            return {"status": "SKIPPED", "reason": "no Google Trends slot is inside its 45-minute recovery window"}
        slot_id = min(eligible)[1]
        endpoint = f"https://api.github.com/repos/{repo}/dispatches"
        github_request(endpoint, token, method="POST", body={
            "event_type": "trends-slot-recovery",
            "client_payload": {"trends_slot": slot_id},
        })
        target_filename = f"google_trends:{slot_id}"
        workflow = "scan.yml (repository_dispatch)"
    else:
        endpoint = f"https://api.github.com/repos/{repo}/actions/workflows/{workflow}/dispatches"
        github_request(endpoint, token, method="POST", body={"ref": "main"})
    return {
        "status": "DISPATCHED",
        "workflow_file": workflow,
        "snapshot_file": target_filename,
        "cooldown_minutes": AUTO_RETRY_COOLDOWN_MINUTES if target_filename.startswith("google_trends:") else COOLDOWN_MINUTES,
        "max_dispatches_per_validation": 1,
        "reason": "snapshot is not fresh; no active run and cooldown elapsed",
    }


def main() -> None:
    report_path = os.environ.get("AUTO_VALIDATION_REPORT", "auto_validation_report.json")
    with open(report_path, encoding="utf-8") as handle:
        report = json.load(handle)
    if report.get("overall") == "READY_FOR_REVIEW":
        result = {"status": "SKIPPED", "reason": "all validation gates passed"}
    else:
        result = run_recovery(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"], report)
    report["recovery_dispatch"] = result
    with open(report_path, "w", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
