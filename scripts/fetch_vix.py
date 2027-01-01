#!/usr/bin/env python3
"""Publish daily IV context plus intraday VIX/Nifty early-warning and entry confirmation."""
from __future__ import annotations

import json
import math
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "vix_data.json"
IST = ZoneInfo("Asia/Kolkata")


def finite(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def divergence(nifty_change: float, vix_change: float) -> dict[str, str]:
    if nifty_change > 0.25 and vix_change > 1.0:
        return {"type": "BEARISH_DIV", "label": "BEARISH DIVERGENCE",
                "note": "निफ्टी ऊपर है, लेकिन VIX भी बढ़ रहा है। तेजी में छिपा जोखिम देखें।"}
    if nifty_change < -0.25 and vix_change < -1.0:
        return {"type": "BULLISH_DIV", "label": "BULLISH DIVERGENCE",
                "note": "निफ्टी गिर रहा है, लेकिन VIX घट रहा है। गिरावट कमजोर पड़ने की संभावना पर नज़र रखें।"}
    if nifty_change > 0.25 and vix_change < -1.0:
        return {"type": "NORMAL_BULL", "label": "HEALTHY RALLY",
                "note": "निफ्टी की तेजी के साथ VIX घट रहा है; डर कम हो रहा है।"}
    if nifty_change < -0.25 and vix_change > 1.0:
        return {"type": "NORMAL_BEAR", "label": "FEAR SELL-OFF",
                "note": "निफ्टी गिर रहा है और VIX बढ़ रहा है; बिकवाली के साथ डर बढ़ रहा है।"}
    return {"type": "NEUTRAL", "label": "NO DIVERGENCE",
            "note": "निफ्टी और VIX में अभी स्पष्ट संयुक्त संकेत नहीं है।"}


def ema_direction(frame: pd.DataFrame):
    if frame is None or len(frame) < 25:
        return None
    close = frame["Close"].astype(float)
    e9 = close.ewm(span=9, adjust=False).mean()
    e21 = close.ewm(span=21, adjust=False).mean()
    last = finite(close.iloc[-1])
    prev = finite(close.iloc[-2])
    high_prev = finite(frame["High"].iloc[-2])
    low_prev = finite(frame["Low"].iloc[-2])
    if None in (last, prev, high_prev, low_prev):
        return None
    if last > e9.iloc[-1] > e21.iloc[-1] and last > high_prev:
        return "BULLISH"
    if last < e9.iloc[-1] < e21.iloc[-1] and last < low_prev:
        return "BEARISH"
    return "NEUTRAL"


def intraday_signals(now: datetime) -> dict:
    empty = {
        "session_available": False,
        "warning": {"direction": "NEUTRAL", "label": "WAIT — LIVE DATA NOT READY",
                    "note": "आज का पर्याप्त 5-मिनट डेटा उपलब्ध नहीं है।"},
        "confirmation": {"status": "WAIT", "direction": "NEUTRAL",
                         "label": "ENTRY NOT CONFIRMED",
                         "note": "5-मिनट और 15-मिनट दोनों की पुष्टि अभी उपलब्ध नहीं है।"},
        "asof": None,
        "nifty_intraday_pct": None,
        "vix_intraday_pct": None,
        "five_min_trend": "—",
        "fifteen_min_trend": "—",
    }
    try:
        vix = yf.Ticker("^INDIAVIX").history(period="5d", interval="5m", auto_adjust=False)
        nifty = yf.Ticker("^NSEI").history(period="5d", interval="5m", auto_adjust=False)
        if vix.empty or nifty.empty:
            return empty

        def clean_today(frame):
            frame = frame.copy()
            idx = pd.DatetimeIndex(frame.index)
            if idx.tz is None:
                idx = idx.tz_localize("UTC")
            frame.index = idx.tz_convert(IST)
            frame = frame[frame.index.date == now.date()]
            # Exclude the still-forming five-minute candle.
            frame = frame[frame.index + pd.Timedelta(minutes=5) <= now]
            return frame.dropna(subset=["Open", "High", "Low", "Close"])

        vix = clean_today(vix)
        nifty = clean_today(nifty)
        if len(vix) < 3 or len(nifty) < 25:
            return empty

        vix_open, vix_last = finite(vix["Open"].iloc[0]), finite(vix["Close"].iloc[-1])
        nifty_open, nifty_last = finite(nifty["Open"].iloc[0]), finite(nifty["Close"].iloc[-1])
        if None in (vix_open, vix_last, nifty_open, nifty_last) or not vix_open or not nifty_open:
            return empty
        vix_pct = (vix_last - vix_open) / vix_open * 100.0
        nifty_pct = (nifty_last - nifty_open) / nifty_open * 100.0

        div = divergence(nifty_pct, vix_pct)
        if div["type"] in ("NORMAL_BULL", "BULLISH_DIV"):
            direction = "BULLISH"
            label = "BULLISH WATCH"
            note = "निफ्टी-VIX का संयुक्त संकेत संभावित तेजी/पलटाव की चेतावनी देता है; अभी एंट्री नहीं।"
        elif div["type"] in ("NORMAL_BEAR", "BEARISH_DIV"):
            direction = "BEARISH"
            label = "BEARISH WATCH"
            note = "निफ्टी-VIX का संयुक्त संकेत संभावित कमजोरी/उलटाव का जोखिम दिखाता है; अभी एंट्री नहीं।"
        else:
            direction = "NEUTRAL"
            label = "NO EARLY WARNING"
            note = "अभी NIFTY और VIX से एक दिशा का पर्याप्त शुरुआती संकेत नहीं मिला।"

        # Build complete 15-minute candles from today's 5-minute bars.
        bars15 = nifty.resample("15min", origin="start_day", label="left", closed="left").agg(
            {"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"}
        ).dropna(subset=["Open", "High", "Low", "Close"])
        bars15 = bars15[bars15.index + pd.Timedelta(minutes=15) <= now]
        trend5 = ema_direction(nifty)
        trend15 = ema_direction(bars15)
        confirmed = direction != "NEUTRAL" and trend5 == direction and trend15 == direction
        if confirmed:
            conf = {"status": "CONFIRMED", "direction": direction,
                    "label": ("CE SETUP CONFIRMED" if direction == "BULLISH" else "PE SETUP CONFIRMED"),
                    "note": "5-मिनट और 15-मिनट EMA क्रम तथा पिछली कैंडल का हाई/लो ब्रेक एक ही दिशा में है।"}
        else:
            conf = {"status": "WAIT", "direction": "NEUTRAL",
                    "label": "WAIT — ENTRY NOT CONFIRMED",
                    "note": "Early Warning को एंट्री न मानें। 5-मिनट और 15-मिनट दोनों की एक दिशा में पुष्टि बाकी है।"}

        return {
            "session_available": True,
            "warning": {"direction": direction, "label": label, "note": note},
            "confirmation": conf,
            "asof": nifty.index[-1].strftime("%d-%m-%Y %I:%M %p IST"),
            "nifty_intraday_pct": round(nifty_pct, 2),
            "vix_intraday_pct": round(vix_pct, 2),
            "five_min_trend": trend5 or "INSUFFICIENT",
            "fifteen_min_trend": trend15 or "INSUFFICIENT",
        }
    except Exception as exc:
        empty["warning"]["note"] = "Intraday feed अभी उपलब्ध नहीं: " + str(exc)[:160]
        return empty


def main() -> None:
    now = datetime.now(IST)
    vix = yf.Ticker("^INDIAVIX").history(period="1y", interval="1d", auto_adjust=False)
    nifty = yf.Ticker("^NSEI").history(period="5d", interval="1d", auto_adjust=False)
    if vix.empty or "Close" not in vix or nifty.empty or "Close" not in nifty:
        raise RuntimeError("Yahoo Finance returned empty daily VIX or Nifty history.")

    vix_close = vix["Close"].dropna()
    nifty_close = nifty["Close"].dropna()
    if len(vix_close) < 2 or len(nifty_close) < 2:
        raise RuntimeError("Insufficient daily closes to calculate changes.")
    current_vix, prev_vix = finite(vix_close.iloc[-1]), finite(vix_close.iloc[-2])
    nifty_price, prev_nifty = finite(nifty_close.iloc[-1]), finite(nifty_close.iloc[-2])
    if None in (current_vix, prev_vix, nifty_price, prev_nifty):
        raise RuntimeError("Latest market close contains a non-numeric value.")

    values = [float(x) for x in vix_close.tolist() if finite(x) is not None]
    low_52w, high_52w = min(values), max(values)
    ivp = sum(value < current_vix for value in values) / len(values) * 100.0
    ivr = ((current_vix - low_52w) / (high_52w - low_52w) * 100.0) if high_52w > low_52w else 0.0
    vix_change = ((current_vix - prev_vix) / prev_vix * 100.0) if prev_vix else 0.0
    nifty_change = ((nifty_price - prev_nifty) / prev_nifty * 100.0) if prev_nifty else 0.0
    if ivp < 30:
        signal, zone = "CHEAP", "Option Buying Zone"
    elif ivp <= 70:
        signal, zone = "NEUTRAL", "Follow Trend"
    else:
        signal, zone = "EXPENSIVE", "Selling / Hedging Zone"

    result = {
        "updated_at": now.strftime("%d-%m-%Y %I:%M %p IST"),
        "current_vix": round(current_vix, 2), "prev_vix": round(prev_vix, 2),
        "change_pct": round(vix_change, 2), "high_52w": round(high_52w, 2),
        "low_52w": round(low_52w, 2), "iv_percentile": round(ivp, 2),
        "iv_rank": round(ivr, 2), "signal": signal, "zone": zone,
        "nifty_price": round(nifty_price, 2), "nifty_change_pct": round(nifty_change, 2),
        "contrarian_divergence": divergence(nifty_change, vix_change),
        "intraday": intraday_signals(now),
    }
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
