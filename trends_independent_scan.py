#!/usr/bin/env python3
"""Independent, single-pass Google Trends scan; never runs the PDMP pipeline."""
from __future__ import annotations

import datetime as dt
import json
import os
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

import fetch_and_score as fas
import crowd_mood_v2


DATA_PATH = Path("data.json")
SCHEDULE_TO_SLOT = {
    "0 2 * * *": "0730",
    "0 4 * * *": "0930",
    "0 6 * * *": "1130",
    "0 8 * * *": "1330",
    "0 15 * * *": "2030",
}


def main() -> int:
    now = dt.datetime.now(dt.timezone.utc)
    scan_id = os.getenv("TRENDS_SCAN_ID") or str(uuid.uuid4())
    event_name = os.getenv("GITHUB_EVENT_NAME", "")
    cron = os.getenv("GITHUB_EVENT_SCHEDULE", "")
    slot_id = SCHEDULE_TO_SLOT.get(cron) if event_name == "schedule" else None
    if event_name not in ("schedule", "workflow_dispatch"):
        raise SystemExit(f"Unsupported trigger for independent Trends scan: {event_name}")

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    if event_name == "schedule":
        if slot_id is None:
            raise SystemExit(f"Unrecognized scheduled Trends cron: {cron}")
        slot_minutes = {"0730": 450, "0930": 570, "1130": 690, "1330": 810, "2030": 1230}
        local_now = now.astimezone(ZoneInfo("Asia/Kolkata"))
        current_minute = local_now.hour * 60 + local_now.minute
        expected_minute = slot_minutes[slot_id]
        later = [value for value in slot_minutes.values() if value > expected_minute]
        next_minute = min(later) if later else expected_minute + 1440
        delay_minutes = current_minute - expected_minute
        if delay_minutes < 0 or delay_minutes > 15 or current_minute >= next_minute:
            error = (
                f"Scheduled slot {slot_id} arrived outside its one-time 15-minute "
                f"execution window (actual IST {local_now:%H:%M}); no Google request made."
            )
            data["trends"] = {
                "ok": False, "stale": False, "cached": False,
                "scan_status": "failed", "scan_id": scan_id,
                "scan_started_at": now.isoformat(), "scan_completed_at": now.isoformat(),
                "scheduled_slot_id": slot_id,
                "scan_trigger": "scheduled", "error": error,
            }
            data["crowd_mood"] = {
                "ok": False, "stale": False, "scan_status": "failed",
                "scan_id": scan_id, "scan_started_at": now.isoformat(),
                "scan_completed_at": now.isoformat(),
                "scheduled_slot_id": slot_id,
                "scan_trigger": "scheduled" if slot_id else "manual", "error": error,
                "question_highlights": {"ok": False, "items": []},
            }
            data["crowd_mood_seed"] = {"requested": False, "status": "failed", "scan_id": scan_id}
            DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
            print(f"TRINETRA_INDEPENDENT_TRENDS_SKIPPED scan_id={scan_id} reason=outside_slot_window")
            return 0
    data["trends"] = {
        "ok": False, "stale": False, "cached": False,
        "scan_status": "running", "scan_id": scan_id,
        "scan_started_at": now.isoformat(),
        "scheduled_slot_id": slot_id,
        "scan_trigger": "scheduled" if slot_id else "manual",
    }
    data["crowd_mood"] = {
        "ok": False, "stale": False, "scan_status": "running",
        "scan_id": scan_id, "scan_started_at": now.isoformat(),
        "scheduled_slot_id": slot_id,
        "error": "इस स्लॉट का नया Trends स्कैन पूरा होने की प्रतीक्षा है।",
    }
    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    fresh = fas.fetch_trends()
    if fresh.get("ok") is not True:
        error = str(fresh.get("error") or "Google Trends scan failed")
        data["trends"] = {
            "ok": False, "stale": False, "cached": False,
            "scan_status": "failed", "scan_id": scan_id,
            "scan_started_at": now.isoformat(), "scan_completed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "scheduled_slot_id": slot_id, "scan_trigger": "scheduled" if slot_id else "manual",
            "error": error,
        }
        data["crowd_mood"] = {
            "ok": False, "stale": False, "scan_status": "failed",
            "scan_id": scan_id, "scan_started_at": now.isoformat(),
            "scan_completed_at": data["trends"]["scan_completed_at"],
            "scheduled_slot_id": slot_id,
            "scan_trigger": "scheduled" if slot_id else "manual", "error": error,
            "question_highlights": {"ok": False, "items": []},
        }
        data["crowd_mood_seed"] = {"requested": False, "status": "failed", "scan_id": scan_id}
        DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(f"TRINETRA_INDEPENDENT_TRENDS_FAILED scan_id={scan_id} error={error[:240]}")
        return 0

    fresh.update({
        "stale": False, "cached": False, "scan_status": "success",
        "scan_id": scan_id, "scan_started_at": now.isoformat(),
        "scheduled_slot_id": slot_id,
        "scan_trigger": "scheduled" if slot_id else "manual",
        "as_of": fresh.get("source_data_time"),
    })
    data["trends"] = fresh
    data["crowd_mood_seed"] = {
        "requested": True, "ok": True, "scan_id": scan_id,
        "scan_started_at": now.isoformat(), "scheduled_slot_id": slot_id,
        "request_token": scan_id,
        "source_data_time": fresh.get("source_data_time"),
        "terms": fresh.get("crowd_terms") or [],
    }
    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")

    if not crowd_mood_v2.refresh_data_file(DATA_PATH):
        raise SystemExit("Crowd Mood refresh did not process the requested Trends scan")
    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    mood = data.get("crowd_mood") or {}
    completed_at = dt.datetime.now(dt.timezone.utc).isoformat()
    if mood.get("ok") is not True or mood.get("combined_ok") is not True:
        for panel in (data.get("trends") or {}, mood):
            panel["scan_id"] = scan_id
            panel["scan_started_at"] = now.isoformat()
            panel["scan_completed_at"] = completed_at
            panel["scheduled_slot_id"] = slot_id
            panel["scan_trigger"] = "scheduled" if slot_id else "manual"
            panel["scan_status"] = "failed"
        DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        print(f"TRINETRA_INDEPENDENT_TRENDS_FAILED scan_id={scan_id} reason=crowd_mood_validation")
        return 0
    for panel in (data.get("trends") or {}, mood):
        panel["scan_id"] = scan_id
        panel["scan_started_at"] = now.isoformat()
        panel["scan_completed_at"] = completed_at
        panel["scheduled_slot_id"] = slot_id
        panel["scan_trigger"] = "scheduled" if slot_id else "manual"
        panel["scan_status"] = "success"
    data["trends"]["scan_trigger"] = "scheduled" if slot_id else "manual"
    data["crowd_mood_seed"] = {"requested": False, "status": "complete", "scan_id": scan_id}
    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(
        "TRINETRA_INDEPENDENT_TRENDS_SUCCESS "
        f"scan_id={scan_id} slot={slot_id or 'manual'} "
        "keywords=35 groups=10 questions=2"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
