# Belief–Position Gap: Exploratory Daily Event Match

**Audit date:** 2026-12-31  
**Data sources:** Existing `crowd_mood_history.json` and `participant_oi_history.json` on `main`. Offline calculation only; no provider calls.

## Method

- Keep only fresh Trends events with basis `now_1d_anchor_relative` and a numeric `directional_bull_share_pct`.
- Collapse multiple events on the same market date to the latest `trends_source_timestamp_utc` (fall back to capture timestamp).
- Match each event date to that date's official participant OI record.
- Use CLIENT `index_call_long / (index_call_long + index_put_long) * 100` as a **rough positioning-side proxy**. Above 50% is labeled call-long-heavy; below 50% put-long-heavy.
- Compare only the direction of the Trends directional share relative to 50% with the CLIENT proxy relative to 50%.

## Observed result

| Measure | Result |
|---|---:|
| Unique fresh Trends event dates | 39 |
| Dates with matching CLIENT record and valid call/put long values | 26 |
| Same-side matches | 16 |
| Opposite-side observations | 10 |
| Descriptive same-side rate | 61.5% |

The 26 matched dates are listed in the calculation output from this audit. This is a selected sample of dates on which an extreme Trends event was archived, not a random or continuous sample.

## Interpretation limits

- **Do not interpret 61.5% as predictive accuracy or a trading edge.** The sample is small, event-selected, and not out-of-sample.
- CLIENT call-long vs put-long is not a clean directional forecast. Long options may be hedges, spreads, or volatility positions; the simple 50% split ignores contract value, delta, shorts, OI changes, expiry and participant intent.
- Participant OI is market-wide aggregate and cannot be attributed to NIFTY, SENSEX or BANKNIFTY individually.
- Trends event values are daily anchored-relative summaries and are not complete intraday snapshots. No lead/lag conclusion can be drawn.
- Several CLIENT biases are close to zero; a hard 50% sign boundary exaggerates weak differences. A future study should set a neutral band before testing, not after seeing results.
- Multiple events per date are reduced to the latest archived source timestamp to avoid counting the same date more than once.

## Decision

The gap is worth retaining as a **research hypothesis**, not as a live score or alert. Before any numeric implementation, define a robust positioning metric, pre-register a neutral band and forward outcome, and accumulate a continuous, timestamp-aligned sample. No production change is authorized or made.
