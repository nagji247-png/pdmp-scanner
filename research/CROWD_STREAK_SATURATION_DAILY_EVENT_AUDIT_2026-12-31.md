# Crowd Streak & Saturation — Daily Extreme Event Audit

**Date:** 2026-12-31  
**Status:** Offline descriptive research only.  
**Input:** Existing main-branch `crowd_events.json`; no new data calls, scans, or production edits.

## Question

When extreme crowd observations repeatedly appear in the same direction, does follow-through weaken as the sequence extends? This tests a narrow version of the Crowd Streak / possible saturation hypothesis.

## 1. Method and critical definition

- Use the 37 resolved records only; exclude the one pending record.
- Sort by archive date.
- A **recorded-direction run** is a sequence of adjacent records in this event archive with the same `direction`. A change in direction starts a new run.
- Run length counts recorded extreme-event rows, **not consecutive trading sessions**. The archive does not store all non-extreme sessions or all valid daily observations.
- The stored outcome is the next-available-session daily NIFTY direction: `followed` or `trap`.

This is a sequence-of-recorded-extremes diagnostic, not a continuous crowd-state replay.

## 2. Overall sequence structure

- Resolved events: 37.
- Recorded-direction runs: 15.
- Short runs (1–2 event records): 9 runs, 13 events.
- Longer runs (3+ event records): 6 runs, 24 events.

| Run size | Runs | Events | Followed | Trap | Follow-through |
|---|---:|---:|---:|---:|---:|
| 1–2 records | 9 | 13 | 5 | 8 | 38.5% |
| 3+ records | 6 | 24 | 12 | 12 | 50.0% |
| **All** | **15** | **37** | **17** | **20** | **45.9%** |

The longer recorded runs did **not** show weaker follow-through in this sample. This contradicts a simple claim that repeated same-direction extremes automatically mean crowd saturation or a higher trap rate.

## 3. Position within a recorded run

| Position | n | Followed | Trap | Follow-through |
|---|---:|---:|---:|---:|
| First event in run | 15 | 6 | 9 | 40.0% |
| Second event in run | 10 | 6 | 4 | 60.0% |
| Third or later event | 12 | 5 | 7 | 41.7% |

There is no clean monotonic deterioration as a run progresses. The second-event result is higher, while third-and-later is lower; samples are small and events are not independent.

## 4. Longest recorded run

The longest run contains eight bullish event records from 2026-12-08 through 2026-12-21:
- 4 followed;
- 4 traps;
- crowd_pct average 88.4.

This run spans 13 calendar days. The gaps between recorded event dates include 6 days and 2 days. Therefore, it must not be described as eight consecutive trading sessions of uninterrupted bullish crowd pressure. It is eight bullish extreme records with no opposite-direction extreme record inserted between them.

## 5. Interpretation

What the archive supports:
- Same-direction extreme records cluster into 15 recorded runs.
- Longer runs (3+ records) had 12/24 follow-through, exactly 50%.
- Shorter runs had 5/13 follow-through, 38.5%.
- The second recorded event within a run did not show lower follow-through than the first in this sample.

What it does not support:
- A crowd-streak saturation score.
- A rule to fade the third, fourth, or later event.
- A conclusion that the crowd is becoming exhausted.
- A statement that repeated events are consecutive valid scheduled observations.
- Any calibrated trap probability or tradable edge.

## 6. Why the test is limited

1. **Missing non-extreme observations:** the event archive records extremes only. The run can hide missing, ordinary, or failed observation days.
2. **Outcome overlap:** each event uses next-available-session daily direction. Adjacent event outcomes can refer to overlapping market regimes and are not independent.
3. **Small sample:** only 37 resolved events and six runs of length 3+.
4. **Direction imbalance:** 24 bullish and 13 bearish records.
5. **Threshold selection:** all events were selected by the existing extreme threshold.
6. **No market-state controls:** no matched neutral/non-extreme sequence exists.
7. **No execution model:** no intraday entry, stop, target, options premium, costs, or risk-adjusted returns.

## 7. Research decision

Do not implement Crowd Streak or Saturation as a score or warning yet. The current data does not show that longer recorded runs reliably increase trap risk.

A meaningful next test requires every valid scheduled/daily observation—including non-extreme readings—with explicit missing/failure markers and comparable source basis. Until that is explicitly approved and available, continue only with offline audits of existing archives.

No production code, dashboard, score, gauge, schedule, scan frequency, Google Trends request volume, or data-retention behaviour was changed.
