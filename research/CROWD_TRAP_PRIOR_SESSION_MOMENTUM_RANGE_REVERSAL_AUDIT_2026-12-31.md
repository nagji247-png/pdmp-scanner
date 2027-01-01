# Crowd Trap × Prior-Session Momentum, Range & Reversal Audit

**Date:** 2026-12-31  
**Status:** Offline exploratory audit only. No score, alert, or trading rule proposed.  
**Sources:** Existing `crowd_events.json` and `crowd_mood_history.json` NIFTY intraday OHLC archive. No new data requests or production changes.

## 1. Question

Before an extreme Crowd event, did the previous NIFTY session show directional momentum, a wide range, a weak close, or a late-session reversal that distinguished later `followed` events from `trap` events?

## 2. Sample and matching rules

- Begin with 37 resolved daily Crowd events.
- Exclude four weekend-dated events (2026-11-29, 2026-12-06, 2026-12-20, 2026-12-27) to avoid reusing the same Friday session as separate observations.
- Four earlier events had no archived prior-session intraday bars (2026-10-20, 2026-10-21, 2026-11-04, 2026-11-05).
- Matched sample: 29 events — 15 followed, 14 traps.
- For each event, use the latest archived NIFTY session strictly before its event date.
- Session return = last archived close / first archived open - 1.
- Session range = (highest high - lowest low) / first open.
- Close location value (CLV) = (session close - session low) / (session high - session low) × 100.
- Direction-adjusted CLV = CLV for bullish Crowd events; 100 − CLV for bearish Crowd events. Higher values mean the prior session closed nearer the end of the Crowd direction's preferred side of its range.
- Prior-session direction aligned if its open-to-close return sign matched the event's Crowd direction.

No event-day or post-event prices were used as pre-event features.

## 3. Followed vs Trap comparison

| Prior-session feature | Followed (n=15) | Trap (n=14) |
|---|---:|---:|
| Median session range | 0.934% | 1.101% |
| Median direction-adjusted close location | 50.9 / 100 | 53.3 / 100 |
| Median session open-to-close return | +0.033% | −0.077% |

The trap group had a somewhat wider median prior-session range, but directional close location was nearly the same. The prior-session return medians were both close to zero. This is weak separation, not a reliable pattern.

## 4. Was the prior session moving with the Crowd?

| Prior session vs Crowd direction | n | Followed | Trap | Follow-through |
|---|---:|---:|---:|---:|
| Aligned | 17 | 8 | 9 | 47.1% |
| Opposed | 12 | 7 | 5 | 58.3% |

A prior session moving in the same direction as the Crowd did not improve follow-through in this small sample. If anything, the opposed subgroup had a slightly higher descriptive follow-through rate, but the difference is too small and uncertain to use.

## 5. Did the close occur near the directional edge?

Direction-adjusted close location buckets:

| Prior-session close location | n | Followed | Trap | Follow-through |
|---|---:|---:|---:|---:|
| Weak (<35) | 10 | 5 | 5 | 50.0% |
| Middle (35–65) | 8 | 4 | 4 | 50.0% |
| Strong (>65) | 11 | 6 | 5 | 54.5% |

There is no useful separation. A close near the directional edge did not reliably distinguish continuation from trap.

## 6. Intraday reversal test — rejected due to data inconsistency

The archive labels this collection `intraday_30m_bars`, but its actual timestamps contain mixed sampling:
- Some sessions have 13 records spaced 30 minutes apart.
- Several sessions have 26 records spaced 15 minutes apart.
- Volume is zero in the archived rows.

Therefore, comparing the first/last fixed number of bars would compare different elapsed time windows. A late-session reversal metric based on those rows would be invalid. It is deliberately not reported or used.

The session-level OHLC range and close-location summaries above are retained as coarse descriptive features only; session coverage and interval inconsistencies still limit confidence.

## 7. Research conclusion

This test did **not** identify a dependable prior-session momentum or reversal signature for Crowd traps:
- Prior-session direction alignment: no meaningful separation.
- Direction-adjusted close location: no meaningful separation.
- Prior-session range: modestly higher in traps, but small sample and not calibrated.
- Intraday late-reversal: not testable reliably with the mixed-interval archive.

The previous audit's realized-volatility observation remains a hypothesis, not a validated filter. The present test does not strengthen it enough to build a combined condition.

## 8. Decision

Do not create a Momentum Trap score, Candle Reversal warning, volatility-adjusted Crowd score, or CE/PE rule from these results.

A proper next-stage study would need consistent, timestamped 5-minute or 15-minute OHLC bars for every event and non-event session, with all valid Crowd slots retained. Any new collection or production data change requires separate explicit approval.

No production code, dashboard, score, gauge, schedules, scan frequency, Google Trends calls, or retention behaviour were changed.
