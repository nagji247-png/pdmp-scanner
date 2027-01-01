# 31 Dec 2026 — Morning Mini-Gauge Calculation & Snapshot Audit

**Scope:** Offline repository/code/archive audit only. This report investigates the user's reported morning mini-gauge values NIFTY -5.60, SENSEX -5.60 and BANKNIFTY -7.88. It does not change production.

## 1. Which gauge is being audited

The three small dials below the Crowd Mood gauge are rendered by `crowd-mood-gauge.js`, function `miniIndexGauge(name)`. They are not the large circular MARKET MOOD INDEX gauge, and they are not the ordinary PDMP main index-card score.

The renderer is called from `dashboard-main.js` with the already-loaded dashboard data object (`crowdRenderData`). For each index it reads:

- `instrument.component_breakdown.experimental_combined_components`
- `instrument.component_breakdown.experimental_combined_weights`

Therefore the mini-dial inputs are per-index experimental component scores and their configured research weights, as delivered in the dashboard data snapshot.

## 2. Exact mini-dial calculation found in code

The six component keys, in code order, are:

1. `eod_option_oi`
2. `atm_ce_pe`
3. `client_ce_pe`
4. `client_futures`
5. `index_futures`
6. `stock_basket`

For each component the renderer:
- requires an object with a finite numeric score between -10 and +10;
- requires a finite positive configured weight;
- omits missing, malformed, out-of-range or non-positive-weight components;
- does not fill missing values with zero;
- isolates errors per component, so one bad component does not stop the others.

**Important overlap rule:** EOD Option OI and ATM CE/PE are derived from the same option-chain archive. If ATM CE/PE has a valid numeric score, EOD Option OI is skipped. EOD Option OI is used only as a fallback when ATM CE/PE has no valid numeric score. An EOD component explicitly marked with an “overlap guard” withheld reason is also skipped.

The raw mini-dial score is:

`raw = Σ(component_score × component_weight) / Σ(included_component_weight)`

This is a weighted average across the numeric components actually used. It is **not** an equal-weight six-part sum. The code maps the raw -10..+10 score to the dial scale with `(raw + 10) × 5`, clamped to 0..100.

The state thresholds are:
- raw >= +2: BULLISH
- raw <= -2: BEARISH
- between -2 and +2: NEUTRAL
- no usable weighted component: SCORE HOLD

The price percentage change is read separately and printed as a small label. It is **not** added to this raw weighted mini-dial score. EOD provisional score is also printed separately and is not the mini-dial arithmetic.

## 3. What can and cannot be established about the reported morning values

The current repository code proves the calculation mechanism above. It does not prove the exact component values and weights that produced the three reported morning readings.

The archived `market_signal_history.json` record for 31 Dec is captured at:
- UTC: `2026-12-31T18:11Z`
- IST: `2026-12-31T23:41+05:30`

That is a post-close EOD record, not a morning mini-dial snapshot. It contains later EOD component evidence and cannot be substituted for the morning values.

The 31 Dec archive stores a point-in-time EOD market-signal record; no timestamped morning copy of the full `data.json` instrument breakdown (all six component objects plus the six configured weights for each index) was located in the checked archive. Without that exact input object, the arithmetic behind -5.60 / -5.60 / -7.88 cannot be replayed honestly.

The morning score's component membership is therefore **UNKNOWN / INSUFFICIENT**. In particular, do not assume all six contributed: ATM-vs-EOD overlap, missing component values, invalid values and missing weights can reduce the included count. Nor should the later 31 Dec EOD component mix be back-projected into the morning.

## 4. Separate systems — do not conflate

- **Three small mini-dials:** per-index weighted mean of available numeric experimental component scores; price is displayed separately.
- **Large MARKET MOOD INDEX:** separate 22-session historical research calculation in `market_mood_index.py` and `market_mood_index.json`; not these three mini-dials.
- **PDMP main index score:** separate production score path in `dashboard-main.js`; not the six-component experimental mini-dial.
- **TRINETRA combined Crowd Mood:** separate crowd/news aggregation gauge; not the mini-dial market-data calculation.

## 5. Evidence and limits

Code files inspected:
- `crowd-mood-gauge.js` — mini-dial component selection, weighting, score mapping and labels.
- `dashboard-main.js` — passes loaded dashboard data to the Crowd Mood gauge and maintains separate main-card / research-score rendering paths.
- `data_only_test_score.py` — separate six-category data-only TEST score gate and exploratory weighted-average helper.
- `market_mood_index.py` — separate 22-session large-gauge historical research calculation.
- `market_signal_history.json` — 31 Dec archived point-in-time EOD record.

The helper in `data_only_test_score.py` is not the mini-dial formula: it applies a separate six-category research-score path with source-date/observation gates and its own overlap handling. The mini-dial JavaScript directly averages the available numeric entries from `experimental_combined_components` using `experimental_combined_weights`.

## 6. Conclusion

The morning values are consistent with the *type* of output the mini-dial code can produce, but their exact arithmetic and component contributions are not recoverable from the saved post-close record. The correct conclusion is **mechanism verified; morning inputs not archived / not reproducible**. No component contribution, weight or timestamp should be invented.

## 7. Change boundary

Research documentation only. No dashboard, data, production score, workflow, schedule, scan, Trends request, polling, or live collection was changed. No merge was performed.
