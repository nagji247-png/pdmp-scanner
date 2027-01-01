# Directional Ratio vs Absolute Search Activity — 2027-01-01

**Scope:** Offline audit of the existing `main/data.json` snapshot (commit `adf306d43768d91ad2bfd88a0894a28f707d1d4a`). Research note only. No Google Trends request, scan, provider call, production edit, dashboard change, or schedule change.

## Executive finding

The four successful scheduled readings on 1 Jan 2027 all show an apparently strongly bullish directional ratio (77.8% to 100%), but the underlying directional activity is extremely thin:

- Neutral share remains 98.8% to 99.1%.
- Bullish + bearish absolute sums are only 0.15 to 0.17.
- Only one or two of the 35 tracked terms have non-zero directional values in each slot.
- At 13:30, the 100% bullish ratio is produced by a bullish sum of 0.17 and a bearish sum of zero, while 98.8% remains neutral.

Therefore, the ratio alone must not be interpreted as broad bullish conviction, FOMO, or a confirmed crowd turn. It is a directional-composition statistic with a very small denominator.

## Slot-by-slot evidence

| Scheduled slot (IST) | Bull share | Bear share | Neutral share | Bull sum | Bear sum | Directional bull ratio | Non-zero directional terms |
|---|---:|---:|---:|---:|---:|---:|---:|
| 07:30 | 0.8% | 0.2% | 99.0% | 0.12 | 0.03 | 80.0% | 2 |
| 09:30 | 0.9% | 0.1% | 98.9% | 0.14 | 0.02 | 87.5% | 2 |
| 11:30 | 0.8% | 0.1% | 99.1% | 0.11 | 0.02 | 84.6% | 2 |
| 13:30 | 1.2% | 0.0% | 98.8% | 0.17 | 0.00 | 100.0% | 1 |

The 20:30 slot was still pending in this snapshot and is excluded.

## Why the ratio is misleading without activity gates

The directional ratio is calculated as:

`bull_sum / (bull_sum + bear_sum) × 100`

It answers: **among the small amount of directional search activity, which side is larger?**

It does not answer:
- how much directional search activity exists overall;
- how many distinct bullish/bearish terms contributed;
- whether activity is unusually high relative to a historical baseline;
- whether the same side persists across comparable slots;
- whether actual traders are positioned in that direction.

At 13:30, the ratio reaches 100% even though the directional sums total only 0.17 and 34 of 35 terms have no non-zero directional value (the remaining term is neutral). This is a denominator/breadth problem, not evidence of mass bullish participation.

## Recommended research classification

Keep the existing directional ratio unchanged for comparability, but report it alongside separate, non-combined diagnostics:

1. **Directional composition:** bullish share among bull + bear.
2. **Absolute directional activity:** bull sum + bear sum.
3. **Directional breadth:** count and percentage of non-zero directional terms, separately for bull and bear.
4. **Persistence:** consecutive valid scheduled slots with comparable basis and keyword set.
5. **Price response:** separate outcome/confirmation layer; never feed it back into the psychology score.

Do not invent numerical cutoffs for absolute activity or breadth from these four observations. Calibrate any gates only from a sufficiently long historical distribution and freeze them before holdout evaluation.

## Decision

For 1 Jan 2027, label the readings as **bullish directional tilt — thin activity / low breadth**, not broad Extreme Bullish crowd conviction. The 100% 13:30 ratio must not independently trigger FOMO, Herd Synchronization, a live score boost, or a CE/PE instruction.

This is one day's evidence, not a validated threshold study. The existing 35-term set and four scheduled readings are used as-is; no new query or collection is requested.
