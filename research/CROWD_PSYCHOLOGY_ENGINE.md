# TRINETRA Experimental Market Psychology Engine

Status: research specification only. This document does not change the production dashboard, Crowd Mood gauges, PDMP score, scan schedule, Google Trends requests, or data collection.

## Objective

Estimate observable crowd-behaviour proxies before looking at price direction. The engine must distinguish:
- what retail/search participants appear to believe;
- what their available positioning data suggests they are doing;
- whether the crowd is becoming more one-sided;
- whether those signals are changing unusually quickly.

These are behavioural proxies, not direct measurements of private thoughts or proof of future price direction.

## Hard boundaries

1. Price is excluded from every psychology score. It may be shown separately as a live confirmation/divergence field.
2. Use only existing data.json fields in the first research phase. No new API calls, scans, polling, retries, schedules, or external dependencies.
3. Do not alter crowd-mood-gauge.js, the large combined gauge, the three mini gauges, market_mood_index.json, or production PDMP scoring.
4. Missing, stale, zero-coverage, malformed, or unverified inputs are omitted and explicitly recorded. Never replace missing data with zero.
5. Every output is labelled EXPERIMENTAL / RESEARCH ONLY until out-of-sample validation.
6. Calculate NIFTY, SENSEX, and BANKNIFTY separately where index-specific inputs exist. Do not imply CLIENT participant OI is index-specific: it is market-wide aggregate data.

## Existing input inventory (verified in data.json)

- Google Trends: trends.crowd_terms, trends.daily_slots, trends.source_data_time, trends.scan_status, and crowd_mood summary fields.
- NSE participant-wise OI: participant_oi.participants.CLIENT, participant_oi.changes.by_group.CLIENT, date, stale flag, and SHA-256 provenance.
- Index data: instruments.{NIFTY,SENSEX,BANKNIFTY}.experimental_news_score, headlines, change_pct, and price timestamps.
- Experimental components: instruments.*.component_breakdown.experimental_combined_components.
- Existing retrospective crowd outcome tracker: crowd_stats.tracked, trap, followed, and event records.

Important limitation: the current snapshot contains same-day Trends slots, but not a sufficiently deep, clean time series for robust long-horizon psychology features. A snapshot alone cannot establish acceleration, persistence, or capitulation.

## Candidate indicators — phase 1

### A. FOMO Pressure (0–100)

Question: Is bullish crowd attention rising unusually quickly and becoming one-sided?

Inputs:
- Bullish vs bearish search-interest weights from the validated Trends scan.
- Change between successful same-day scheduled slots, compared only on the same query set and same source basis.
- Optional confirmation from CLIENT CE-vs-PE long-share spread and its verified day-over-day change.

Research logic:
- Measure bullish attention share among directional search interest.
- Measure the change in that share between comparable slots.
- Measure whether the move is unusually large versus the trailing distribution.
- High level plus rapid increase = FOMO pressure; high level without acceleration = crowded bullishness, not automatically FOMO.

Do not infer FOMO from a high bullish percentage alone.

### B. Panic Pressure (0–100)

Question: Is bearish attention expanding unusually quickly?

Use the mirrored bearish search-interest share and same-slot acceleration. Positioning can be a corroborating input, not a required input. A falling market price is not part of the score.

Do not call ordinary bearish interest “panic”; require an unusual acceleration relative to the historical baseline.

### C. Herd Synchronization (0–100)

Question: Are independent available channels converging on one direction?

Channels:
- directional Google Trends attention;
- validated CLIENT positioning tilt;
- available index News tone.

Calculate direction agreement and concentration separately:
- Agreement = proportion of valid channels pointing in the same direction.
- Concentration = how one-sided the directional attention/positioning is.

High agreement with high concentration indicates herd-like synchronization. Two channels derived from the same underlying source must not be counted as independent evidence.

### D. Belief–Position Gap (−100 to +100)

Question: Does what people search for differ from what the available retail positioning suggests?

Compare:
- directional search-interest balance;
- CLIENT CE-vs-PE long-share balance.

Positive gap means search interest is more bullish than positioning; negative gap means positioning is more bullish than search interest. Display the two source values and dates beside the gap. This is a mismatch detector, not a buy/sell signal.

Because CLIENT OI is market-wide and Google Trends is a search proxy, label this as a proxy comparison, not a direct measurement of the same people.

## Candidate indicators — phase 2 (data-dependent)

### E. Capitulation Watch

Requires a multi-session history of bearish attention and verified positioning changes. Candidate conditions:
- persistent bearish crowd attention;
- a sharp change in CLIENT positioning versus its trailing distribution;
- bearish attention beginning to retreat or positioning beginning to stabilize.

Until enough comparable history exists, show NOT CALCULABLE rather than inventing a score.

### F. Anchoring / Loss-Aversion Watch

Not measurable reliably from current snapshot fields. It needs a documented, stable reference-level series and evidence of repeated searches/positioning around that level. Do not infer psychological bias from price proximity alone.

## Separate live price context (not included in scores)

Show one of:
- CONFIRMS: price direction agrees with the psychology direction;
- DIVERGENCE: price direction disagrees;
- MIXED / UNAVAILABLE: insufficient or mixed price evidence.

Price is context only. It cannot increase or decrease FOMO, Panic, Herd, or Belief–Position Gap.

## Calibration and validation

1. Build a historical research table from already stored successful snapshots; do not trigger extra scans.
2. Require at least 20 comparable observations before setting percentile-based alert thresholds; prefer 40+ observations for stability.
3. Compare each psychology reading with subsequent 1-session and 3-session outcomes, while keeping price out of the psychology calculation itself.
4. Report sample size, coverage, missingness, false-alert rate, and results by index.
5. Use walk-forward / time-ordered validation. Never tune thresholds on the same observations used to claim success.
6. Compare against simple baselines (always neutral; current Trends-only direction; current crowd tracker).
7. Keep an indicator disabled if its inputs are too sparse or its out-of-sample results do not beat the baseline.

## Current evidence and known gaps

The current data.json snapshot includes 4 successful same-day Trends slots (07:30, 09:30, 11:30, 13:30 IST) and a pending 20:30 slot. This is enough to prototype same-day attention movement, but not enough to claim a robust long-term baseline.

The current crowd_stats summary reports 37 tracked events, 20 traps, and 17 followed. This is a useful audit lead, not proof of predictive edge: the event definition, full sample history, overlap, and out-of-sample methodology must be audited before using it for calibration.

The current snapshot contains verified CLIENT participant OI and its previous-day changes, but CLIENT data is market-wide aggregate data, not a separate NIFTY/SENSEX/BANKNIFTY participant feed.

## Proposed implementation sequence

1. Audit historical snapshots and the existing crowd_stats event-generation logic.
2. Produce a research-only backtest report for FOMO, Panic, Herd Synchronization, and Belief–Position Gap.
3. Review formulas and false alerts; adjust only on a separate research branch.
4. Only after evidence and explicit approval, consider a display-only experimental panel. Do not merge any change into production scores by implication.

## Acceptance criteria

- Zero changes to production score formulas, existing gauges, schedules, or data collection.
- Every indicator shows formula, source timestamp, coverage, and sample count.
- No silent zero-filling or unsupported per-index attribution.
- Reproducible backtest with time-ordered validation and comparison to baselines.
- No production activation without explicit approval.
