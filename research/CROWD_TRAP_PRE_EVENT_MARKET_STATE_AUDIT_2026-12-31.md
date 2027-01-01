# Crowd Trap × Pre-Event NIFTY Market State — Offline Audit

**Date:** 2026-12-31  
**Status:** Exploratory, descriptive only; no predictive model or trading rule.  
**Sources:** Existing `crowd_events.json` and official NSE `nse_index_close_archive.json` on main. No new market-data calls, scans, or production edits.

## 1. Research question

Before an extreme crowd event is recorded, do recent NIFTY trend, realized volatility, or India VIX differ between events that later follow the crowd direction and events labelled traps?

The purpose is to see whether the existing crowd-trap labels may be conditional on the market's prior state—not to create a live signal.

## 2. Matching and feature method

- Start with the 37 resolved daily crowd events.
- Match each event date exactly to the official NSE daily index-close archive.
- Five event dates could not be matched: 2026-10-20, 2026-11-29, 2026-12-06, 2026-12-20, 2026-12-27.
- Matched sample: 32 events (15 followed, 17 traps).
- Use only completed NIFTY closes strictly before the event date.
- Prior 5-session return: close on the last session before event divided by close five trading intervals earlier, minus one.
- Prior 10-session return: same calculation across ten trading intervals.
- Prior 5-session realized volatility: sample standard deviation of the five daily close-to-close percentage returns ending on the last session before the event.
- India VIX: value on the last available session before the event.
- “Trend aligned” means prior NIFTY return sign matches the crowd direction.

No event-day or post-event price was used to construct these pre-event features. Outcome labels remain the existing archive's next-available-session daily `followed` / `trap` labels.

## 3. Matched sample

| Outcome | n | Median prior 5-session return | Median prior 5-session realized vol | Median prior-session India VIX |
|---|---:|---:|---:|---:|
| Followed | 15 | +1.143% | 0.646% | 15.52 |
| Trap | 17 | +0.455% | 0.792% | 15.50 |

Descriptive reading:
- Trap observations had somewhat higher median prior realized volatility.
- India VIX medians were almost identical.
- Prior 5-session return medians were positive in both groups.
- These are small-sample differences, not statistically validated effects.

## 4. Trend alignment test

| Prior NIFTY trend vs crowd | n | Followed | Trap | Follow-through |
|---|---:|---:|---:|---:|
| 5-session trend aligned | 18 | 9 | 9 | 50.0% |
| 5-session trend opposed | 14 | 6 | 8 | 42.9% |
| 10-session trend aligned | 21 | 10 | 11 | 47.6% |
| 10-session trend opposed | 11 | 5 | 6 | 45.5% |

There is no strong separation. The prior trend being aligned with the crowd did not reliably distinguish followed events from traps in this sample.

## 5. Volatility split — exploratory only

To inspect the higher-volatility tail, use a fixed descriptive cut of prior 5-session realized volatility >=0.90 percentage points. This threshold is not calibrated, optimized, or proposed for production.

| Prior 5-session realized volatility | n | Followed | Trap | Follow-through |
|---|---:|---:|---:|---:|
| >=0.90% | 11 | 3 | 8 | 27.3% |
| <0.90% | 21 | 12 | 9 | 57.1% |

This is the clearest separation in this small matched sample: higher recent realized volatility coincided with more trap labels. But the cut is exploratory, the sample is small, and volatility may be confounded with event clustering, trend regime, or event selection. Do not interpret this as a validated volatility filter.

## 6. India VIX check

Using 15.5 as a simple descriptive split:
- VIX >=15.5: 17 events, 8 followed / 9 traps (47.1% follow-through).
- VIX <15.5: 15 events, 7 followed / 8 traps (46.7% follow-through).

This split shows virtually no difference. India VIX alone did not separate outcomes in this sample.

## 7. What this suggests

A cautious research hypothesis is that **recent realized price volatility may be more informative than the absolute VIX level** when studying whether an extreme crowd reading is followed or trapped. The present archive is far too small to validate that hypothesis.

The current findings do not support:
- A volatility-adjusted crowd score.
- A live “high volatility = trap” warning.
- A buy/sell/CE/PE rule.
- A claim that trend alignment confirms crowd direction.
- Any calibrated probability or accuracy estimate for future events.

## 8. Limitations

1. Only 32 of 37 events matched exact event dates in the NSE close archive.
2. Events are selected extremes, not a random sample of all market days.
3. Event outcomes may overlap in time and are not independent.
4. Five-session realized volatility is a simple close-to-close measure; it ignores intraday range, gaps, and volatility clustering detail.
5. The 0.90% cut is an exploratory descriptive split, not a pre-registered or validated threshold.
6. There is no matched non-extreme crowd control sample.
7. The event archive has daily date precision rather than a reliable exact event-time baseline for these legacy records.
8. No transaction costs, execution, options premium, expiry, drawdown, or risk-adjusted returns are tested.

## Decision

Keep this as a research-only observation: the high realized-volatility subgroup had lower next-session crowd follow-through (3/11) than the lower-volatility subgroup (12/21), while the India VIX split was almost identical. This is a hypothesis for future out-of-sample testing, not a usable signal.

No production files, dashboard, score, gauge, schedule, scan frequency, Google Trends request volume, or data-retention behaviour were changed.
