# Crowd Psychology State Replay Audit — 2026-12-31

**Status:** Offline replay-feasibility audit; research only.  
**Source scope:** Previously audited repository archives and research reports only. No provider calls, scans, new collection, or production modifications.

## Executive result

The existing archive does not support a faithful chronological replay of the proposed Crowd Psychology State Machine. It stores selected extreme Trends events, not every valid scheduled observation. The missing observations are essential to identify QUIET, BUILDING, transitions into/out of pressure, and EXHAUSTION.

The available extreme-event records can be described as isolated extreme-attention observations. They cannot retrospectively be promoted to confirmed FOMO/PANIC PRESSURE because the complete per-slot intensity, acceleration, breadth, and persistence sequence is not retained.

**Validated full state transitions from the current archive: 0.** This means zero transitions can be verified with all required evidence; it does not mean no transitions occurred in the market.

## 1. Available evidence

From the existing archive inventory and prior offline audits:

- 47 fresh now_1d_anchor_relative extreme-event rows.
- 39 unique market dates after collapsing multiple events on the same market date.
- 32 EXTREME_BULLISH rows and 15 EXTREME_BEARISH rows.
- 6,567 price snapshots.
- 559 NIFTY-only 30-minute bars.
- 425 daily CLIENT participant OI records in the separately audited participant archive.

The 47 event rows are selected extremes. They are not a continuous time series of every successful Trends slot. The 30-minute bars are NIFTY-only and are outcome data, not psychology-state inputs.

## 2. Replay eligibility by state

| State / transition | Replay result | Reason |
|---|---|---|
| INSUFFICIENT / BROKEN SERIES | Detectable as a data-quality limitation, not as a market state | Missing observations and timestamp integrity problems are known |
| QUIET / THIN | Not replayable | Non-extreme valid slots and full activity totals are not archived |
| BUILDING | Not replayable | No continuous comparable absolute activity and breadth sequence |
| FOMO / PANIC PRESSURE | Not confirmable | Extreme event label exists, but full intensity, acceleration, breadth and persistence gates cannot be reconstructed |
| CROWDED | Not replayable | Requires elevated activity persisting after acceleration cools |
| EXHAUSTION WATCH | Not replayable | Requires a verified prior elevated phase followed by valid consecutive decay observations |
| CAPITULATION CANDIDATE | Not measurable | CLIENT aggregate OI cannot prove time-aligned exits or forced liquidation |
| RESET / COOLING | Not replayable | Requires a complete valid sequence returning toward baseline |

## 3. What the extreme-event rows do establish

They establish that the archive recorded selected extreme directional-attention events:
- 32 bullish extreme rows;
- 15 bearish extreme rows;
- 39 distinct market dates represented.

They do not establish:
- whether the activity was high in absolute terms or only high relative to the other side;
- whether activity was accelerating or decelerating;
- how many directional terms were meaningfully active at each scheduled slot;
- whether the extreme condition persisted across consecutive comparable slots;
- whether an apparent decline was real or caused by an unrecorded/failed slot;
- whether an extreme event was followed by a valid CROWDED or EXHAUSTION state.

Therefore these rows must remain labelled EXTREME_ATTENTION_EVENT, not confirmed FOMO, PANIC, CROWDED, or EXHAUSTION.

## 4. Timestamp integrity caveat

The prior audit of the 47 fresh rows found:
- 21 rows where market_date differs from the calendar date in captured_at_utc;
- capture-to-source timestamp lag median 6 minutes and maximum 231 minutes;
- 8 rows with lag greater than 60 minutes;
- 4 negative capture-minus-source lags;
- 3 duplicated source timestamps.

A strict replay must order by validated source timestamp, apply a predeclared freshness rule, deduplicate repeated source observations, and reject incompatible or invalid sequence points. Market-date ordering alone is not sufficient.

## 5. Cross-channel replay

The existing Trends/CLIENT match contains 26 matched dates from 39 unique fresh Trends event dates. It is an exploratory daily match only:
- CLIENT is market-wide aggregate, not index-specific;
- Trends and CLIENT timestamps are not guaranteed to be simultaneous;
- CE/PE and Futures are related measures from the same participant-report family;
- the sample is selected on extreme Trends events.

It cannot validate a full Herd Synchronization or Belief–Position Gap state sequence. These remain cross-channel diagnostics, not lifecycle states.

## 6. Price outcome data must stay separate

The archived NIFTY 30-minute bars may support separate outcome studies after an event timestamp is frozen. They must not be used to infer or revise the psychology state itself. No SENSEX or BANKNIFTY intraday state replay can be claimed from the NIFTY-only bar archive.

## 7. Replay conclusion

| Audit question | Finding |
|---|---|
| Can QUIET -> BUILDING be replayed? | No |
| Can BUILDING -> FOMO/PANIC be verified? | No |
| Can PRESSURE -> CROWDED be verified? | No |
| Can CROWDED -> EXHAUSTION be verified? | No |
| Can EXHAUSTION -> RESET be verified? | No |
| Can CAPITULATION be verified? | No |
| Can isolated extreme-attention events be counted? | Yes: 47 rows, 39 unique market dates |

No numeric state score, transition rate, duration, or state accuracy should be reported from this archive. Any such number would imply a continuous observation history that does not exist.

## Decision and boundaries

Keep the state machine as a research specification. Keep the 47 archived extreme rows as isolated event observations. Do not fill missing slots, infer QUIET from missing events, or treat an extreme label as confirmed FOMO/PANIC.

No production code, dashboard/UI, gauges, PDMP score, schedule, scan frequency, Google Trends request volume, retries, or data retention was changed. Any future collection or retention proposal requires explicit approval.
