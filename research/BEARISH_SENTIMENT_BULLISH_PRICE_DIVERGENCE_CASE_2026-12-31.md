# Bearish Sentiment vs Bullish Price Divergence — 31 December 2026

## Scope
Offline audit of the existing `data.json` snapshot and archived same-day Google Trends slots. No provider calls, new collection, production edits, score changes, or dashboard changes.

## User-observed setup
The user reported that during the morning:
- BANKNIFTY card showed bearish / extreme bearish.
- NIFTY card showed bearish.
- Google Trends Crowd Mood showed EXTREMELY BEARISH.
- Despite this, the market rose substantially and closed higher.

The historical morning card states are user-reported context. The current `data.json` snapshot does not retain a complete time series of the cards' morning scores, so those exact card states cannot be independently replayed from the current file.

## Archived Trends evidence
Same-day successful slots in `data.json`, all on `now_1d_anchor_relative` basis:

| IST slot | Bull share | Bear share | Neutral share | Directional bull share (`crowd_pct`) | Bull sum | Bear sum |
|---|---:|---:|---:|---:|---:|---:|
| 07:30 | 0.1% | 3.3% | 96.6% | 2.4% | 0.01 | 0.51 |
| 09:30 | 0.2% | 3.5% | 96.3% | 5.5% | 0.03 | 0.51 |
| 11:30 | 0.2% | 2.9% | 96.9% | 6.1% | 0.03 | 0.44 |
| 13:30 | 0.3% | 2.1% | 97.7% | 12.0% | 0.04 | 0.31 |

Interpretation:
- The directional composition was strongly bearish: bearish searches dominated the small directional subset.
- But total directional activity was thin. Neutral share remained 96.3–97.7%; bull plus bear sums were only 0.52 at 07:30 and 0.35 at 13:30.
- Therefore an EXTREME_BEARISH label here describes the *ratio/composition* of directional search interest, not broad, high-intensity panic or a large absolute wave of bearish participation.
- The bullish share increased from 2.4% to 12.0% mainly while bearish sum contracted from 0.51 to 0.31; bullish sum only rose from 0.01 to 0.04. This is not evidence of a large bullish FOMO wave.

## Market close evidence
The 31-Dec `data.json` snapshot (updated `2026-12-31T15:01Z`) records prior-close quotes:
- NIFTY: 25,309.90, change +0.92%.
- BANKNIFTY: 62,959.55, change +0.49%.
- SENSEX: 82,249.19, change +0.86%.

These closing values establish a same-day positive price outcome against the bearish morning Trends composition. They do not establish the exact intraday path or prove which mechanism caused the rise.

## Research classification
Classify this case as:

**BEARISH SENTIMENT / BULLISH PRICE DIVERGENCE**

More specifically, because absolute directional Trends activity was thin:

**THIN-BREADTH BEARISH SENTIMENT vs BULLISH PRICE DIVERGENCE**

This is distinct from:
- Bearish continuation (price follows bearish sentiment).
- Confirmed Bear Trap (requires evidence that bearish positions/entries were trapped).
- Short squeeze (requires short-position/covering evidence).
- Capitulation (requires credible evidence of position exits under stress).

## What this case teaches
Do not interpret an extreme directional ratio as extreme crowd participation. Separate at least these dimensions:
1. **Directional imbalance:** which side dominates the directional searches?
2. **Absolute activity:** how much directional search activity exists?
3. **Breadth:** how many distinct directional terms contribute meaningfully?
4. **Persistence:** does the imbalance persist across comparable successful slots?
5. **Price response:** does price confirm or contradict the sentiment? Keep price outside the psychology score.

A high bearish ratio with very low absolute activity should be labelled as thin bearish attention / low-confidence extreme composition, not automatically as broad panic.

When bearish sentiment is strong but price rises, flag a divergence for research. Only classify it as a trap or squeeze after independent positioning/flow evidence supports that mechanism.

## Limitations
- The card's morning score history is not preserved in the current snapshot; those states are user-reported, not independently replayed.
- Trends data is sparse and low-activity; normalized shares can look extreme when both directional sums are small.
- The final quote snapshot confirms positive close changes but does not supply a complete intraday price path.
- This is one case, not a validated predictive rule.
- No production scoring, dashboard, or data-collection change is proposed.
