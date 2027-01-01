# Non-Extreme Control Group Feasibility — 2027-01-01

**Status:** Offline source-and-archive audit; research-only.  
**Repository branch:** `research/crowd-psychology-engine-spec`  
**Purpose:** Determine whether the existing Crowd Mood archive can support an Extreme-vs-Non-Extreme comparison without adding scans or Google Trends requests.

## 1. Direct finding: the current archive cannot supply the control group

The current archive has 86 event rows:
- 39 legacy daily-only rows;
- 47 fresh `now_1d_anchor_relative` rows.

All 47 fresh rows are extreme:
- 32 `EXTREME_BULLISH`;
- 15 `EXTREME_BEARISH`;
- **0 archived `NON_EXTREME` rows**.

The source classifier in `crowd_mood_intraday.py` already returns `NON_EXTREME` for directional bull share strictly between 30% and 70%. However, `update_archive()` appends a fresh event only when mood is `EXTREME_BULLISH` or `EXTREME_BEARISH`. Thus the control observations are explicitly discarded before persistence.

This is the precise reason the requested same-source, same-basis Non-Extreme control group cannot be reconstructed from the present archive. It is not evidence that non-extreme readings never occurred.

## 2. Existing scan cadence is sufficient in principle

The archive updater is called with the existing scan result and its current Trends payload. A control row can be retained from that same result; it does not require:
- a new Google Trends query;
- an additional PDMP scan;
- a new scheduled slot;
- polling or a recovery dispatch.

The control archive must only persist the already validated fresh reading when all existing validity checks pass:
- `trends.ok is True`;
- `trends.stale is not True`;
- basis starts with `now_1d`;
- source timestamp parses and is timezone-aware;
- bullish and bearish directional values are numeric, finite and non-negative;
- bullish + bearish is greater than zero.

Neutral share is not part of the directional denominator. Keep the existing definition:
`directional_bull_share_pct = bull / (bull + bear) * 100`.

## 3. Research-only event contract

Retain one observation per existing validated Trends source reading, regardless of class:
- `EXTREME_BEARISH`: directional share <= 30%;
- `NON_EXTREME`: directional share > 30% and < 70%;
- `EXTREME_BULLISH`: directional share >= 70%.

Each observation should preserve:
- unique source-reading key (market date + source timestamp + basis, not just one row per day);
- capture timestamp and Trends source timestamp;
- exact basis and keyword-set/version identifier when available;
- bull, bear and neutral percentages;
- directional share and class;
- validity/staleness flags and explicit exclusion reason;
- index scope and research-only marker.

Do not overwrite multiple valid readings on the same date. The present `market_date|mood` key can collapse repeated same-class readings and must not be used for a slot-level control study.

## 4. Control-group design

For each eligible Extreme event, select Non-Extreme observations:
- from the same `now_1d` basis;
- from the same keyword set/version;
- from the same market session and preferably the nearest scheduled slot;
- with a valid price bar after the source timestamp;
- with no overlapping duplicate event window.

Match or stratify by:
- time of day / scheduled slot;
- weekday and expiry context;
- pre-event absolute index return and realized volatility;
- available market regime context.

Primary comparison should be the difference in forward-return distributions and adverse excursion, not just percentage of times the sign matched. Report bullish and bearish extremes separately. Keep thresholds fixed before the holdout period.

## 5. Synthetic logic check

Using the existing classifier thresholds:
- 20% directional bull share -> Extreme Bearish;
- 50% -> Non-Extreme;
- 80% -> Extreme Bullish.

The archive policy must persist all three classes. Invalid, stale, or non-`now_1d` readings must be excluded rather than relabeled Non-Extreme.

## 6. Decision

**Do not run an Extreme-vs-Non-Extreme backtest on the current archive.** It would have no control observations and would create a false comparison.

The next safe implementation step is a research-branch-only change to the archive schema/updater plus unit tests, using the existing scan result only. It must not alter Google Trends collection, PDMP scan cadence, production scoring, dashboard rendering, schedules, or live behavior. After sufficient ordinary scheduled readings accumulate, run the matched control study on a chronological holdout.

**No production code or live data collection was changed in this audit.**
