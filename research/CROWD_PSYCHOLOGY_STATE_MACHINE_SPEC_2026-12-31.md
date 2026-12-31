# Crowd Psychology State Machine — Research Specification

**Date:** 2026-12-31  
**Status:** Research-only design; not calibrated and not approved for production.  
**Scope:** State definitions, transition gates, missing-data behavior and separation of psychology from price outcomes. Existing archived research only; no new provider calls, scans or data collection.

## 1. Objective

Represent the evolution of directional crowd attention as a sequence of evidence-based states rather than treating every reading as an isolated score.

The state machine must:
- run independently for bullish and bearish attention;
- distinguish low attention from missing data;
- require a prior build-up before calling exhaustion;
- avoid turning a percentage-share change into FOMO/Panic;
- prevent duplicate votes across overlapping indicators;
- keep price confirmation and reversal outcomes outside the psychology state.

A bullish-side state and bearish-side state may coexist as mixed activity. The system must not force the market into one single direction.

## 2. State definitions

| State | Meaning | Minimum evidence concept |
|---|---|---|
| INSUFFICIENT / BROKEN SERIES | Cannot safely classify the current state | Missing, stale, failed, incompatible or insufficiently covered observations |
| QUIET / THIN | Valid data shows low absolute activity | Absolute activity below its historical reference band and narrow breadth |
| BUILDING | Directional activity is increasing | Comparable absolute activity rise, breadth expansion or both, without enough evidence for pressure |
| FOMO / PANIC PRESSURE | Unusually strong one-sided activity is accelerating | High absolute intensity plus meaningful acceleration and breadth/persistence gates |
| CROWDED | Activity remains unusually high but is no longer accelerating materially | Elevated absolute intensity and broad participation, with acceleration flattening |
| EXHAUSTION WATCH | Previously elevated activity is now decaying | Verified prior high/build-up followed by falling absolute activity and contracting breadth/persistence |
| CAPITULATION CANDIDATE | Severe one-sided stress with credible evidence of position exit/withdrawal | Separate positioning/exit evidence and independent validation; not inferable from Trends alone |

**Important:** POSSIBLE REVERSAL is not a psychology state. It belongs to the separate price/outcome layer. Exhaustion does not imply a reversal.

## 3. State machine flow

For each side independently:

INSUFFICIENT → QUIET → BUILDING → FOMO/PANIC PRESSURE → CROWDED → EXHAUSTION WATCH

Permitted paths:
- QUIET → BUILDING when comparable activity starts expanding.
- BUILDING → QUIET if the expansion fails and activity returns to its low band.
- BUILDING → FOMO/PANIC PRESSURE only after the pressure gates pass.
- FOMO/PANIC PRESSURE → CROWDED when activity remains high but acceleration cools.
- FOMO/PANIC PRESSURE → EXHAUSTION WATCH only if a prior elevated phase is followed by validated decay.
- CROWDED → EXHAUSTION WATCH when activity and breadth contract after the elevated phase.
- EXHAUSTION WATCH → QUIET after activity settles into its low band for the required valid observations.
- Any state → INSUFFICIENT / BROKEN SERIES when the sequence is invalid or cannot be compared.

No direct transition from QUIET to EXHAUSTION is allowed. No direct transition from low activity to CAPITULATION is allowed.

## 4. Transition gates

Thresholds must be learned from comparable historical distributions and frozen before holdout testing. No numeric cut-offs are approved by this specification.

### A. QUIET → BUILDING

Require:
1. Valid source timestamp and freshness.
2. Same query-set version, timeframe, anchor and Trends basis as the comparison slot.
3. Absolute directional activity rises by a meaningful amount beyond the historical noise floor.
4. Preferably breadth expands; if breadth does not expand, label the move NARROW BUILD-UP, not broad crowd building.

A share percentage rising only because the opposite side fell does not qualify.

### B. BUILDING → FOMO / PANIC PRESSURE

Require all core gates:
1. Absolute same-side activity is high relative to the comparable historical reference distribution.
2. Absolute acceleration is meaningful, not merely a large percentage from a tiny denominator.
3. Breadth crosses a predeclared meaningful activity floor and expands.
4. Persistence is observed over consecutive successful comparable slots.
5. Minimum history and coverage gates pass.

If intensity is high but breadth remains narrow, classify as CONCENTRATED SPIKE — REVIEW, not confirmed FOMO/Panic.

### C. FOMO / PANIC PRESSURE → CROWDED

Require:
1. Absolute activity remains in an elevated historical band.
2. Breadth remains broad enough to support a crowd-wide label.
3. Acceleration has flattened or ceased to be unusually positive.
4. No missing/failed slot invalidates the sequence.

Interpretation: attention remains one-sided and elevated, but the fresh expansion phase has cooled.

### D. CROWDED / PRESSURE → EXHAUSTION WATCH

Require:
1. A documented prior BUILDING and elevated PRESSURE/CROWDED state.
2. A meaningful decline in absolute activity, not merely directional share.
3. Breadth contraction or clear persistence loss.
4. At least the predeclared number of valid comparable observations confirming decay.
5. No intervening failed, stale or incompatible slot that breaks the sequence.

