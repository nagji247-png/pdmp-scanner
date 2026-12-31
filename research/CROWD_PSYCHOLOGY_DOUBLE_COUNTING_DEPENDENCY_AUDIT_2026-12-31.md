# Four-Indicator Dependency & Double-Counting Audit

**Date:** 2026-12-31  
**Scope:** Research specification review using the existing archived audits and engine definition. No new provider calls, scans, or production changes.  
**Status:** Design guardrail; no combined score approved.

## Executive conclusion

The four proposed indicators are **not four independent sources of evidence**. They reuse overlapping raw inputs and, in two cases, measure different time-patterns of the same underlying stream.

A single additive Crowd Psychology composite would double-count evidence unless the dependency structure is explicitly controlled.

The safest current design is to keep four separate diagnostic outputs, but **do not add their scores together**:

- FOMO/Panic and Exhaustion are different temporal interpretations of the same Trends activity stream.
- Herd Synchronization and Belief–Position Gap reuse the same Trends and CLIENT positioning channels.
- CLIENT CE/PE and CLIENT index-futures measures are correlated views of the same market-wide participant dataset, not independent votes.
- Price confirmation/divergence is an outcome/context layer and must never enter a psychology score.

## 1. Raw-source ownership

Each raw source should be computed and quality-checked once, then reused by dependent diagnostics. It must not be treated as a fresh independent vote each time it appears.

| Raw source | What it can represent | Main limitations |
|---|---|---|
| Google Trends directional activity | Search-attention direction, intensity, breadth and temporal change | Searchers are not necessarily traders; sparse historical slot archive; query-set/basis dependence |
| CLIENT CE/PE participant OI | Market-wide option long-quantity composition proxy | Not net delta, not direct directional exposure, not index-specific, not same population as Trends |
| CLIENT index-futures participant OI | Market-wide futures long/short aggregate | Same participant dataset as CE/PE; daily snapshot; no direct intraday sequence |
| Index news tone | News-source sentiment proxy by index where archived | Historical series and evidence coverage are insufficient in current archive |
| Price | Subsequent market response / confirmation / divergence | Outcome variable only; prohibited from psychology inputs |

## 2. Dependency matrix

Legend: **Primary** = directly used; **Derived** = same raw source transformed; **Context only** = not part of score.

| Indicator | Trends activity | CLIENT CE/PE | CLIENT Futures | News tone | Price |
|---|---|---|---|---|---|
| FOMO / Panic | Primary: absolute intensity, acceleration, breadth, persistence | Exclude from base formula; optional corroboration only if not separately counted | Exclude | Exclude from base formula | Context only |
| Herd Synchronization | Primary: directional channel | Primary: positioning channel | Correlated secondary view; do not count as another vote | Primary only when validated and time-aligned | Context only |
| Belief–Position Gap | Primary: belief/search proxy | Primary: position proxy | Do not substitute as an independent second positioning vote | Not required | Context only |
| Crowd Exhaustion | Primary: decay after a proven prior build-up | Not required for attention-exhaustion definition | Not required | Not required | Outcome/context only |
| Capitulation Watch | Supporting attention sequence | Position-change evidence required | Same positioning family, not independent corroboration | Context/evidence | Subsequent outcome only |

## 3. Exact double-counting traps

### Trap A — FOMO/Panic + Exhaustion

Both derive from the same Trends activity sums, term breadth and slot persistence.

- FOMO/Panic asks whether activity is unusually high and expanding.
- Exhaustion asks whether activity previously built up and is now decaying.

They are different states in one activity lifecycle, not two independent bullish/bearish votes. If activity rises and later falls, the same sequence must not add both a historical FOMO score and an Exhaustion score into a composite.

**Rule:** model them as mutually exclusive or time-state diagnostics for each side at a given observation. Exhaustion cannot activate without a previously verified elevated build-up. A missing/failed slot breaks the sequence.

### Trap B — Herd Synchronization + Belief–Position Gap

Both use Trends and CLIENT positioning.

- Herd asks whether independent source directions agree.
- Belief–Position Gap measures the disagreement between the Trends belief proxy and CLIENT CE/PE positioning proxy.

When Trends and CLIENT agree, the same pair of source values creates both a Herd agreement reading and a near-zero Gap. When they disagree, the same pair creates both a lower Herd agreement and a large Gap.

