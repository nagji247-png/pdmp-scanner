# 31 Dec 2026 — Six Market-Data Component Replay (Research Only)

**Purpose:** Establish exactly which of the six market-data categories were present in the archived 31 Dec point-in-time experimental score, which were withheld, and which source dates they used.
**Boundary:** This is the archived EOD research record, not the user's reported morning gauge snapshot. No intraday/morning composition is inferred.

## 1. Point-in-time record

The 31 Dec `market_signal_history.json` record was captured at **2026-12-31 18:11 UTC (23:41 IST)**. It stores the three index cards and their experimental market-data diagnostics. This is after the cash-market close.

The record's six market-data categories are:
1. EOD Option OI
2. ATM CE/PE
3. CLIENT CE/PE
4. CLIENT Index Futures
5. Index Futures (symbol-specific IDF)
6. Stock Basket breadth

News and Google Trends are outside this six-component market-data-only research score.

## 2. Archived 31 Dec exploratory results

| Index | Exploratory score | Components included | Components withheld |
|---|---:|---|---|
| NIFTY | **-1.21** | EOD Option OI, CLIENT CE/PE, CLIENT Futures, Stock Basket | ATM CE/PE, Index Futures |
| SENSEX | **-1.40** | CLIENT CE/PE, CLIENT Futures, Stock Basket | EOD Option OI, ATM CE/PE, Index Futures |
| BANKNIFTY | **+0.17** | EOD Option OI, CLIENT CE/PE, CLIENT Futures, Stock Basket | ATM CE/PE, Index Futures |

All three are explicitly labelled `EXPLORATORY · UNVALIDATED · EDUCATIONAL ONLY`. They are not validated market-direction scores and are not the morning readings (-5.60, -5.60, -7.88) supplied by the user.

## 3. Component-by-component evidence

### NIFTY
| Component | Value | Source date | Status in research score |
|---|---:|---|---|
| EOD Option OI | -1.69 | 30 Dec | Included |
| ATM CE/PE | unavailable | — | Withheld |
| CLIENT CE/PE | -2.1621 | 31 Dec | Included, shared market-wide |
| CLIENT Index Futures | -0.0521 | 31 Dec | Included as diagnostic |
| Index Futures | unavailable in that point-in-time record | latest archive then 30 Dec | Withheld |
| Stock Basket | -0.80 | 30 Dec | Included |

### SENSEX
| Component | Value | Source date | Status in research score |
|---|---:|---|---|
| EOD Option OI | unavailable | — | Withheld; NSE option archive not applicable/available |
| ATM CE/PE | unavailable | — | Withheld |
| CLIENT CE/PE | -2.1621 | 31 Dec | Included, shared market-wide |
| CLIENT Index Futures | -0.0521 | 31 Dec | Included as diagnostic |
| Index Futures | unavailable in that point-in-time record | — | Withheld; two comparable NSE IDF sessions unavailable |
| Stock Basket | -2.00 | 30 Dec | Included |

### BANKNIFTY
| Component | Value | Source date | Status in research score |
|---|---:|---|---|
| EOD Option OI | -0.65 | 30 Dec | Included |
| ATM CE/PE | unavailable | — | Withheld |
| CLIENT CE/PE | -2.1621 | 31 Dec | Included, shared market-wide |
| CLIENT Index Futures | -0.0521 | 31 Dec | Included as diagnostic |
| Index Futures | unavailable in that point-in-time record | latest archive then 30 Dec | Withheld |
| Stock Basket | +4.29 | 30 Dec | Included |

## 4. What the numbers actually mean

- Only **four of six categories** contributed to the archived exploratory score for NIFTY and BANKNIFTY; SENSEX had only three.
- ATM CE/PE and symbol-specific Index Futures did not contribute to any of the three 31 Dec archived exploratory scores.
- CLIENT CE/PE and CLIENT Futures are market-wide aggregates. The same values appear on all three index cards; they are not three independent index-specific observations.
- CLIENT Futures was marked `display_only: true` in the component evidence. Its inclusion in the exploratory weighted arithmetic does not upgrade its evidential status.
- NIFTY and BANKNIFTY EOD Option OI scores in this point-in-time record used source date 30 Dec, not 31 Dec.
- Stock Basket also used source date 30 Dec.
- The archived exploratory score is a weighted mean of available research components with progressive research weights. It is not a six-component equal-weight score and not a validated score.

## 5. Retrospective 31 Dec official EOD files — kept separate

The official 31 Dec NSE UDiFF Bhavcopy was fetched later at 20:44 UTC, after the 18:11 UTC market-signal record. It contains:
- NIFTY 05-Jan-2027 expiry: CE OI 176,408,115; PE OI 135,102,370; CE change -13,370,045; PE change +35,402,055.
- BANKNIFTY 25-Jan-2027 expiry: CE OI 10,204,950; PE OI 9,041,970; CE change +180,150; PE change +98,640.

The official 31 Dec NSE IDF file was also fetched later at 20:44 UTC:
- NIFTY 25-Jan-2027 IDF close 25,369; OI change +14,430.
- BANKNIFTY 25-Jan-2027 IDF close 63,146; OI change +24,900.

The official 31 Dec BSE SENSEX IDF file was fetched at 22:17 UTC:
- SENSEX 28-Jan-2027 IDF close 82,635.8; OI change +12,000.
- SENSEX 25-Feb-2027 IDF close 83,035.65; OI change +1,500.
- SENSEX 31-Dec expiry contract was expiry-day data and is not used as a clean directional signal.

These later-arriving files are valid retrospective EOD evidence, but they were **not available to the 18:11 UTC point-in-time experimental record**. They must not be silently inserted into that historical score or represented as morning evidence.

## 6. Answer to the morning-score question

The archived record proves a four-component/three-component EOD exploratory calculation after market close. It does **not** prove what the user's morning small gauges contained or how their reported -5.60/-7.88 scores were assembled.

The exact morning component contributions remain **UNKNOWN / INSUFFICIENT** until a timestamped morning snapshot of those six component inputs and their calculation is found. A later EOD score cannot reconstruct that missing snapshot.

## 7. Research and production boundary

- Repository history and archived files only.
- No new scan, Trends request, data collection, API polling, workflow/schedule change, dashboard edit, production score change or merge.
- All component results remain unvalidated research diagnostics.