A falling activity reading without prior build-up is LOW / FADING ATTENTION, not exhaustion.

### E. EXHAUSTION WATCH → QUIET

Require activity to return to the low reference band and remain there for the predeclared number of valid observations. If activity rises again, transition back to BUILDING or PRESSURE only after the relevant gates pass.

### F. CAPITULATION CANDIDATE

Keep separate from the Trends-only state machine. It requires:
- a verified stress episode;
- broad and persistent one-sided crowd activity;
- time-aligned evidence of position reduction/exit;
- evidence that the position change is not merely expiry, rollover, hedging or a reporting artifact;
- subsequent independent validation.

Current daily market-wide CLIENT aggregates do not establish forced exits. Therefore this state is currently NOT MEASURABLE.

## 5. Missing data, freshness and sequence integrity

Missing data is not a state of zero activity.

- Failed scheduled slot: mark the sequence broken; do not carry forward the previous reading.
- Stale source timestamp: do not use it for a transition.
- Changed query set, anchor, timeframe or basis: start a new comparable sequence.
- Duplicate source timestamp: deduplicate; do not count as another observation.
- Insufficient term coverage: do not infer low activity.
- A long gap between observations: do not treat the observations as consecutive slots.
- Recovery after a broken sequence: require the full consecutive-valid-observation gate again.

The user-facing research label should distinguish INSUFFICIENT DATA, STALE, SERIES BROKEN, and valid QUIET. These are not interchangeable.

## 6. Dual-side and conflict handling

Bullish and bearish state machines run separately.

Examples:
- Bullish BUILDING + Bearish QUIET: bullish attention is increasing, but this alone is not FOMO.
- Bullish PRESSURE + Bearish PRESSURE: both sides are active; label TWO-SIDED HIGH ACTIVITY, not a forced one-way crowd state.
- Bullish CROWDED + Bearish BUILDING: show both states; do not collapse into a single direction.
- Both QUIET: valid low attention, only if both sides have adequate coverage.
- One side insufficient: combined classification is incomplete; do not silently infer the missing side.

Directional share may be displayed as descriptive composition, but it is not an extra independent vote on top of absolute activity.

## 7. Separate cross-channel diagnostics

Herd Synchronization and Belief–Position Gap do not determine the Trends activity state.

They are a separate cross-channel relationship layer:
- Trends directional balance vs one CLIENT positioning-family direction.
- CLIENT CE/PE and Futures can be displayed as separate descriptors, but together count as one CLIENT source family for agreement.
- News becomes another source family only after validated, time-aligned historical coverage exists.
- Herd agreement and Belief–Position Gap must not be added as independent scores because they reuse the same Trends/CLIENT pair.

A cross-channel mismatch may annotate a state, e.g. PRESSURE + POSITIONING DISAGREEMENT, but must not silently change the Trends activity state.

## 8. Separate price/outcome layer

Price is not a state-machine input.

After a state is timestamped and frozen, price may be evaluated separately:
- CONFIRMS;
- DIVERGENCE;
- MIXED;
- UNAVAILABLE.

A possible reversal may be discussed only as an outcome observation after price evidence appears. Do not label Exhaustion as reversal, or use price movement to retroactively change the psychology state.

## 9. Current archive readiness

The existing archive contains selected extreme events, not a complete sequence of every valid scheduled Trends slot. It lacks continuous per-term values, full absolute sums, breadth and explicit non-extreme observations.

Therefore:
- the state machine can be specified conceptually;
- current data cannot reliably replay the full state sequence;
- no current numeric state score or historical transition accuracy is claimed;
- FOMO/Panic and Exhaustion remain uncalibrated;
- Capitulation remains not measurable;
- the current 26-date Trends/CLIENT match remains exploratory only for cross-channel relationships.

No new scans, requests, polling, schedules, retries or retention changes are authorized by this specification.

## 10. Validation plan before any implementation

1. Build a complete sequence only from already retained comparable valid observations; do not invent missing slots.
2. If historical sequence coverage is inadequate, keep the state machine as a design only until future data-retention changes are explicitly approved.
3. Predeclare the historical reference windows, meaningful activity floor, transition thresholds, consecutive-slot requirements and cooldown rules.
4. Replay the state machine chronologically; prevent look-ahead by using only information available at each state timestamp.
5. Measure state frequency, duration, false transitions, broken-series rate and coverage.
6. Evaluate later price outcomes separately at predeclared horizons, with matched non-extreme controls and out-of-sample testing.
7. Compare against simple baselines; do not claim predictive value from state labels alone.
8. Keep all outputs research-only until explicit approval.

## Decision

Adopt this as the research design for state transitions, not as a calibrated or live model. The key safeguard is that FOMO/Panic and Exhaustion are successive phases of one activity process, while Herd and Belief–Position Gap are separate descriptions of shared cross-channel inputs. No four-signal additive score is permitted by this specification.

No production files, dashboard UI, gauges, PDMP scoring, schedules, scan frequency, Google Trends request volume, or data collection were changed.
