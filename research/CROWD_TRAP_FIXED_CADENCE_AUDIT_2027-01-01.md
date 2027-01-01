# Fixed-Cadence Intraday Replay Audit — 2027-01-01

**Status:** Research-only correction to the earlier `CROWD_TRAP_FOLLOW_THROUGH_UPDATED_2027-01-01.md`.  
**Data:** `crowd_mood_history.json` on branch `research/crowd-psychology-engine-spec`.  
**Scope:** Offline inspection and replay only. No provider calls, new scans, production changes, dashboard changes, or schedule changes.

## 1. Confirmed archive defect

The archive contains 559 rows under the field name `intraday_30m_bars`, spanning 38 market dates (2026-11-05 through 2026-12-31).

Per-date cadence inspection found:
- 30 dates with 13 rows each and 30-minute start-time spacing;
- 8 dates (2026-12-11 through 2026-12-17) with 26 rows each and 15-minute start-time spacing;
- no duplicate start timestamps;
- all rows have zero volume.

The 15-minute rows were stored in a collection named `intraday_30m_bars`. This is not merely a presentation issue: the archive builder in `crowd_mood_intraday.py` appends every supplied `completed_30m_bars` row without validating the actual interval.

The producer path in `fetch_and_score.py` calls Yahoo Finance with `interval="30m"`, then passes returned rows to `build_crowd_trap_snapshot`. In `crowd_trap_detector.py`, each input row is unconditionally assigned `end = start + 30 minutes`. There is no check that the next observed start is 30 minutes later, that a row is unique within a session, or that the provider's returned cadence matches the requested interval.

Therefore the archive's 15-minute clusters cannot be silently interpreted as 30-minute candles. The exact upstream reason those 15-minute rows entered the archive is not established by this offline audit; the proven defect is that the pipeline did not reject or separately classify them.

## 2. Strict-cadence re-filter

For a conservative sensitivity check, retain only dates with exactly 13 rows and every adjacent start exactly 30 minutes apart. This yields:
- 33 clean-cadence dates;
- 429 retained bars;
- 28 unique extreme-event entry bars after applying the same event timestamp mapping and same-entry deduplication rule.

This is a cadence filter only. It does not prove the bar vendor's timestamps, session alignment, or OHLC values are independently correct.

## 3. Strict-cadence event-study result

Return is measured from the selected entry bar's open to the close of the final bar in the stated horizon. Every included horizon must have consecutive 30-minute starts within the same market date. Events without enough same-session bars are excluded for that horizon.

| Horizon | Eligible events | Followed crowd | Follow-through |
|---|---:|---:|---:|
| 1 × 30-minute bar | 28 | 12 | **42.9%** |
| 2 × 30-minute bars | 28 | 8 | **28.6%** |
| 4 × 30-minute bars | 26 | 10 | **38.5%** |
| 8 × 30-minute bars | 22 | 8 | **36.4%** |

Event composition by horizon:
- 1 bar: 19 Extreme Bullish, 9 Extreme Bearish;
- 2 bars: 19 Extreme Bullish, 9 Extreme Bearish;
- 4 bars: 17 Extreme Bullish, 9 Extreme Bearish;
- 8 bars: 15 Extreme Bullish, 7 Extreme Bearish.

These are small, selected, potentially dependent observations. The archive contains no confirmed non-extreme control group in this replay. The figures are descriptive only and do not demonstrate a statistically reliable contrarian edge.

## 4. Correction to the prior report

The prior 31-entry table treated consecutive archive rows as 1/2/4/8 bars, although 8 dates in the archive had 15-minute spacing. Those aggregate figures must not be interpreted as fixed 30/60/120/240-minute outcomes.

The strict-cadence sensitivity check reduces the sample and produces lower follow-through rates, but it does not fix all archive limitations. In particular:
- all stored bar volumes are zero, so volume confirmation cannot be researched from this archive;
- first/last bar times vary between dates (some begin at 09:00 IST, others at 09:15 IST);
- exact exchange-session alignment and bar completeness remain unverified;
- the dataset contains only NIFTY bars, not equivalent SENSEX/BANKNIFTY series;
- no reliable options/OI intraday series is synchronized to these event timestamps.

## 5. Required research-only data contract

Before another fixed-window backtest, each stored bar should carry:
- `index`, `provider`, `interval_minutes`, `start_utc`, `end_utc`;
- a validated timezone-aware timestamp;
- unique `(index, start_utc, interval_minutes)`;
- exact expected duration (`end_utc - start_utc`);
- cadence validation within the same session;
- explicit missing-bar/session-boundary markers;
- OHLC validity and source metadata;
- volume only when the provider actually supplies a non-zero, trustworthy value.

Reject or quarantine rows where the returned interval differs from the requested interval. Do not relabel a 15-minute row as a 30-minute bar by adding 30 minutes to its timestamp.

## 6. Research decision

**Crowd Trap remains an unvalidated hypothesis.** The corrected descriptive replay is weaker than the earlier mixed-cadence replay. Do not convert these percentages into an automatic CE/PE entry, exit, or contrarian rule.

Next evidence required:
1. validated fixed-interval bars with exchange-session boundaries;
2. non-extreme control observations from the same query set and same Trends basis;
3. predeclared non-overlapping event sampling;
4. price return and adverse-excursion analysis at exact elapsed-time horizons;
5. chronological holdout testing and uncertainty clustered by session.

**No production files were edited.** This report is research documentation only.
