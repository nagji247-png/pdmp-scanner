# FOMO & Panic: Activity-First Measurement Design

**Audit date:** 2026-12-31  
**Status:** Research proposal only; not a production formula.  
**Evidence:** Existing `data.json` snapshot and existing Trends slot archive. No new scans, provider calls, polling, or production changes.

## 1. The central measurement problem

A directional percentage can rise even when that side's actual search activity barely changes. It can rise simply because the opposite side falls faster.

Therefore:
- Bullish share is not FOMO.
- Bearish share is not Panic.
- A high directional share without activity, breadth, and persistence is only one-sided composition.
- Price direction must remain outside the psychology score.

## 2. Verified 2026-12-31 same-day example

All four successful slots use the same `now_1d_anchor_relative` basis and the same 17 bullish / 17 bearish term set.

| IST slot | Bull sum | Bear sum | Bull share | Active bull terms | Active bear terms |
|---|---:|---:|---:|---:|---:|
| 07:30 | 0.01 | 0.51 | 2.4% | 1/17 | 3/17 |
| 09:30 | 0.03 | 0.51 | 5.5% | 1/17 | 3/17 |
| 11:30 | 0.03 | 0.44 | 6.1% | 1/17 | 2/17 |
| 13:30 | 0.04 | 0.31 | 12.0% | 1/17 | 4/17 |

Between 07:30 and 13:30:
- Bull sum increased by 0.03 points, from a very small base.
- Bear sum decreased by 0.20 points (about 39.2%).
- Bullish share rose by 9.6 percentage points.
- Active bullish term breadth did not expand: it remained 1 of 17.

**Interpretation:** bearish search activity eased; bullish activity edged up from a very low base; bullish participation breadth did not expand. This is not sufficient evidence for FOMO.

The percentage-only interpretation would overstate the bullish change.

## 3. Proposed four-part FOMO and Panic model

Calculate FOMO and Panic independently. Do not calculate one as the inverse of the other.

Each side receives four sub-scores, each normalized to 0–100 using only comparable historical observations.

| Dimension | Weight (initial research hypothesis) | What it measures |
|---|---:|---|
| Absolute activity intensity | 30% | Is the side's total search activity unusually high for this slot? |
| Acceleration | 30% | Is activity increasing unusually quickly versus the prior comparable slot(s)? |
| Breadth expansion | 20% | Are more of the 17 same-side terms becoming meaningfully active? |
| Persistence | 20% | Has elevated activity/acceleration persisted across successive successful slots? |

Candidate formula:

`Pressure = 0.30I + 0.30A + 0.20B + 0.20P`

where I, A, B and P are historical percentile scores from 0 to 100.

These weights are starting hypotheses only. They must be tested and frozen before any out-of-sample evaluation.

### A. Absolute activity intensity (I)

Use the sum of the 17 same-side term values, not directional share.

Compare the current sum with the historical distribution for the same scheduled slot and same Trends basis. Use empirical percentile ranks rather than a hand-picked fixed cut-off.

A low absolute sum cannot become high FOMO merely because bearish activity is even lower.

### B. Acceleration (A)

Measure same-side activity change between comparable successful slots:
- use absolute point change as a primary measure;
- use a capped/log relative change only as a secondary descriptor;
- never let a tiny denominator create an extreme acceleration score;
- do not compare different query sets, timeframes, anchors, or source bases.

A rise from 0.01 to 0.04 is a +300% relative change, but only +0.03 absolute points. It must not automatically be called a surge.

### C. Breadth expansion (B)

Count same-side terms that cross a predeclared meaningful activity floor. The floor must be derived from the historical noise/zero distribution, not selected after seeing outcomes.

Use both:
- active-term count out of 17;
- change in active-term count versus the previous comparable slot.

A single active phrase cannot establish broad crowd participation.

### D. Persistence (P)

Measure how many consecutive valid comparable slots show:
- activity above its historical reference band; and
- acceleration that remains positive or elevated.

A single jump is an attention spike, not persistent FOMO/Panic. Failed or missing slots break the observed sequence; do not silently carry the previous value forward.

## 4. Evidence gates before displaying a pressure score

A numeric pressure score should be withheld unless all required inputs pass:
1. Same validated query set, same anchor, same timeframe and same source basis.
2. Both side totals are valid and finite.
3. Sufficient term coverage on the side being scored.
4. At least three consecutive successful comparable slots for a persistence assessment.
5. A minimum historical reference sample; 20 comparable observations for an initial prototype and preferably 40+ before calibration.
6. No stale, failed, or zero-coverage values treated as zero.

Until these gates pass, show a descriptive state such as `ACTIVITY TOO THIN`, `BREADTH NOT EXPANDING`, or `HISTORY INSUFFICIENT`, not a fabricated 0/100 score.

## 5. Interpretation matrix

| Intensity | Acceleration | Breadth | Correct reading |
|---|---|---|---|
| High | High | Expanding | Strong FOMO/Panic candidate |
| High | Low | Broad | Crowded attention, not necessarily fresh FOMO/Panic |
| Low | High | Narrow | Small-base spike; do not alert |
| Low | Low | Narrow | Thin attention |
| High | High | Narrow | Concentrated phrase spike; needs review |
| Falling | Falling | Contracting | Attention retreat, not automatically capitulation |

FOMO and Panic alerts must be direction-specific. A rise in bullish share caused by falling bearish activity must not trigger FOMO. A rise in bearish share caused by falling bullish activity must not trigger Panic.

## 6. Current snapshot classification

For 2026-12-31 through 13:30 IST:
- **Bullish side:** low absolute activity, one active term throughout, no breadth expansion.
- **Bearish side:** activity was larger but declined during the observed slots; breadth contracted and then partially recovered.
- **FOMO:** not established.
- **Panic:** not established; bearish attention was not accelerating through these four observations.
- **Crowd share:** moved toward bullish, but this is a compositional shift, not evidence of broad bullish participation.

The 20:30 slot is not included in this four-slot example because no successful 20:30 reading was present in the inspected snapshot.

## 7. Next validation work

1. Preserve every successful scheduled slot, including non-extreme and low-activity rows, in a research archive only after explicit approval of a data-retention change.
2. Build same-slot historical distributions for absolute activity, acceleration and breadth.
3. Test whether the four dimensions add information beyond directional share alone.
4. Track false alerts and compare subsequent outcomes without including price in the psychology score.
5. Freeze definitions and thresholds before chronological holdout testing.
6. Keep the feature research-only unless it beats simple baselines out of sample.

## Decision

The current 31-Dec data supports the measurement warning and the activity-first design, but not a calibrated FOMO/Panic score. Do not assign a numeric pressure score to this snapshot. The next missing ingredient is a continuous history of all valid slots, not another percentage formula.

No production code, dashboard/UI, score, existing gauge, scan schedule, scan frequency, Google Trends request volume, or collection behavior was changed.
