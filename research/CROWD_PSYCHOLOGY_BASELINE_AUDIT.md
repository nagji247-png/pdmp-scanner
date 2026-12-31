# Crowd Psychology Baseline Audit

Status: research-only descriptive audit. No production logic or dashboard changes.

## Data inspected

- Source: crowd_events.json on main, current repository snapshot dated 2026-12-31.
- Event rule: fetch_and_score.py update_crowd() records a daily event only when directional crowd_pct is extreme (>= 70 bullish or <= 30 bearish).
- Outcome rule: for each unresolved event, choose the first available NIFTY daily return with a date later than the event date. Mark "followed" when the crowd direction matches the sign of that return; otherwise mark "trap".
- This is a next-available-session directional label, not a same-day/intraday outcome and not an index-specific three-index outcome.

## Observed counts

There are 38 stored events: 37 resolved and 1 pending (2026-12-31). The 37 resolved events cover 2026-10-20 through 2026-12-30.

| Crowd direction | Resolved events | Followed | Trap | Trap rate |
|---|---:|---:|---:|---:|
| Bullish | 24 | 12 | 12 | 50.0% |
| Bearish | 13 | 5 | 8 | 61.5% |
| Total | 37 | 17 | 20 | 54.1% |

Overall, the current small sample shows 20/37 (54.1%) extreme-crowd events were labelled traps under this specific next-available-NIFTY-session rule. Bullish events were split evenly. Bearish events had a higher observed trap share, but only 13 bearish observations exist.

## What this does and does not mean

- It is a descriptive audit of the existing event archive, not proof of a tradable contrarian edge.
- The sample is small, selected only on extreme crowd readings, and not a randomized or out-of-sample test.
- A "trap" means only that the next available NIFTY daily return had the opposite sign to the recorded crowd direction. It does not measure return size after costs, drawdown, entry/exit feasibility, or subsequent multi-session path.
- Consecutive events and overlapping market regimes may not be independent.
- It covers NIFTY returns only. Do not present these results as validated for SENSEX or BANKNIFTY.
- The historical crowd percentages and phrase/query composition may have changed over time. Legacy records and newer scan bases must not be pooled blindly.

## Psychology research implications

1. Do not hard-code "extreme bullish = sell" or "extreme bearish = buy".
2. Test whether FOMO/Panic acceleration, Herd Synchronization, or Belief–Position Gap separates traps from followed events better than the existing extreme-direction baseline.
3. Preserve the event timestamp, exact Trends basis, query-set version, crowd direction, positioning timestamp, and next-session return in every future research row.
4. Evaluate 1-session and 3-session outcomes separately, using time-ordered walk-forward validation.
5. Report both directional hit rate and return distribution; do not use hit rate alone.
6. Keep Price out of psychology features, but use later price outcomes only as the validation target.

## Next audit required

Before claiming an improved psychology signal, reconstruct the full event table from the stored archive, verify that each event's Trends observation predates its outcome window, identify repeated/overlapping event dates and query-set changes, and compare candidate indicators against the 37-event baseline. If the historical source timestamps or query-set versions cannot be verified for a row, exclude it from the strict validation set and report the reduced sample size.
