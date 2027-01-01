# Crowd Extreme vs Non-Extreme — Preregistered Comparison Plan

**Date:** 2027-01-01  
**Scope:** Research branch only; no production scoring or collection changes.  
**Prerequisite:** Schema-v2 `trend_readings` must accumulate valid observations from ordinary existing scans.

## 1. Research question

Do extreme directional crowd readings (directional bullish share at or above 70%, or at or below 30%) have materially different forward NIFTY behaviour from non-extreme readings collected on the same Trends basis and keyword set?

This is a descriptive/predictive research question, not an instruction to buy CE/PE.

## 2. Observation unit and data eligibility

One unique validated Trends source reading is one observation. Deduplicate by source timestamp + basis (and keyword-set version when available), not by scan timestamp alone.

Include only:
- `ok == true`;
- `stale != true`;
- `today_basis` in the approved `now_1d` family;
- timezone-aware source timestamp;
- finite, valid bull/bear/neutral percentages;
- bull + bear > 0;
- source timestamp not later than capture timestamp.

Retain the existing directional share:
`bull / (bull + bear) * 100`.

Classify:
- <= 30: Extreme Bearish;
- > 30 and < 70: Non-Extreme;
- >= 70: Extreme Bullish.

Within Non-Extreme, preserve the continuous deviation from 50 for analysis. Values above 50 are bullish-leaning controls; below 50 bearish-leaning controls. Exactly 50 has no directional side and must not be counted as a directional hit/miss.

## 3. Matching and stratification

Compare readings only within the same:
- Trends basis family;
- keyword-set/version;
- index scope;
- scheduled time slot where possible.

Stratify or adjust for weekday, expiry context, time of day, pre-reading NIFTY return and realized volatility. Avoid matching an extreme reading to a control from a different market regime merely to increase sample size.

Use source timestamp to anchor the forward window. A price bar must begin after the source timestamp; do not use a bar that started before the reading became available.

## 4. Outcomes

Report separately for Extreme Bullish, Extreme Bearish, bullish-leaning Non-Extreme and bearish-leaning Non-Extreme:
- forward return at 30, 60, 120 and 240 minutes (only where the same-session data supports the horizon);
- directional follow-through rate;
- median return and interquartile range;
- maximum favourable and adverse excursion;
- sample count and excluded count with reasons.

For exactly-50 controls, report absolute return and realized volatility only; do not invent a direction.

The primary comparison is the difference in forward-return distributions and adverse excursion. Hit rate alone is insufficient. Price is the outcome/confirmation series, not an input to the crowd psychology class.

## 5. Leakage and robustness controls

- Freeze 70/30 thresholds before holdout analysis.
- Split chronologically; never randomly mix later dates into earlier training.
- Deduplicate overlapping events and avoid counting the same source reading multiple times.
- Report bullish and bearish results separately; do not hide asymmetry in a combined average.
- Use confidence intervals and date-clustered uncertainty where repeated observations occur within a session.
- Run a sensitivity check excluding days with missing/irregular intraday bars.
- Do not promote a result to a live score or trading rule based on an in-sample hit rate.

## 6. Approximate sample-size planning

For a simple two-group proportion comparison, two-sided 5% significance and 80% power, approximate independent observations per group are:

| Illustrative baseline vs effect | Approx. observations per group |
|---|---:|
| 40% vs 60% (20 percentage-point difference) | 97 |
| 40% vs 55% (15 percentage-point difference) | 173 |
| 40% vs 50% (10 percentage-point difference) | 387 |

These are planning illustrations only. Repeated readings within the same date are correlated, matching reduces effective sample size, and the actual requirement may be higher. Do not treat these numbers as a guarantee of statistical power.

## 7. Stop/go rule

Do not publish a comparative performance conclusion until:
- both Extreme and Non-Extreme groups have adequate observations in the same basis/keyword regime;
- all timestamp/cadence checks pass;
- the holdout period is untouched during threshold selection;
- uncertainty intervals are reported.

Until then, show archive counts and data-quality diagnostics only. No CE/PE signal, no live score contribution, no dashboard change, and no extra Trends request is authorized by this research plan.