These are two mathematical descriptions of the same cross-channel relationship, not two independent observations.

**Rule:** show Herd agreement and Belief–Position Gap side by side as diagnostics, but do not add both into a total score. If a future composite is ever validated, choose one representation or use a dependency-aware model that explicitly accounts for the shared inputs.

### Trap C — CLIENT CE/PE + CLIENT Futures

Both originate from the same CLIENT participant-wise OI record. They represent different instrument groups, but they share participant classification, reporting date, aggregate scope and potential data-quality/positioning biases.

**Rule:** they may be displayed as two positioning descriptors, but cannot count as two independent participants/channels in Herd Synchronization. At most, treat them as one CLIENT positioning family with an internal consistency/conflict label.

### Trap D — Trends directional share + absolute activity

Directional share is calculated from bullish and bearish activity. FOMO/Panic must not count share, absolute sums, breadth and acceleration as if each were independent evidence. Share is a composition statistic derived from the same sums.

**Rule:** use absolute activity, breadth and temporal change as the FOMO/Panic dimensions. Show directional share as a descriptive field, not an extra weighted vote.

### Trap E — Price confirmation + psychology

Price direction can confirm or contradict a psychology reading, but including it in the psychology score would leak the outcome/context back into the predictor.

**Rule:** price stays in a separate confirmation/divergence layer. It may be used later as the validation target.

## 4. Recommended non-overlapping architecture

Do not create one grand additive score at this stage. Use three layers:

### Layer 1 — Behavioural state from Trends

- **FOMO / Panic:** current absolute activity pressure, breadth and acceleration.
- **Exhaustion:** decline from a previously established high-activity state.

These two should be represented as a lifecycle/state machine, not summed.

### Layer 2 — Cross-channel relationship

Use Trends and one CLIENT positioning-family direction, plus news only when a genuinely historical, time-aligned news series exists.

Show:
- **Herd agreement:** number of valid independent source families agreeing.
- **Belief–Position Gap:** signed distance between Trends and CLIENT CE/PE proxies.

They remain separate explanatory views, but only one may contribute to any future aggregate cross-channel score. News may become a third source family only after history, coverage, freshness and independence are verified.

### Layer 3 — Outcome/context

- Price confirmation/divergence.
- Subsequent 30-minute / daily outcomes.
- Trap/follow-through statistics.

No price or outcome field may feed back into Layers 1 or 2.

## 5. Research status of each indicator

| Indicator | Conceptual independence | Current data readiness | Current decision |
|---|---|---|---|
| FOMO / Panic | Shares Trends source with Exhaustion | Insufficient continuous slot history | Research only; no score |
| Herd Synchronization | Cross-source relationship, but overlaps Gap | Partial, event-selected, no historical news series | Research only; no score |
| Belief–Position Gap | Same Trends + CLIENT pair as Herd | Partial daily match; 26 matched dates | Research only; descriptive only |
| Exhaustion | Shares Trends source with FOMO/Panic | No complete non-extreme slot sequence | Research only; no score |
| Capitulation | Needs positioning-change and stress evidence | Not established by daily aggregate archive | Not measurable currently |

## 6. Rules before any future combined score

1. One raw source family must not cast multiple independent votes.
2. Derived fields (share, net, long-share, acceleration) must retain parent-source lineage.
3. CLIENT CE/PE and Futures are one positioning family for agreement counting.
4. FOMO/Panic and Exhaustion are temporal states, not additive indicators.
5. Herd and Belief–Position Gap are alternative summaries of overlapping cross-channel inputs; never sum both naively.
6. Price is excluded from all psychology calculations.
7. Missing/stale/failed inputs reduce coverage; they are never zero-filled.
8. Any composite requires a predeclared dependency-aware model, enough complete observations, and chronological out-of-sample testing against simple baselines.
9. No fixed weights are approved by this audit.
10. No production activation without explicit user approval.

## Decision

The four indicators can remain as separate research diagnostics, but **there should be no combined four-indicator score** using the current design/data. The next valid step is to define a source-lineage and state-transition table, then test each diagnostic independently when complete historical inputs become available.

No production code, dashboard, gauges, PDMP scoring, schedules, scan frequency, Google Trends request volume, or data collection was changed.
