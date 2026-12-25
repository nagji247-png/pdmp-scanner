"""Conservative, broker-independent NIFTY price-action signal research engine.

Only completed, validated 5-minute OHLC candles are accepted. Optional reference
inputs must be supplied by a separately verified source; missing references never
produce inferred levels. Signals are research alerts, not orders or trade advice.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
RULES_VERSION = "1.0.0"


def _number(value):
    try:
        value = float(value)
        return value if math.isfinite(value) and value > 0 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _parse_time(value):
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            return None
        return stamp.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def validate_archive(archive, now=None, max_age_minutes=90):
    """Return (candles, errors); reject malformed, stale, duplicate or open bars."""
    errors = []
    if not isinstance(archive, dict) or archive.get("status") != "ok":
        return [], ["archive_status_not_ok"]
    if archive.get("symbol") != "^NSEI" or archive.get("interval") != "5m":
        return [], ["unexpected_symbol_or_interval"]
    if not isinstance(archive.get("candles"), list) or not archive["candles"]:
        return [], ["candles_missing"]
    fetched = _parse_time(archive.get("fetched_at"))
    if fetched is None:
        return [], ["fetched_at_invalid"]
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        return [], ["now_must_be_timezone_aware"]
    age = (now.astimezone(timezone.utc) - fetched).total_seconds() / 60
    if age < -2 or age > max_age_minutes:
        return [], ["archive_stale_or_future"]
    candles = []
    previous = None
    for raw in archive["candles"]:
        if not isinstance(raw, dict):
            return [], ["candle_not_object"]
        stamp = _parse_time(raw.get("time"))
        vals = {key: _number(raw.get(key)) for key in ("open", "high", "low", "close")}
        if stamp is None or any(value is None for value in vals.values()):
            return [], ["candle_time_or_price_invalid"]
        o, h, low, close = (vals[k] for k in ("open", "high", "low", "close"))
        if h < max(o, low, close) or low > min(o, h, close):
            return [], ["ohlc_relationship_invalid"]
        if previous is not None:
            if stamp <= previous:
                return [], ["timestamps_not_strictly_increasing"]
            if (stamp - previous).total_seconds() < 299:
                return [], ["duplicate_or_overlapping_candles"]
        if (stamp.timestamp() + 300) > now.astimezone(timezone.utc).timestamp():
            return [], ["incomplete_candle_present"]
        candle = dict(raw)
        candle["_dt"] = stamp
        candle.update(vals)
        candles.append(candle)
        previous = stamp
    return candles, errors


def _emit(kind, direction, candle, level, trigger, invalidation, reason, extra=None):
    item = {
        "signal_id": f'{kind}:{direction}:{candle["time"]}:{round(float(level), 2)}',
        "name": kind,
        "symbol": "^NSEI",
        "timeframe": "5m",
        "direction": direction,
        "status": "CONFIRMED",
        "trigger": round(float(trigger), 2),
        "invalidation": round(float(invalidation), 2),
        "reference_level": round(float(level), 2),
        "source_time": candle["time"],
        "source": "Yahoo Finance · completed 5m OHLC",
        "rules_version": RULES_VERSION,
        "reason": reason,
    }
    if extra:
        item.update(extra)
    return item


def _session_key(candle):
    return candle["_dt"].astimezone(IST).date().isoformat()


def build_price_action_signals(archive, references=None, aligned_indices=None,
                               now=None, lookback=12, breakout_buffer=0.0005,
                               retest_tolerance=0.0015):
    """Build confirmed alerts; optional signals require explicit verified references."""
    candles, errors = validate_archive(archive, now=now)
    if errors:
        return {"status": "INSUFFICIENT_DATA", "errors": errors, "signals": [],
                "rules_version": RULES_VERSION}
    if len(candles) < max(lookback + 2, 5):
        return {"status": "INSUFFICIENT_DATA", "errors": ["not_enough_candles"],
                "signals": [], "rules_version": RULES_VERSION}

    signals = []
    seen = set()

    # False-breakout rejection and breakout/retest. The reference range is
    # calculated only from earlier completed candles (never the trigger bar).
    for i in range(len(candles)):
        c = candles[i]
        session = _session_key(c)
        # A rolling range must never borrow candles from the prior trading day.
        same_session_prior = [x for x in candles[:i] if _session_key(x) == session]
        if len(same_session_prior) < lookback:
            continue
        prior = same_session_prior[-lookback:]
        resistance = max(x["high"] for x in prior)
        support = min(x["low"] for x in prior)
        if c["high"] > resistance * (1 + breakout_buffer) and c["close"] <= resistance:
            s = _emit("FALSE_BREAKOUT", "BEARISH", c, resistance, c["close"],
                      c["high"], "High swept above same-session prior range; completed candle closed back below.")
            if s["signal_id"] not in seen:
                signals.append(s); seen.add(s["signal_id"])
        if c["low"] < support * (1 - breakout_buffer) and c["close"] >= support:
            s = _emit("FALSE_BREAKOUT", "BULLISH", c, support, c["close"],
                      c["low"], "Low swept below same-session prior range; completed candle closed back above.")
            if s["signal_id"] not in seen:
                signals.append(s); seen.add(s["signal_id"])

        # Breakout is confirmed only after a close beyond the same-session range;
        # retest must occur within four completed bars of that same session.
        for direction, level in (("BULLISH", resistance), ("BEARISH", support)):
            if direction == "BULLISH":
                broke = c["close"] > level * (1 + breakout_buffer)
            else:
                broke = c["close"] < level * (1 - breakout_buffer)
            if not broke:
                continue
            for retest in candles[i+1:min(i+5, len(candles))]:
                if _session_key(retest) != session:
                    break
                touched = (retest["low"] <= level * (1 + retest_tolerance)
                           and retest["high"] >= level * (1 - retest_tolerance))
                confirmed = (retest["close"] > level if direction == "BULLISH"
                             else retest["close"] < level)
                if touched and confirmed:
                    s = _emit("BREAKOUT_RETEST", direction, retest, level,
                              retest["close"], level, "Same-session breakout close followed by a level retest and close in breakout direction.",
                              {"breakout_time": c["time"]})
                    if s["signal_id"] not in seen:
                        signals.append(s); seen.add(s["signal_id"])
                    break

    # Prior-day high/low rejection and pivot reversal only use caller-supplied,
    # date-stamped verified levels. No previous-day level is guessed from 5m bars.
    refs = references if isinstance(references, dict) else {}
    pd = refs.get("previous_day") if isinstance(refs.get("previous_day"), dict) else {}
    level_specs = []
    for side, key in (("HIGH", "high"), ("LOW", "low")):
        value = _number(pd.get(key))
        if value:
            level_specs.append(("PREVIOUS_DAY_REJECTION", side, value, pd.get("for_session_date")))
    for pivot in refs.get("pivots", []) if isinstance(refs.get("pivots"), list) else []:
        if isinstance(pivot, dict) and _number(pivot.get("level")):
            level_specs.append(("PIVOT_REVERSAL", str(pivot.get("label", "PIVOT")),
                                _number(pivot.get("level")), pivot.get("for_session_date")))
    for c in candles[-12:]:
        for kind, label, level, for_session_date in level_specs:
            # A verified reference is usable only when its target IST session
            # is explicitly supplied and matches this candle's session.
            if for_session_date != _session_key(c):
                continue
            touched = c["low"] <= level <= c["high"]
            if not touched:
                continue
            span = max(c["high"] - c["low"], 0.01)
            body = abs(c["close"] - c["open"])
            if body / span < 0.25:
                continue
            if kind == "PREVIOUS_DAY_REJECTION":
                # A previous-day HIGH rejects only when price trades at/above it
                # and a bearish candle closes back below. A LOW rejects only
                # when price trades at/below it and a bullish candle closes back above.
                if label == "HIGH" and c["close"] < level and c["close"] < c["open"]:
                    s = _emit(kind, "BEARISH", c, level, c["close"], c["high"],
                              "Previous-day high was tested and rejected; bearish candle closed back below.")
                elif label == "LOW" and c["close"] > level and c["close"] > c["open"]:
                    s = _emit(kind, "BULLISH", c, level, c["close"], c["low"],
                              "Previous-day low was tested and rejected; bullish candle closed back above.")
                else:
                    continue
            elif c["close"] > c["open"] and c["close"] > level:
                s = _emit(kind, "BULLISH", c, level, c["close"], c["low"],
                          f"Rejection candle closed above verified {label} level.")
            elif c["close"] < c["open"] and c["close"] < level:
                s = _emit(kind, "BEARISH", c, level, c["close"], c["high"],
                          f"Rejection candle closed below verified {label} level.")
            else:
                continue
            if s["signal_id"] not in seen:
                signals.append(s); seen.add(s["signal_id"])

    # Gap trap needs explicit previous-session close and current-session open.
    gap = refs.get("gap") if isinstance(refs.get("gap"), dict) else {}
    prev_close, session_open = _number(gap.get("previous_close")), _number(gap.get("session_open"))
    gap_date = gap.get("session_date")
    if prev_close and session_open and gap_date:
        # Do not mistake the first three candles present in a partial archive
        # for the actual opening 15 minutes. Require exact NSE opening bars.
        try:
            expected_opening = [
                datetime.fromisoformat(f"{gap_date}T{clock}:00+05:30").astimezone(timezone.utc)
                for clock in ("09:15", "09:20", "09:25")
            ]
        except (TypeError, ValueError):
            expected_opening = []
        by_time = {c["_dt"]: c for c in candles if _session_key(c) == gap_date}
        opening = [by_time.get(stamp) for stamp in expected_opening]
        if len(opening) == 3 and all(opening):
            last = opening[-1]
            if session_open > prev_close and last["close"] < prev_close:
                signals.append(_emit("GAP_TRAP", "BEARISH", last, prev_close, last["close"],
                                     max(c["high"] for c in opening),
                                     "Gap-up opening reversed through previous close after the verified first 15 minutes."))
            elif session_open < prev_close and last["close"] > prev_close:
                signals.append(_emit("GAP_TRAP", "BULLISH", last, prev_close, last["close"],
                                     min(c["low"] for c in opening),
                                     "Gap-down opening reversed through previous close after the verified first 15 minutes."))

    # Inter-index divergence is emitted only when all three supplied series
    # have matching completed timestamps and comparable two-point returns.
    if isinstance(aligned_indices, dict):
        series = [aligned_indices.get(k) for k in ("NIFTY", "BANKNIFTY", "SENSEX")]
        if all(isinstance(x, list) and len(x) >= 2 for x in series):
            tail = [x[-2:] for x in series]
            stamps = [[_parse_time(z.get("time")) for z in x] for x in tail]
            if all(all(t is not None for t in pair) for pair in stamps) and len({tuple(pair) for pair in stamps}) == 1:
                changes = []
                valid = True
                for pair in tail:
                    a, b = _number(pair[0].get("close")), _number(pair[1].get("close"))
                    if not a or not b:
                        valid = False; break
                    changes.append((b / a - 1) * 100)
                if valid and max(changes) > 0.15 and min(changes) < -0.15:
                    direction = "NEUTRAL"
                    c = candles[-1]
                    signals.append(_emit("INTER_INDEX_DIVERGENCE", direction, c, c["close"],
                                          c["close"], c["close"],
                                          "Aligned index returns disagree; confirmation only, not a standalone entry.",
                                          {"returns_pct": dict(zip(("NIFTY", "BANKNIFTY", "SENSEX"), [round(v, 3) for v in changes]))}))

    signals.sort(key=lambda x: (x["source_time"], x["name"], x["direction"]))
    return {"status": "OK", "errors": [], "signals": signals,
            "source_fetched_at": archive.get("fetched_at"),
            "last_candle_at": archive.get("last_candle_at"),
            "rules_version": RULES_VERSION}
