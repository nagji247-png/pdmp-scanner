#!/usr/bin/env python3
"""Fetch India VIX and Nifty 50 daily data and publish TRINETRA radar JSON."""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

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
        return {
            "type": "BEARISH_DIV",
            "label": "BEARISH DIVERGENCE",
            "note": "निफ्टी ऊपर जा रहा है, लेकिन VIX भी बढ़ रहा है। तेजी के साथ डर बना हुआ है—रैली कमजोर पड़ने या उलटने का जोखिम देखें।",
        }
    if nifty_change < -0.25 and vix_change < -1.0:
        return {
            "type": "BULLISH_DIV",
            "label": "BULLISH DIVERGENCE",
            "note": "निफ्टी गिर रहा है, जबकि VIX घट रहा है। घबराहट कम हो रही है—गिरावट में स्थिरता या पलटाव की संभावना पर नज़र रखें।",
        }
    if nifty_change > 0.25 and vix_change < -1.0:
        return {
            "type": "NORMAL_BULL",
            "label": "HEALTHY RALLY",
            "note": "निफ्टी की तेजी के साथ VIX घट रहा है। यह अपेक्षाकृत स्वस्थ तेजी और घटते डर का संकेत है।",
        }
    if nifty_change < -0.25 and vix_change > 1.0:
        return {
            "type": "NORMAL_BEAR",
            "label": "FEAR SELL-OFF",
            "note": "निफ्टी गिर रहा है और VIX बढ़ रहा है। बाजार में डर बढ़ने के साथ बिकवाली का दबाव दिख रहा है।",
        }
    return {
        "type": "NEUTRAL",
        "label": "NO DIVERGENCE",
        "note": "निफ्टी और VIX में अभी तय सीमा के अनुसार कोई स्पष्ट विरोधाभासी संकेत नहीं है।",
    }


def main() -> None:
    vix = yf.Ticker("^INDIAVIX").history(period="1y", interval="1d", auto_adjust=False)
    nifty = yf.Ticker("^NSEI").history(period="5d", interval="1d", auto_adjust=False)

    if vix.empty or "Close" not in vix or nifty.empty or "Close" not in nifty:
        raise RuntimeError("Yahoo Finance returned empty VIX or Nifty history.")

    vix_close = vix["Close"].dropna()
    nifty_close = nifty["Close"].dropna()
    if len(vix_close) < 2 or len(nifty_close) < 2:
        raise RuntimeError("Insufficient daily closes to calculate changes.")

    current_vix = finite(vix_close.iloc[-1])
    prev_vix = finite(vix_close.iloc[-2])
    nifty_price = finite(nifty_close.iloc[-1])
    prev_nifty = finite(nifty_close.iloc[-2])
    if None in (current_vix, prev_vix, nifty_price, prev_nifty):
        raise RuntimeError("Latest market close contains a non-numeric value.")

    vix_values = [float(x) for x in vix_close.tolist() if finite(x) is not None]
    low_52w, high_52w = min(vix_values), max(vix_values)
    iv_percentile = sum(value < current_vix for value in vix_values) / len(vix_values) * 100.0
    iv_rank = ((current_vix - low_52w) / (high_52w - low_52w) * 100.0) if high_52w > low_52w else 0.0
    change_pct = ((current_vix - prev_vix) / prev_vix * 100.0) if prev_vix else 0.0
    nifty_change_pct = ((nifty_price - prev_nifty) / prev_nifty * 100.0) if prev_nifty else 0.0

    if iv_percentile < 30:
        signal, zone = "CHEAP", "Option Buying Zone"
    elif iv_percentile <= 70:
        signal, zone = "NEUTRAL", "Follow Trend"
    else:
        signal, zone = "EXPENSIVE", "Selling / Hedging Zone"

    result = {
        "updated_at": datetime.now(IST).strftime("%d-%m-%Y %I:%M %p IST"),
        "current_vix": round(current_vix, 2),
        "prev_vix": round(prev_vix, 2),
        "change_pct": round(change_pct, 2),
        "high_52w": round(high_52w, 2),
        "low_52w": round(low_52w, 2),
        "iv_percentile": round(iv_percentile, 2),
        "iv_rank": round(iv_rank, 2),
        "signal": signal,
        "zone": zone,
        "nifty_price": round(nifty_price, 2),
        "nifty_change_pct": round(nifty_change_pct, 2),
        "contrarian_divergence": divergence(nifty_change_pct, change_pct),
    }
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
