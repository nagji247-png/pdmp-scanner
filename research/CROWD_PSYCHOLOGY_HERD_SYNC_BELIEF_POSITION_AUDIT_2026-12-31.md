# Herd Synchronization & Belief–Position Gap: Historical Proxy Audit

**Date:** 2026-12-31  
**Scope:** Offline research only; existing repository snapshots; no provider calls or production changes.  
**Status:** Exploratory, not a validated signal.

## Executive finding

The archive supports a narrow same-date comparison between fresh extreme Google Trends events and market-wide CLIENT participant positioning. It does **not** support a reliable Herd Synchronization score or a tradable Belief–Position Gap signal.

Using one latest fresh `now_1d_anchor_relative` Trends event per market date and matching it to the same-date NSE participant-wise OI record:

- 39 unique fresh Trends event dates were available.
- 26 dates had a matching CLIENT participant record.
- The matched sample contained 19 bullish-direction Trends dates and 7 bearish-direction dates.
- CLIENT index-futures positioning was net long on all 26 matched dates. Consequently, its raw sign matched Trends on 19/26 dates (73.1%) and opposed it on 7/26 (all seven bearish-Trends dates). This is **not** evidence of independent crowd synchronization: the futures proxy never switched bearish in this selected sample.
- The CLIENT CE/PE long-share proxy matched Trends on 16/26 dates (61.5%) and opposed it on 10/26 (38.5%). Its directional margin was usually small; applying a ±5 percentage-point neutral band to the CLIENT CE/PE proxy leaves only 11/26 dates with a directional CLIENT reading, of which 5 matched and 6 opposed.

These are descriptive counts from an event-selected, incomplete sample. They are not predictive accuracy, statistical validation, or evidence of a contrarian edge.

## Data and matching method

### Source inventory

- `participant_oi_history.json`: 425 daily NSE participant-wise OI records, from 2025-04-09 through 2026-12-31. The file marks its backfill as partial.
- `crowd_mood_history.json`: 47 fresh `now_1d_anchor_relative` event rows, representing 39 unique market dates, plus legacy daily-only rows.
- Only fresh Trends events with a numeric `directional_bull_share_pct` were used.
- For dates with multiple fresh events, the latest `captured_at_utc` row was retained.
- Participant positioning was joined on the exact `market_date`; no forward-fill or nearest-date substitution was used.

### Proxies

1. **Trends directional balance:** `directional_bull_share_pct - 50`. Positive means bullish-side share above 50; negative means below 50.
2. **CLIENT CE/PE long-share proxy:** `100 × index_call_long / (index_call_long + index_put_long) - 50`. This compares CLIENT call-long quantity with put-long quantity. It is not net option delta, not option-writing pressure, and not a direct measure of bullish/bearish exposure.
3. **CLIENT index-futures long-share proxy:** `100 × future_index_long / (future_index_long + future_index_short) - 50`.
4. **CLIENT index-futures net:** `future_index_long - future_index_short`. Its sign is mathematically equivalent to the futures long-share proxy's sign, so it is not an independent confirmation channel.

## Results

| Comparison | Matched dates | Same-side | Opposite-side | Interpretation |
|---|---:|---:|---:|---|
| Trends vs CLIENT CE/PE long-share | 26 | 16 (61.5%) | 10 (38.5%) | Weak descriptive alignment; proxy is close to its 50% midpoint on most dates |
| Trends vs CLIENT index-futures long-share | 26 | 19 (73.1%) | 7 (26.9%) | All 26 futures readings were net-long; all 7 bearish Trends dates opposed futures |
| Trends vs CLIENT index-futures net sign | 26 | 19 (73.1%) | 7 (26.9%) | Same information as futures long-share sign; do not count as another component |

### Neutral-band sensitivity

The CLIENT CE/PE proxy's deviation from 50% is small. A predeclared neutral band materially changes the apparent alignment:

| CLIENT CE/PE neutral band | Dates with both sides directional | Same-side | Opposite-side |
|---|---:|---:|---:|
| No band (strict sign) | 26 | 16 | 10 |
| ±3 percentage points | 17 | 10 | 7 |
| ±5 percentage points | 11 | 5 | 6 |
| ±10 percentage points | 4 | 3 | 1 |

The band is a sensitivity illustration, not a calibrated threshold. The small CE/PE deviations should not be promoted to a strong bullish/bearish classification.

## Why this does not establish Herd Synchronization

A robust herd measure needs several independently observed channels, aligned in time and scope, with repeated observations and a neutral/control population. The available archive does not provide that:

- Trends history stores only extreme events, not every valid scheduled slot. Missing event rows cannot be assumed to mean neutral sentiment.
- Historical time-aligned news-tone series are not retained in this event archive. Current `data.json` news values are a single snapshot, not a historical series.
- CLIENT participant OI is market-wide aggregate data. It cannot be attributed separately to NIFTY, SENSEX, or BANKNIFTY.
- The 26 matched dates are selected by the presence of an extreme Trends event, not randomly sampled market dates.
- The matched sample is directionally imbalanced (19 bullish, 7 bearish). Futures being net-long on every matched date makes the apparent 73.1% same-side rate misleading.
- Same-day EOD participant OI and a Trends event timestamp may not represent simultaneous intraday states. This comparison is date-matched, not intraday causal sequencing.

Therefore, do not calculate a combined Herd Synchronization score from these values.

## Belief–Position Gap interpretation

The CE/PE proxy is the only one of the two CLIENT measures that varies on both sides of its midpoint in this sample. Even so, its raw same-side rate is only 16/26, and the neutral-band sensitivity shows that many apparent directional readings are very small. It is suitable only as a research diagnostic.

The futures proxy is persistently net-long across this selected sample, so it cannot currently distinguish bullish crowd conviction from bearish crowd belief. A bearish Trends reading against a net-long CLIENT futures aggregate may be displayed in research as a **cross-channel disagreement**, but it must not be labelled a validated divergence or trap.

## Research design required before calibration

1. Archive every successful scheduled Trends slot, including non-extreme readings, with timestamp, query-set version, basis, per-term values or lossless compact representation, bullish/bearish sums, coverage, and explicit success/failure state.
2. Preserve a time-stamped history of the news-tone components for each index, including source timestamps and evidence counts.
3. Keep participant OI as a market-wide CLIENT input unless a genuinely index-specific source is available. Never copy the aggregate CLIENT reading into three index-specific readings.
4. Compare changes as well as levels: daily change in CLIENT CE/PE and futures exposures, with consistent same-date timing and explicit missing-session handling.
5. Include all valid non-extreme Trends slots as controls; do not treat absent archive rows as neutral.
6. Predefine neutral bands from historical distributions/noise before evaluating alignment.
7. Require a larger, balanced sample across bullish, bearish, and neutral states, then use out-of-sample evaluation before any score or alert is considered.

## Decision

- **Belief–Position Gap:** exploratory only; no validated score.
- **Herd Synchronization:** not presently measurable with adequate historical coverage.
- **Production:** no changes. No new scans, Google Trends calls, polling, retries, schedules, dashboard edits, or production score changes.
