# Crowd Psychology Historical Data Availability Audit

**Audit date:** 2026-12-31  
**Scope:** Existing repository archives on `main`; read-only inspection.  
**Purpose:** Determine which proposed psychology indicators can be tested without new provider calls or production changes.

## 1. Existing archive inventory

| Archive | Observed records | Date coverage | What it supports |
|---|---:|---|---|
| `crowd_mood_history.json.events` | 86 | 2026-10-20 to 2026-12-31 | Extreme-event context only |
| Fresh `now_1d_anchor_relative` events | 47 | within above range | Sparse extreme Trends observations |
| Legacy daily crowd events | 38 | within above range | Legacy daily-only context; not comparable with fresh Trends |
| `price_snapshots` | 6,564 | 2026-11-11 to 2026-12-31 | Scan-time quotes for NIFTY, SENSEX, BANKNIFTY |
| `intraday_30m_bars` | 559 | 2026-11-05 to 2026-12-31 | NIFTY intraday price confirmation |
| `participant_oi_history.json.records` | 425 | 2025-04-09 to 2026-12-31 | Daily CLIENT/FII/DII/PRO aggregate participant OI |

Counts are from the repository files as observed on the audit date. They describe archive size, not independent sample size or validated signal observations.

## 2. Critical gaps

1. **No complete historical Trends slot series:** the crowd event archive stores only extreme events. It does not retain every successful 07:30/09:30/11:30/13:30/20:30 observation.
2. **No per-query historical weights:** the archive does not retain the full 35-term values, nonzero coverage, or absolute bullish/bearish sums for each slot. Therefore acceleration, persistence, breadth and query-level concentration cannot be reconstructed.
3. **No event outcomes in this archive:** all 86 event rows have empty `outcomes`. The separate legacy `crowd_events.json` outcome series is a different daily rule and must not be silently merged with these events.
4. **Positioning is daily aggregate:** CLIENT participant OI can be tested as a market-wide daily proxy, but cannot be assigned to NIFTY, SENSEX and BANKNIFTY separately. It is not the same population as Google searchers.
5. **Price history is asymmetric:** scan-time snapshots cover all three indices, while the archived 30-minute bars inspected here are NIFTY only.

## 3. Indicator testability decision

| Proposed indicator | Historical test status | Reason |
|---|---|---|
| FOMO Pressure | **Not testable yet** | Requires complete per-slot bullish absolute activity, query coverage and comparable history; only sparse extreme-event summaries exist. |
| Panic Pressure | **Not testable yet** | Same missing series, mirrored bearish side. |
| Herd Synchronization | **Partially testable** | Some dated Trends extreme events, daily participant OI and price snapshots exist, but not complete same-time cross-source observations. Any result would be exploratory only. |
| Belief–Position Gap | **Partially testable, daily only** | Daily CLIENT aggregates and sparse Trends events can be date-matched for a limited event study, but cannot establish intraday lead/lag or index-specific positioning. |
| Capitulation Watch | **Not testable yet** | Needs continuous multi-session attention and positioning history aligned to market dates; the Trends archive is event-triggered and incomplete. |
| Price confirmation/divergence | **Testable in a limited NIFTY study** | 559 completed 30-minute NIFTY bars and scan-time quotes exist. It is price evidence only, not proof of crowd psychology. |

## 4. Safe next research step

- Do not backfill missing Trends values from current Google Trends or infer them from event labels.
- Do not make extra Google requests, scans, retries, schedules or polling for this experiment.
- Run only an offline, date-matched exploratory study of **daily Belief–Position Gap** on dates where a fresh Trends event and verified CLIENT record coexist. Report coverage, unmatched dates and sample size; do not call it a predictive signal.
- Separately inspect the 559 NIFTY bars for price follow-through after archived extreme events, clearly labeling the event sample as selected/extreme-only and subject to selection bias.
- For future validation, preserve each already-existing successful scheduled reading's timestamp, same 35-term query set, per-term weights, absolute bull/bear sums, nonzero coverage, source basis, and aligned daily participant OI snapshot. This is a data-retention requirement for future observations, not permission to add calls or alter production now.

## 5. Isolation and decision

This audit is research-only. It changes no production Python, dashboard UI, scoring, existing Crowd Mood gauge, mini gauges, workflow schedules, Google Trends request volume, or data collection. The Draft PR must remain unmerged until the user explicitly approves any implementation.
