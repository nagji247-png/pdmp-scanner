# Crowd Trap Follow-Through — Updated Archive Replay (2027-01-01)

**Audit timestamp:** 2027-01-01 repository snapshot  
**Scope:** Offline replay of the existing `crowd_mood_history.json` only. No provider calls, new scans, data collection, production changes, or dashboard changes.  
**Status:** Descriptive event study; not a validated trading signal.

## 1. What changed since the prior replay

The archive now contains:
- 88 total event rows (including legacy daily-only rows);
- 48 fresh `now_1d_anchor_relative` extreme-event rows;
- 40 unique market dates represented by those fresh rows;
- 6,699 price snapshots;
- 572 NIFTY 30-minute bars, through 2027-01-01 09:45 UTC.

The earlier replay used 47 fresh event rows and 30 distinct eligible entry observations. The updated replay adds one distinct eligible entry observation, bringing the usable event-study sample to **31 entries: 21 Extreme Bullish and 10 Extreme Bearish**.

The new 2027-01-01 event maps to a later archived NIFTY bar. It is included under the same mechanical rule, but one additional observation does not solve the sample-selection or archive-quality limitations.

## 2. Frozen replay rule

1. Keep only fresh events with basis `now_1d_anchor_relative`, numeric directional share, and mood `EXTREME_BULLISH` or `EXTREME_BEARISH`.
2. Use `captured_at_utc` as the information-available timestamp.
3. Select the first archived NIFTY 30-minute bar whose start is at or after that timestamp.
4. If multiple events map to the same entry-bar start, retain only the latest captured event.
5. Use that bar's open as the reference price. Measure the close of the 1st, 2nd, 4th and 8th consecutive archived bars relative to that open.
6. A positive return follows bullish crowd; a negative return follows bearish crowd. Zero is not a follow-through.

This is a replay of the archived bar sequence, not a guarantee that each observation represents an uninterrupted 30-minute market interval.

## 3. Updated results

| Horizon | Followed crowd | Against crowd | Follow-through |
|---|---:|---:|---:|
| 1 archived bar | 14/31 | 17/31 | **45.2%** |
| 2 archived bars | 11/31 | 20/31 | **35.5%** |
| 4 archived bars | 14/31 | 17/31 | **45.2%** |
| 8 archived bars | 14/31 | 17/31 | **45.2%** |

### By event direction

| Crowd event | Entries | 1 bar followed | 2 bars followed | 4 bars followed | 8 bars followed |
|---|---:|---:|---:|---:|---:|
| Extreme Bullish | 21 | 10 (47.6%) | 8 (38.1%) | 9 (42.9%) | 12 (57.1%) |
| Extreme Bearish | 10 | 4 (40.0%) | 3 (30.0%) | 5 (50.0%) | 2 (20.0%) |

For the overall 1-, 4- and 8-bar results, the 95% Wilson interval for 14/31 is approximately **29.2%–62.2%**. For 11/31 at 2 bars it is approximately **21.1%–53.1%**. These wide intervals are compatible with a broad range of true follow-through rates; the sample does not establish a reliable directional edge.

## 4. Archive-quality warning

The 572 archived bars are not a fully regular continuous 30-minute series:
- median adjacent start-time gap: 30 minutes;
- 125 adjacent gaps are shorter than 30 minutes;
- 38 adjacent gaps are longer than 30 minutes.

Therefore, “2/4/8 bars” means consecutive retained archive rows, not necessarily exactly 60/120/240 elapsed minutes. The irregularity is material. A time-horizon study must first validate market-session boundaries, missing bars, duplicate bars and elapsed-time coverage.

## 5. Interpretation

- Follow-through remains below 50% overall at every tested horizon in this selected sample.
- The 2-bar result is the weakest at 35.5%.
- Extreme Bearish events followed the crowd in only 2 of 10 eight-bar observations; however, ten bearish entries are far too few to establish a contrarian effect.
- Extreme Bullish events reached 12/21 follow-through at eight bars, but the result is still small-sample and not out-of-sample.
- The updated sample has no confirmed non-extreme Crowd control group. It cannot tell whether these rates differ from ordinary market movement.
- Overlapping market regimes and adjacent event dates may make observations dependent. The Wilson intervals above are simple binomial intervals and do not correct for clustering.
- No options-premium, transaction-cost, slippage, drawdown or risk-adjusted result is measured.

## 6. Research decision

**Crowd Trap Watch remains a hypothesis only.** Do not invert Extreme Bullish into an automatic sell or Extreme Bearish into an automatic buy. The current archive provides weak descriptive evidence of poor immediate follow-through, but not a validated contrarian signal.

Before any stronger claim, the research needs:
1. a continuous timestamped signal archive, including confirmed non-extreme slots;
2. validated fixed-time market bars rather than irregular retained rows;
3. a predeclared, non-overlapping event and control-group design;
4. signed return, absolute return and adverse-excursion distributions;
5. chronological holdout testing with uncertainty clustered by session/date.

**No production code, dashboard/UI, scores, gauges, scans, Google Trends requests, polling, schedules, or data-retention behavior were changed.**
