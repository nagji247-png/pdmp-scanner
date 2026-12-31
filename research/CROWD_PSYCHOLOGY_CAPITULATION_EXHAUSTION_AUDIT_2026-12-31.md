# Capitulation & Crowd Exhaustion: Historical Feasibility Audit

**Date:** 2026-12-31  
**Scope:** Offline audit of existing archives only. No external provider calls, new scans, or production changes.  
**Status:** Research feasibility assessment; no score calibrated.

## Executive conclusion

The current archive cannot reliably identify Capitulation or Crowd Exhaustion. It stores only selected extreme Trends events, not the full sequence of valid observations needed to establish that crowd activity first expanded, then weakened, and finally surrendered or reversed.

The archive can support limited descriptive checks of extreme-event follow-through, already documented separately. It cannot establish a genuine exhaustion sequence, distinguish exhaustion from ordinary fading interest, or prove capitulation.

**No numeric Capitulation or Exhaustion score should be produced from the current data.**

## 1. What the concepts must mean

These concepts must not be collapsed into one label:

- **Crowd Exhaustion:** directional crowd activity loses intensity, breadth, and persistence after a previously elevated phase. It describes the fading of participation/conviction, not necessarily a market reversal.
- **Capitulation:** a stronger event in which one-sided participants appear to give up or exit under stress. It needs evidence of unusually intense one-sided activity and a subsequent observable change in positioning/participation. Search interest alone cannot prove forced exits.
- **Price reversal:** a separate market outcome. Price must remain outside the psychology score and be used only to test confirmation, divergence, or subsequent follow-through.

A fall in bearish search share by itself is not capitulation. It could be reduced attention, a changed query mix, low absolute search volume, missing data, or a failed observation.

## 2. Available archive and integrity checks

### Existing history

- `crowd_mood_history.json` contains 86 event rows, 47 fresh `now_1d_anchor_relative` rows, 39 unique market dates, 6,567 price snapshots, and 559 NIFTY 30-minute bars.
- Fresh event rows are selected extreme events only: 32 `EXTREME_BULLISH` and 15 `EXTREME_BEARISH`.
- There is no complete archive of all successful Trends slots, no reliable non-extreme control series, and no full per-query activity history.
- The 30-minute bar history is NIFTY-only. It does not provide equivalent intraday follow-through history for SENSEX or BANKNIFTY.
- CLIENT participant OI is daily, market-wide aggregate data. It is not index-specific and does not identify which participant subgroup opened, closed, hedged, or was forced to liquidate a position.

### Timestamp and event-sequence limitations

Across the 47 fresh event rows:

- 21 rows have a `market_date` different from the calendar date in `captured_at_utc`.
- Capture-to-source timestamp lag has a median of 6 minutes, a maximum of 231 minutes, and 8 rows above 60 minutes.
- 4 rows have a negative capture-minus-source lag (the source timestamp is later than the capture timestamp).
- 3 source timestamps are duplicated across multiple event rows.

These observations do not automatically make every event invalid, but they show that event rows cannot simply be treated as a clean, equally spaced intraday sequence. A sequence model must use the actual source timestamp, enforce freshness and ordering, and deduplicate repeated source observations. Market-date labels alone are insufficient.

## 3. Why current data cannot establish exhaustion

To identify exhaustion, the research needs a comparable sequence such as:

1. High absolute directional activity.
2. Expansion in the number of active directional terms.
3. Persistence across multiple successful, comparable slots.
4. A measurable decline in absolute activity and breadth.
5. Confirmation that the decline is not caused by a missing/failed slot, a query-set change, or a low-activity floor effect.

The current event archive only records extremes. If a later slot is absent, it is impossible to know whether the crowd became neutral, activity faded, the scheduled scan failed, or the reading was never archived. That missingness makes the essential exhaustion transition unobservable.

The current event rows also do not retain all per-term values, absolute bull/bear sums, and active-term breadth for every slot. Percentages alone cannot reliably distinguish a true decline in one side from a relative-share change caused by the other side moving.

## 4. Why current data cannot establish capitulation

Capitulation requires more than extreme bearish sentiment. Stronger evidence would include a stress event, broad and sustained bearish participation, a subsequent contraction/exit in relevant positions, and a time-ordered response.

The available CLIENT participant OI snapshots are daily aggregates. They do not provide:
- individual trader or cohort-level exits;
- whether positions were opened or closed intraday;
- whether a change reflects long liquidation, short covering, expiry, rollover, or hedging;
- index-specific attribution for NIFTY, SENSEX, and BANKNIFTY;
- a direct measure of forced liquidation.

A fall in CLIENT net exposure alone would therefore be ambiguous and must not be labelled capitulation.

## 5. Research-only candidate design

### Crowd Exhaustion candidate components

All components should be calibrated from historical distributions, not fixed from a few examples:

1. **Activity decay:** decline in absolute directional search activity from a previously elevated level.
2. **Breadth contraction:** reduction in the count/share of directional terms above a predeclared meaningful activity floor.
3. **Persistence loss:** consecutive comparable successful slots showing weakening activity; failed or missing slots break the sequence.
4. **Prior build-up requirement:** do not call exhaustion unless a genuine earlier high-activity phase was observed.

A low-activity state must not score as exhaustion simply because it is low. There must be a measured prior build-up and a subsequent decay.

### Capitulation candidate gates

Capitulation should remain a separate, higher-evidence research hypothesis. At minimum it would require:
- a validated stress/pressure episode;
- broad, persistent one-sided crowd activity;
- time-aligned position reduction or other credible exit evidence;
- a subsequent stabilization/absorption phase;
- independent historical validation against non-capitulation controls.

Search activity and aggregate participant OI alone are insufficient to confirm forced exits.

## 6. Price handling

Price must remain excluded from both psychology scores. After a psychology event is independently defined, NIFTY price bars may be used as an outcome layer to examine:
- whether directional follow-through weakens;
- whether price stabilizes;
- whether a reversal follows;
- whether the same pattern persists across multiple horizons.

The existing 30-minute study is small, selected, and NIFTY-only. It is not a substitute for a properly archived exhaustion sequence or a neutral control group.

## 7. Minimum archive needed for future testing

For every valid scheduled Trends slot, retain:
- exact source timestamp and capture timestamp;
- market session date and scheduled slot ID;
- query-set version and comparison basis;
- all 35 term values (or lossless compact representation);
- absolute bullish and bearish sums;
- meaningful active-term breadth on both sides;
- explicit success, failure, stale, or missing state;
- freshness and coverage metadata.

For positioning, retain daily participant records with source provenance and compare changes without assigning market-wide CLIENT totals to individual indices. If intraday capitulation is a goal, daily EOD snapshots are not sufficient.

Keep all valid non-extreme slots so that true neutral/control observations can be distinguished from missing data.

## Decision

- **Crowd Exhaustion:** not testable with sufficient reliability from the current event-only archive.
- **Capitulation:** not testable; no direct evidence of forced exits or time-aligned position liquidation.
- **Price reversal:** a separate outcome study only; not part of either psychology score.
- **Production:** no changes. No dashboard edits, score changes, new data collection, scans, Google Trends calls, retries, polling, or schedule changes.
