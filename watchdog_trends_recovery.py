"""Safe retry policy for scheduled Google Trends slots in the watchdog."""
from __future__ import annotations

import datetime as dt


def trends_slot_recovery_eligible(
    *,
    slot_id: str,
    now_ist: dt.datetime,
    scheduled_ist: dt.datetime,
    record: dict | None,
    grace_minutes: int = 45,
    retry_cooldown_minutes: int = 0,
    last_recovery_dispatch_ist: dt.datetime | None = None,
) -> bool:
    """Allow a missing slot or a failed slot to retry promptly; never repeat success.

    A missed slot is terminal because it is normally written only after the
    grace window. Pending means the scheduled scan never completed the slot;
    retry cancelled/failed dispatches on the next watchdog tick. Active PDMP
    scans are checked separately by the workflow, preventing parallel scans.
    """
    if not slot_id or not isinstance(now_ist, dt.datetime) or not isinstance(scheduled_ist, dt.datetime):
        return False
    now = now_ist
    scheduled = scheduled_ist
    if now.tzinfo is None or scheduled.tzinfo is None:
        return False

    delay = (now - scheduled).total_seconds() / 60
    if delay < 0 or delay > grace_minutes:
        return False

    # Optional cooldown is retained for callers that explicitly request one.
    # Production watchdog uses zero: active-run detection prevents duplicates.
    if last_recovery_dispatch_ist is not None:
        if not isinstance(last_recovery_dispatch_ist, dt.datetime):
            return False
        if last_recovery_dispatch_ist.tzinfo is None:
            return False
        last_dispatch = last_recovery_dispatch_ist.astimezone(now.tzinfo)
        if last_dispatch.date() != now.date() or last_dispatch > now:
            return False
        if (now - last_dispatch).total_seconds() < retry_cooldown_minutes * 60:
            return False

    if record is None:
        return True
    if not isinstance(record, dict):
        return False

    status = str(record.get("status", "")).strip().lower()
    if status == "pending":
        return True

    if status != "failed":
        return False

    checked_at = record.get("checked_at")
    if not checked_at:
        return False
    try:
        checked = dt.datetime.fromisoformat(str(checked_at).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return False
    if checked.tzinfo is None:
        checked = checked.replace(tzinfo=dt.timezone.utc)

    checked = checked.astimezone(now.tzinfo)
    if checked.date() != now.date() or checked < scheduled or checked > now:
        return False
    age_minutes = (now - checked).total_seconds() / 60
    return age_minutes >= retry_cooldown_minutes
