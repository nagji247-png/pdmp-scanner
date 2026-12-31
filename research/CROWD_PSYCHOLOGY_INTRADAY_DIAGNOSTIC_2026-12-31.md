# Same-Day Psychology Signal Diagnostic — 2026-12-31

Status: descriptive research only. Based on the four successful 2026-12-31 slots stored in data.json. No production changes.

## Slot-by-slot evidence

The four slots use the same 35-term directional set (17 bullish, 17 bearish, 1 neutral) and the same `now_1d_anchor_relative` basis.

| IST slot | Crowd bullish share | Bull sum | Bear sum | Non-zero bull terms | Non-zero bear terms |
|---|---:|---:|---:|---:|---:|
| 07:30 | 2.4% | 0.01 | 0.51 | 1/17 | 3/17 |
| 09:30 | 5.5% | 0.03 | 0.52 | 1/17 | 3/17 |
| 11:30 | 6.1% | 0.03 | 0.44 | 1/17 | 2/17 |
| 13:30 | 12.0% | 0.04 | 0.31 | 1/17 | 4/17 |

## Psychology interpretation

- Directional share rose from 2.4% to 12.0% across the four snapshots.
- The bullish absolute sum rose from 0.01 to 0.04, but remained extremely small.
- The bearish sum contracted from 0.51 to 0.31.
- Only one of 17 bullish phrases had a non-zero reading in every slot: "stocks to buy".
- Most directional phrases were zero. The neutral query "nifty today" dominated raw search intensity, but it is correctly excluded from the directional bull/bear ratio.

This is not sufficient evidence of FOMO. The higher bullish share is largely a relative-share effect caused by a falling bearish denominator, while the absolute bullish signal remains tiny and sparse. The correct experimental interpretation is: "bearish search interest eased; bullish interest edged up from a very low base; overall directional participation remains thin."

## Required guardrails before FOMO/Panic labels

1. Require minimum absolute directional activity, not just a rising percentage share.
2. Require minimum non-zero query coverage on both sides, or mark the reading LOW COVERAGE.
3. Compare identical query-set versions and identical timeframe/basis only.
4. Track both absolute bull/bear sums and normalized share. Never use share alone.
5. Require persistence across at least two consecutive successful slots before a FOMO/Panic alert.
6. Calibrate "unusual acceleration" against at least 20 comparable prior observations; until then show WATCH / INSUFFICIENT BASELINE, not a numeric FOMO score.
7. Do not include price in FOMO/Panic calculations. Display price confirmation separately.

## Decision

Do not issue a FOMO alert from the 2026-12-31 data. A safe display-only research note would read:

"Directional search mood is becoming less bearish, but bullish search activity is still very thin. No FOMO/Panic alert — insufficient directional activity and historical baseline."

This diagnostic demonstrates why the psychology engine must measure intensity, coverage, and acceleration separately rather than equating a rising bullish percentage with crowd excitement.
