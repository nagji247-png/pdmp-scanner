# Intraday Market-Data Timestamp Feasibility — Archive Audit
Date: 2026-12-31
Scope: offline repository archive inspection only; research branch only.

## Executive finding

The current archive does **not** contain a sufficiently dense, synchronized intraday series of CE/PE, OI, and futures data for NIFTY, SENSEX, and BANKNIFTY. It contains mostly end-of-day records, plus a small number of isolated NIFTY option-premium snapshots. Therefore a reliable 5-minute or continuous intraday market-confirmation layer cannot be replayed from the current archive.

## 1. CE/PE and option data

### NIFTY option premium snapshots
File: `nse_option_premium_snapshots.json`
- 31 snapshots from 20-Nov-2026 to 31-Dec-2026.
- All records belong to the NIFTY option-chain snapshot series.
- Most snapshots are EOD at 15:40 or 15:45 IST.
- Only four isolated non-EOD captures appear:
  - 02-Dec 12:53:58 IST
  - 15-Dec 12:42:12 IST
  - 16-Dec 10:05:29 IST
  - 18-Dec 15:33:09 IST (near-close, not a regular cadence)
- There are no repeated 5-minute or 15-minute sequences. The isolated captures cannot establish persistence or intraday changes.
- Snapshot records include strike, CE/PE, LTP, volume, OI and underlying, but a single snapshot does not by itself establish OI change from a synchronized prior snapshot.

### Daily index option OI
File: `nse_index_option_oi.json`
- 103 daily records from 31-Jul-2026 through 30-Dec-2026.
- NIFTY: 103 records.
- BANKNIFTY: 103 records.
- SENSEX: no records in this NSE archive.
- These are daily UDiFF bhavcopy records with a session date, not intraday observation timestamps.
- Useful for EOD/next-session research, not live intraday confirmation.

### SENSEX options
The inspected archive inventory contains no equivalent timestamped BSE SENSEX option-chain snapshot series. This audit therefore cannot validate intraday SENSEX CE/PE confirmation.

## 2. Futures data

### NSE index futures (NIFTY / BANKNIFTY)
File: `nse_index_futures_archive.json`
- 70 daily records from 18-Sep-2026 through 30-Dec-2026.
- Includes NIFTY and BANKNIFTY IDF contract OI, change-in-OI and close.
- `captured_at` is when the archive was retrieved, not an intraday market observation timestamp.
- Records are daily EOD contract data.

### BSE SENSEX futures
File: `bse_sensex_futures_archive.json`
- 33 daily records from 12-Nov-2026 through 30-Dec-2026.
- Daily contract OI, change-in-OI and close.
- `captured_at` is archive retrieval time, not intraday observation time.
- Not suitable for reconstructing 5-minute futures positioning.

### Participant OI
File: `participant_oi_history.json`
- 425 daily records from 09-Apr-2025 through 31-Dec-2026.
- NSE participant totals by participant category, including CLIENT CE/PE and index-futures positioning.
- Daily market-wide aggregate; not index-specific and not intraday.
- Do not treat the same CLIENT aggregate as three independent confirmations for NIFTY, SENSEX and BANKNIFTY.

## 3. Price and signal timestamps

File: `market_signal_history.json`
- 38 records from 05-Nov-2026 through 31-Dec-2026.
- One captured daily signal record per stored date, with capture timestamp and index close/score context.
- The 31-Dec latest record was captured at 21:10 IST, after close.
- This is a daily archive, not a synchronized intraday price + options time series.

Existing NIFTY intraday bar archive has previously been found to mix 15-minute and 30-minute spacing. Until normalized and validated, it cannot be treated as a consistent fixed-window series. Equivalent complete intraday price coverage for SENSEX and BANKNIFTY has not been established.

## 4. Consequence for the Intraday Sentiment Divergence Detector

With current archives, the following is supportable:
- Crowd sentiment can be recorded at the actual Trends/card source timestamp.
- EOD market-data confirmation can be shown separately with its actual source date.
- Price outcome can be assessed over a defined daily or next-session window where price data exists.
- A divergence label can be shown only when sentiment and price timestamps are sufficiently comparable.

The following is **not** supportable from the current archives:
- 5-minute CE/PE confirmation.
- Intraday OI build-up / unwinding sequence.
- Reliable intraday futures positioning confirmation.
- Continuous market-data confirmation for all three indices.
- Divergence persistence duration based on synchronized 5-minute observations.

## 5. Safe research output format

For each index, retain separate fields:
- `crowd_direction` and `crowd_intensity` (with source timestamp and Trends reading age)
- `market_data_confirmation` (Bullish / Bearish / Mixed / Insufficient, with component, scope, source date/time and freshness)
- `price_direction` (window start/end, source and measured return)
- `relationship` (alignment / divergence / not evaluable)

If market data is absent or stale, state `INSUFFICIENT MARKET-DATA CONFIRMATION`; do not replace it with Neutral, zero, or a bearish/bullish vote.

## 6. Decision

Current archive is sufficient for exploratory daily/EOD comparisons, not a calibrated intraday confirmation engine. Continue research-only design and offline tests. Any new intraday market-data collection, higher-frequency snapshots, extra scans, or schedule changes requires explicit approval. No production code, scores, gauges, dashboard, or schedules were changed.
