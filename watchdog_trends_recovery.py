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
    retry_cooldown_minutes: int = 10,
) -> bool:
    """Allow a missing slot or a failed slot after cooldown; never repeat success.

    A missed slot is terminal because it is normally written only after the
    grace window. Active PDMP scans are checked separately by the workflow.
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

    if record is None:
        return True
    if not isinstance(record, dict):
        return False

    status = str(record.get("status", "")).strip().lower()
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
