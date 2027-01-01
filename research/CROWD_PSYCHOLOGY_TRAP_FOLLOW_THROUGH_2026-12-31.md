# Extreme Crowd Event → NIFTY 30-Minute Follow-Through Study

**Audit date:** 2026-12-31  
**Inputs:** Existing `crowd_mood_history.json` only. Offline analysis; no new provider calls or scans.

## Question

After a fresh archived extreme Trends event, did NIFTY continue in the crowd's direction over the next 30-minute bars, or move against it?

## Event and entry rules

1. Keep only fresh events with basis `now_1d_anchor_relative` and mood `EXTREME_BULLISH` or `EXTREME_BEARISH`.
2. Use the event's `captured_at_utc` as the information-available timestamp.
3. Find the first archived NIFTY 30-minute bar whose **start** is at or after the capture timestamp. This avoids using a bar that began before the signal was available.
4. If multiple events map to the exact same first eligible bar start, retain the latest captured event only. This avoids duplicate counting of the same entry bar.
5. Use that bar's open as the hypothetical reference price. Measure close-to-open return over 1, 2, 4 and 8 consecutive archived 30-minute bars. Positive return follows bullish crowd; negative return follows bearish crowd. Zero return is not counted as follow-through.

## Results

47 fresh extreme event rows were present. After aligning by the first eligible bar and removing duplicate entry-bar starts, **30 distinct entry observations** remained: 20 bullish and 10 bearish.

| Forward horizon | Follow-through | Against crowd | Follow-through rate |
|---|---:|---:|---:|
| 1 × 30m bar | 14 | 16 | 46.7% |
| 2 × 30m bars | 10 | 20 | 33.3% |
| 4 × 30m bars | 13 | 17 | 43.3% |
| 8 × 30m bars | 13 | 17 | 43.3% |

### By crowd direction

| Event type | Observations | Follow after 1 bar | Follow after 4 bars | Follow after 8 bars |
|---|---:|---:|---:|---:|
| Extreme bullish | 20 | 10 | 8 | 11 |
| Extreme bearish | 10 | 4 | 5 | 2 |

## Interpretation

- In this small selected sample, follow-through was below 50% at all four horizons; the lowest was 33.3% after two bars.
- The bearish-event subset showed particularly weak follow-through at the 8-bar horizon (2 of 10), but ten observations are far too few for a dependable conclusion.
- This does **not** prove a contrarian edge. The sample contains only archived extreme events, has overlapping market regimes and adjacent dates, and has no matched non-extreme control sample.
- The result is sensitive to the event/entry definition and to the limited, irregularly retained NIFTY bar history. It does not include transaction costs, slippage, options premium, expiry effects or risk-adjusted returns.
- These are event-study observations, not a validated trading strategy and not an intraday forecast.

## Decision

Keep **Crowd Trap Watch** as a research candidate only. Do not turn extreme bullish into an automatic sell or extreme bearish into an automatic buy. A valid next test needs a continuous archived signal series, a predeclared entry rule, a matched non-extreme baseline, non-overlapping event windows and out-of-sample validation.

No production code, dashboard, score, existing gauge, schedule, scan frequency or Google Trends request volume was changed.
