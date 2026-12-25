# TRINETRA Price Action Signals v1

This module is a research-only signal engine. It does not place orders, alter the
Crowd Mood score, or change dashboard presentation.

## Input and safety gates
- Accepts only `^NSEI` 5-minute completed OHLC from the existing archive.
- Rejects stale archives (>90 minutes), future timestamps, duplicate/out-of-order
  candles, incomplete candles, invalid prices, and malformed OHLC relationships.
- No volume, VWAP, option premium, or synthetic candle is assumed.
- Optional previous-day levels, pivots, gap references, and aligned index series
  must be passed explicitly by a verified upstream source. Missing data means
  the related signal is not emitted.

## Signal families
1. False breakout: the same-IST-session prior rolling range is swept and the
   completed candle closes back inside. Prior-session candles are never borrowed.
2. Breakout retest: a completed close beyond the same-session prior range is
   followed within four completed candles of that same session by a retest and
   close in breakout direction.
3. Previous-day high/low rejection: requires verified previous-session high/low
   in `references.previous_day` plus `for_session_date` identifying the IST
   trading session on which that level is valid.
4. Pivot reversal: requires verified levels in `references.pivots`, each with
   `for_session_date` identifying its target IST trading session.
5. Gap trap: requires `references.gap.previous_close`, `session_open`, and
   `session_date` identifying the target IST trading session; requires the
   exact 09:15, 09:20, and 09:25 IST candles, so a partial archive cannot
   misidentify later candles as the opening 15 minutes.
6. Inter-index divergence: requires NIFTY, BANKNIFTY, and SENSEX closes at the
   same two timestamps. It is confirmation context, not an entry by itself.

## Current activation boundary
The existing repository archive contains NIFTY 5m OHLC only. Therefore only
false-breakout and breakout-retest can be calculated from the currently archived
input. The other four families remain dormant until their explicit verified
reference inputs are wired. No signal is connected to the dashboard or live score
in this PR.

## Validation
Run:
```sh
python -m py_compile market_price_action_signals.py
python -m unittest discover -s tests -p 'test_market_price_action_signals.py' -v
```

Do not interpret a confirmed price-direction alert as an options-buying edge.
Option IV, theta, spread, slippage, and execution quality are not modeled.
