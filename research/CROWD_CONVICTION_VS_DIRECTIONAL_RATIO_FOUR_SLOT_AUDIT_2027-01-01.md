# Crowd Conviction vs Directional Ratio — Four-Slot Audit (2027-01-01)

**Source:** `main/data.json`, commit `adf306d43768d91ad2bfd88a0894a28f707d1d4a`.
**Scope:** Read-only analysis of the four successful scheduled Google Trends readings available in the snapshot. The 20:30 slot was pending. No extra Trends request, market scan, provider call, production edit, dashboard edit, or schedule change was made.

## 1. Four-slot progression

| Slot IST | Bull % | Bear % | Neutral % | Bull sum | Bear sum | Directional ratio | Non-zero directional terms |
|---|---:|---:|---:|---:|---:|---:|---:|
| 07:30 | 0.8 | 0.2 | 99.0 | 0.12 | 0.03 | 80.0% | 2 (1 bull, 1 bear) |
| 09:30 | 0.9 | 0.1 | 98.9 | 0.14 | 0.02 | 87.5% | 2 (1 bull, 1 bear) |
| 11:30 | 0.8 | 0.1 | 99.1 | 0.11 | 0.02 | 84.6% | 2 (1 bull, 1 bear) |
| 13:30 | 1.2 | 0.0 | 98.8 | 0.17 | 0.00 | 100.0% | 1 (1 bull, 0 bear) |

## 2. Key finding: ratio rose while breadth did not

The directional ratio progressed 80.0% → 87.5% → 84.6% → 100.0%. However:
- The count of active directional phrases did not rise; it remained at two for the first three slots and fell to one at 13:30.
- Absolute directional activity stayed very small: bull + bear sums were 0.15, 0.16, 0.13, and 0.17.
- Neutral share stayed between 98.8% and 99.1%.
- At 13:30, the 100% ratio was based on 0.17 bullish sum and zero bearish sum, with only one non-zero directional phrase.

This is a stronger bullish *composition ratio*, not evidence that more people or more distinct search themes joined the bullish side. Search index weights are not a direct count of people.

## 3. Classification semantics risk

The same 13:30 source snapshot contains:
- `trends.sentiment_label = BULLISH`
- `crowd_mood.state = EXTREMELY BULLISH`
- `bull_score_pct = 1.2`
- `bear_score_pct = 0.0`
- `neutral_score_pct = 98.8`
- `combined_directional_bullish_pct = 100`

The "EXTREMELY BULLISH" label is therefore describing the normalized direction among the small directional remainder, not the whole search-interest distribution. If users read it as mass bullish conviction, it overstates what the underlying data establishes.

Research recommendation: preserve the raw ratio and existing production outputs during this research phase, but in any future model specification distinguish these concepts explicitly:
- **Directional tilt:** bull share among bull + bear.
- **Activity intensity:** absolute bull + bear search weight.
- **Breadth:** number/share of active directional phrases, separately by side.
- **Persistence:** consecutive scheduled readings with comparable source basis and keyword set.
- **Market response:** independent forward price/breadth outcome, not fed back into the sentiment label.

Do not select weights or thresholds from this one day. First accumulate valid readings through the existing scheduled process, then calibrate thresholds on a chronological training period and freeze them before a holdout.

## 4. Market-response limitation on this snapshot

The index quote fields in this snapshot are marked as previous closing prices, not live intraday quotes. The NIFTY quote is `-0.14%` from the prior close; it cannot be aligned to the 07:30–13:30 search observations as an intraday response series. Therefore this audit makes no claim that the market confirmed or contradicted the four readings.

The same snapshot contains mixed news: early-loss and recovery headlines, while the deduplicated headline split is 8 positive / 11 negative. This is not a substitute for synchronized price or breadth data.

## 5. Decision

For this date, the defensible description is:

**Bullish directional tilt, very low activity, narrow breadth, repeated across four scheduled slots.**

Do not treat the 100% ratio as a broad extreme-bullish conviction event, a FOMO signal, a herd-synchronization confirmation, or a CE/PE trigger. The data supports a directional ratio observation only.

## 6. Research-only next test

When the normal scheduled archive has accumulated enough valid observations, test whether:
1. High directional ratio with low activity/breadth behaves differently from high ratio with high activity/breadth.
2. A rising ratio with flat/falling breadth predicts anything beyond the ratio alone.
3. The relationship survives chronological holdout and matching by slot, weekday, volatility, and pre-reading market direction.

All three tests require forward price/breadth outcomes aligned to source timestamps. No retrospective labels should be inferred from stale closing quotes.
