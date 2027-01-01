# Crowd Trap Prediction — Existing Daily Event Archive Audit

**Date:** 2026-12-31  
**Status:** Offline descriptive research; not a trading rule.  
**Source:** Existing main-branch `crowd_events.json` only. No new scans, provider calls, or production edits.

## Question

Does the existing daily extreme-crowd archive show a stable relationship between crowd-extreme intensity and next-available-session NIFTY direction? Can it support a crowd-trap warning?

## 1. Dataset and outcome

The archive contains 38 records: 37 resolved events and 1 pending event, covering 2026-10-20 through 2026-12-31. The 37 resolved events contain 24 bullish and 13 bearish observations.

The stored outcome labels are:
- `followed`: next available NIFTY daily return was in the crowd direction;
- `trap`: next available NIFTY daily return was against the crowd direction.

This is a next-available-session daily outcome, not an intraday entry/exit result. It is not an options P&L test. Events are selected by the existing extreme threshold (bullish crowd_pct >=70, bearish crowd_pct <=30); there is no non-extreme control group.

## 2. Overall result

| Directional event | n | Followed | Trap | Follow-through |
|---|---:|---:|---:|---:|
| Bullish | 24 | 12 | 12 | 50.0% |
| Bearish | 13 | 5 | 8 | 38.5% |
| **All resolved** | **37** | **17** | **20** | **45.9%** |

For the overall 17/37 follow-through rate, the approximate 95% Wilson interval is 31.0%–61.6%. The interval is wide and includes 50%; this small sample does not establish a reliable directional or contrarian edge.

## 3. Exploratory intensity slices

For bullish events, the stored crowd_pct is grouped into ranges. For bearish events, lower crowd_pct represents stronger bearishness.

| Slice | n | Followed | Trap | Follow-through |
|---|---:|---:|---:|---:|
| Bearish, crowd_pct <=20 | 6 | 3 | 3 | 50.0% |
| Bearish, crowd_pct >20 to 30 | 7 | 2 | 5 | 28.6% |
| Bullish, 70 to <80 | 5 | 5 | 0 | 100.0% |
| Bullish, 80 to <90 | 3 | 2 | 1 | 66.7% |
| Bullish, >=90 | 16 | 5 | 11 | 31.3% |

This is not a monotonic intensity relationship. The 70–80 bullish slice is 5/5 followed, while the >=90 bullish slice is only 5/16 followed. But the 5-event and 3-event subgroups are far too small, and all records are threshold-selected. The pattern is a hypothesis to test, not evidence that 70–80 is a better entry band or that >=90 should be faded.

## 4. What can and cannot be inferred

### Supported descriptive observations
- 20 of 37 resolved extreme events were labelled traps (54.1%).
- Bullish events split evenly, 12 followed and 12 traps.
- Bearish events had 5 followed and 8 traps.
- The strongest bullish crowd_pct bucket (>=90) had 11 traps among 16 events in this sample.

### Not supported
- A profitable contrarian strategy.
- A calibrated trap probability or confidence score.
- A claim that extreme bullishness should be sold or extreme bearishness bought.
- A universal crowd_pct threshold.
- A conclusion about FOMO, Panic, Exhaustion, or Capitulation; the daily archive does not retain the full activity/acceleration/breadth/persistence sequence.
- A causal relationship between crowd mood and next-session return.

## 5. Bias and data-quality risks

1. **Small selected sample:** 37 resolved observations, all drawn from preselected extremes.
2. **No neutral/non-extreme control:** the archive cannot compare extreme events with ordinary crowd conditions.
3. **Event clustering:** adjacent calendar sessions and repeated directional regimes may not be independent observations.
4. **Outcome simplification:** only next available daily direction is counted; magnitude, intraday path, volatility, drawdown, and costs are not reflected in the label.
5. **Unequal direction sample:** 24 bullish versus 13 bearish.
6. **No tradable execution model:** no entry timestamp/price, stop, target, slippage, brokerage, option premium, expiry, or risk-adjusted return.
7. **Legacy vs fresh source distinctions:** this daily event archive is not interchangeable with the fresh intraday Trends event archive.

## 6. Next research test

Using existing archived data only:
1. Reconstruct event chronology and flag adjacent/overlapping regimes.
2. Report outcomes by predeclared intensity bands without tuning thresholds to these outcomes.
3. Where reliable timestamps and bars exist, keep intraday follow-through as a separate event study.
4. Do not call a subgroup predictive unless it survives a later time-ordered holdout and a matched non-extreme baseline.
5. Keep sample size, uncertainty intervals, and missingness visible in every result.

A proper neutral control cannot be manufactured from absent records. No new data collection is proposed here.

## Decision

The archive supports a descriptive finding: 20/37 extreme events were traps under its next-session daily rule. It does not support a reliable prediction score or trade. The apparent weaker follow-through among >=90 bullish readings is exploratory only.

No production code, dashboard, score, gauge, schedule, scan frequency, Google Trends request volume, or data-retention behaviour was changed.
