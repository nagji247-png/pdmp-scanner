# Yahoo Intraday Bar Cadence and Session-Boundary Audit — 2027-01-01

## Scope

Research-only inspection of the current `crowd_mood_history.json` archive and the code path that creates the stored NIFTY intraday bars. No provider request was made. No production code, dashboard, scoring, schedule, or data collection was changed by this audit.

## Archive counts

The archive contains 559 rows across 38 market dates (2026-11-05 through 2026-12-31).

| Observed date pattern | Dates | Rows per date | Observed start cadence | First IST timestamp | Last synthetic end |
|---|---:|---:|---:|---:|---:|
| Regular 30-minute spacing, earlier timestamp convention | 24 | 13 | 30 min | 09:00 | 15:30 |
| 15-minute spacing | 5 | 26 | 15 min | 09:00 | 15:45 |
| Regular 30-minute spacing, later timestamp convention | 9 | 13 | 30 min | 09:15 | 15:45 |
| **Total** | **38** | **559** | — | — | — |

The five 15-minute dates are 2026-12-11, 2026-12-14, 2026-12-15, 2026-12-16, and 2026-12-17.

All 559 stored rows have a recorded duration of 30 minutes. That duration is not independent provider evidence: `crowd_trap_detector.build_crowd_trap_snapshot` currently constructs every end timestamp as `start + 30 minutes`.

Fourteen of the 38 dates therefore have a final synthetic bar end at 15:45 IST, beyond the regular NSE session close of 15:30. The other 24 dates begin at 09:00 IST, before the 09:15 regular-session open.

## Code-path finding

1. `fetch_and_score.intraday_snapshot` requests Yahoo Finance history with `period="5d"`, `interval="30m"`, and `prepost=False`.
2. It forwards each returned index timestamp and OHLCV row to `build_crowd_trap_snapshot`.
3. `build_crowd_trap_snapshot` unconditionally labels every accepted row as a 30-minute bar by adding 30 minutes to its timestamp. It validates OHLC consistency and completion time, but does not validate actual timestamp spacing, duplicates/overlaps, or NSE session boundaries.
4. `crowd_mood_intraday.update_archive` copies those already-labelled rows into `intraday_30m_bars`.

Thus, the archive's duration field cannot prove that the upstream candle itself was a complete 30-minute candle. The five 15-minute cadence dates demonstrate why request parameters alone are insufficient.

## Research impact

- The five 15-minute cadence sessions must not be treated as valid 30-minute observations.
- Bars beginning before 09:15 or ending after 15:30 must not enter regular-session forward-return horizons.
- A same-day gap, overlap, duplicate start, or irregular cadence must be reported and quarantined rather than silently interpreted as a normal 30-minute sequence.
- Historical event studies should use the independent timestamp-alignment validator and its explicit eligibility/exclusion reasons; do not repair or re-time these historical rows by assumption.
- The existing research validator already rejects non-30-minute duration and irregular within-session cadence for event alignment. It does not retroactively fix the stored archive or live signal snapshot.

## Root-cause status

The exact reason Yahoo returned 15-minute-spaced timestamps on those five dates, or why the timestamp convention differs across the archive periods, is **not established** by the archived rows. Do not attribute this to a confirmed Yahoo outage, provider defect, or code-side interval change without raw provider responses and their metadata.

## Recommended isolated follow-up

Before any production change is considered, add a separately reviewed ingestion-quality gate that:

1. retains the raw provider timestamp and source metadata;
2. validates each market date independently;
3. verifies actual candle duration where the provider exposes it;
4. rejects duplicate/overlapping starts and non-30-minute cadence for a 30-minute study;
5. excludes bars outside 09:15–15:30 IST, including partial opening/closing candles;
6. quarantines a bad session with a machine-readable reason instead of fabricating a 30-minute end time;
7. has unit tests for 15-minute spacing, missing intervals, duplicates, overlaps, pre-open rows, and the 15:15 closing-bar boundary.

This is a research recommendation only. No production activation or live signal change is authorized by this report.
