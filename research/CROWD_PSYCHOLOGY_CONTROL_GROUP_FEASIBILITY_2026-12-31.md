# Crowd Psychology Control-Group Feasibility Audit

**Audit date:** 2026-12-31  
**Scope:** Existing repository archives only. No new provider calls, scans, polling, or production changes.

## Question

Can the existing archive support a valid comparison between Extreme Crowd events and ordinary/neutral Crowd conditions?

## Finding

**Not yet.** The archive supports an event-conditioned NIFTY follow-through description, but it does not contain a continuous time series of Crowd states from which a trustworthy non-extreme control group can be identified.

## What is actually archived

- `crowd_mood_history.json` contains fresh `now_1d_anchor_relative` event rows when an extreme event was recorded, plus legacy daily-only rows.
- Fresh extreme events are event-triggered records, not a complete log of every scheduled Trends slot.
- The archive does not preserve every slot's full 35-query response, absolute bullish and bearish activity sums, coverage/non-zero counts, or a timestamped neutral/non-extreme state.
- The available NIFTY 30-minute bar archive is sparse/irregular relative to a continuous market-bar history. It can support the prior exploratory event alignment, but it does not repair the missing Crowd labels.

## Why "no event" is not a valid neutral label

An absent extreme-event row can mean any of the following:
1. Crowd state was genuinely non-extreme.
2. A scheduled Trends slot was not captured or failed.
3. The slot was captured but did not pass the event-storage threshold.
4. The underlying archive retained only the extreme event and discarded the ordinary reading.

These states are observationally different. Treating all absent rows as neutral would create label error and could bias the control-group result.

## What can and cannot be claimed now

| Proposed comparison | Status | Reason |
|---|---|---|
| Extreme events vs confirmed neutral Crowd slots | Not testable | Complete slot-level Crowd history is missing |
| Extreme events vs dates with no archived extreme event | Descriptive only | "No archived event" is not proof of neutral Crowd |
| Extreme-event returns vs unconditional NIFTY bar returns | Possible as a market baseline, but not a Crowd control | Measures ordinary market drift, not ordinary Crowd psychology |
| FOMO/Panic threshold calibration | Not testable robustly | Missing continuous absolute activity and coverage history |
| Out-of-sample Crowd Trap validation | Not ready | Too few distinct event observations and no continuous labels |

## Correct next data design

For each existing scheduled Trends slot, archive one immutable row, whether extreme or not:
- capture timestamp and source timestamp;
- all 35 query values (or a lossless compact representation);
- bullish, bearish and neutral counts;
- absolute bullish and bearish sums;
- non-zero counts and valid-coverage counts by side;
- normalized directional share and its exact calculation basis;
- explicit state: `EXTREME_BULLISH`, `EXTREME_BEARISH`, `NON_EXTREME`, or `INVALID/INSUFFICIENT`;
- source/error/validation metadata.

Only a valid `NON_EXTREME` slot may be used as a non-extreme Crowd control. `INVALID/INSUFFICIENT` must never be relabelled neutral.

## Pre-registered comparison once history exists

1. Match each extreme observation to valid non-extreme observations from the same time-of-day slot and comparable volatility regime.
2. Use the same information-available timestamp and the same first eligible bar rule for both groups.
3. Prevent overlapping forward-return windows, or cluster uncertainty by market date.
4. Compare follow-through rate, signed return, absolute return and adverse excursion at 1/2/4/8 bars.
5. Report sample counts and confidence intervals; do not interpret a small percentage difference as an edge.
6. Keep a later chronological holdout untouched until the comparison rules are frozen.

## Decision

Do **not** publish an "Extreme vs Normal Crowd" win-rate comparison from the current archive. The honest result is that the Crowd control group is not identifiable. An unconditional market-bar benchmark may be studied separately, but it must be named exactly that and must not be presented as a neutral-Crowd baseline.

No production code, dashboard/UI, score, existing gauge, scan schedule, scan frequency, Google Trends request volume, or data collection behavior was changed.
