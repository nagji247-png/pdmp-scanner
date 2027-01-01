# Historical Trends-to-Price Timestamp Alignment Feasibility Audit (2027-01-01)

**Branch:** `research/crowd-psychology-engine-spec`  
**Archive inspected:** `crowd_mood_history.json`, current research-branch snapshot (schema v1; 86 event rows, 6,564 price snapshots, 559 NIFTY intraday bars).  
**Purpose:** Determine how many already-archived fresh extreme Trends events can be aligned to subsequent same-session NIFTY bars without crossing overnight gaps or using bars that began before the reading.  
**Restrictions:** Read-only audit. No new Trends request, scan, provider call, production edit, dashboard edit, schedule change, or PR merge.

## 1. Raw archive inventory

- 47 fresh `now_1d_anchor_relative` extreme event rows.
- 39 distinct market dates represented.
- 6,564 price snapshot rows, but the inspected snapshots are closing/previous-close quotes with `quote_timestamp_utc = null` and `intraday_eligible = false`; they are not valid intraday event anchors.
- 559 NIFTY intraday bars.
- No archived Non-Extreme control readings in the current schema-v1 archive.
- Intraday bars exist only for NIFTY, not synchronized SENSEX or BANKNIFTY.
- Stored bar volume is zero and must not be treated as traded-volume confirmation.

## 2. Timestamp alignment method

For each fresh event:
1. Use `trends_source_timestamp_utc`, not the later scan capture time.
2. Consider only NIFTY bars on the event's `market_date`.
3. Exclude any bar whose start is earlier than the Trends source timestamp.
4. Require the first eligible bar to start within 30 minutes of the source timestamp.
5. Require the source timestamp and forward horizon to remain inside the same regular market session (09:15–15:30 IST).
6. For the strict 30-minute series, require all consecutive bar-start intervals on that date to equal 30 minutes.
7. Anchor forward horizons to the first eligible bar's start (the first observable price-response entry point), not to the Trends source timestamp. Count a horizon only when a bar ends exactly at first eligible bar start + 30/60/120/240 minutes and before the same session closes.

This is deliberately stricter than simply finding any later bar on the same calendar date. Events published after the close cannot be evaluated against the next session as if it were an immediate 30-minute response.

## 3. Coverage result

Of the 47 fresh extreme event rows:
- 14 source timestamps fell within the regular-session clock window; this includes calendar dates without archived bars, so it is not the final usable count.
- 11 had a same-date first bar beginning within 30 minutes of the source timestamp.
- One of those 11 dates had non-30-minute cadence and was excluded by the strict 30-minute gate.
- **10 events pass the strict 30-minute timestamp/cadence gate.**

Strict same-session forward-horizon coverage among those 10, recalculated with horizons anchored to the first eligible bar start:
| Horizon | Events with eligible bar outcome |
|---|---:|
| 30 minutes | 10 |
| 60 minutes | 10 |
| 120 minutes | 9 |
| 240 minutes | 4 |

The remaining 37 of 47 event rows are not eligible for this strict same-session intraday comparison: many source timestamps are outside regular market hours, some dates have no same-date bars, and some first bars are too far after the source reading. Do not roll those events into the next session's first bar and label the result a 30/60-minute response.

## 4. Why the old archive cannot support the intended comparison

Even the 10 strict-alignment events are not a valid test of Extreme vs Non-Extreme:
- All 10 are extreme events; there is no Non-Extreme control group.
- Direction is heavily imbalanced: 8 Extreme Bullish and 2 Extreme Bearish.
- The sample is too small for reliable inference, especially at 120/240 minutes.
- Repeated observations and date clustering further reduce effective sample size.
- Only NIFTY has a synchronized bar series; there is no cross-index comparison.
- Price snapshots are previous-close records and cannot repair missing intraday anchors.

Therefore, do not calculate a headline hit rate, significance claim, or trading edge from these 10 observations. At most, they are candidates for a carefully labelled exploratory case review, not a backtest result.

## 5. Required data gates before any future backtest

A reading is eligible for an intraday response test only if all are true:
- validated fresh `now_1d` Trends source timestamp is timezone-aware;
- source timestamp is within the same regular session as the outcome bars;
- first eligible bar begins after the source timestamp and within a predeclared maximum delay;
- bar cadence is verified as exactly 30 minutes for the selected series;
- the full horizon is available before session close;
- the index series and source timestamp refer to the same market session;
- the observation is unique by source timestamp + basis + keyword-set version.

Maintain separate exclusion counts for: after-hours, no same-date bars, first-bar delay too long, irregular cadence, insufficient remaining session, missing source timestamp, and duplicate source reading.

For any future 7/14/22-day research window, report actual eligible observation counts rather than assuming the nominal number of calendar days supplies enough samples. Do not silently convert after-hours readings into next-session intraday events.

## 6. Automated validation prototype (research branch only)\n\nA pure helper, `validate_trend_bar_alignment`, and focused unit tests were added to `crowd_mood_intraday.py` and `tests/test_crowd_mood_intraday.py`. The helper performs no fetch, archive mutation, score change, or production write. It also rejects timezone-naive source/capture timestamps and rejects a Trends source timestamp later than its archive capture time. It returns a machine-readable eligibility reason and independent 30/60/120/240-minute coverage flags. Forward horizons begin at the first eligible bar start so the source-to-first-bar delay is not incorrectly counted as part of the market-response window.\n\nThe current archive was replayed against this strict contract: 47 anchor-relative extreme rows; 10 pass; 8 bullish and 2 bearish. Horizon coverage is 10/10/9/4 for 30/60/120/240 minutes. The schema-v1 archive still has no Non-Extreme controls, so this does not create a predictive comparison. The prototype is not wired into the production scan and does not activate schema-v2 collection.\n\n## 7. Decision

**Current historical archive: insufficient for an Extreme vs Non-Extreme predictive comparison.** The strict same-session extreme-only candidate set is just 10 events, and the control group is empty.

The most important practical improvement is not a more complex formula. It is preserving every valid fresh Trends reading (including Non-Extreme) with its true source timestamp, then matching it to verified same-session price bars. The schema-v2 archive prototype on this research branch addresses the missing control-observation persistence, but it is not active in production and must not be represented as collecting data yet.
