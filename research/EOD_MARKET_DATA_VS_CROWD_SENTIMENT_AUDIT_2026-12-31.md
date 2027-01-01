# 31 Dec 2026 — EOD Market Data vs Crowd Sentiment Audit

**Status:** Research-only, retrospective EOD audit. Not a morning/intraday reconstruction and not a trading signal.
**Repository:** `nagji247-png/pdmp-scanner`
**Branch:** `research/crowd-psychology-engine-spec`

## 1. Question and boundary

The reported morning readings were NIFTY -5.60 BEARISH, SENSEX -5.60 BEARISH, BANKNIFTY -7.88 EXTREMELY BEARISH, with Google Trends EXTREMELY BEARISH. This audit asks what the archived market-data sources show for the **31 Dec EOD session**, separately from crowd sentiment.

EOD records captured after the session cannot establish what CE/PE, OI or Futures showed at the morning reading time. They must not be backdated or treated as intraday confirmation.

## 2. Crowd sentiment record

The point-in-time market signal record for 31 Dec stores five successful Google Trends slots, all on `now_1d_anchor_relative`:

| IST slot | Bull share | Bear share | Neutral share | Directional crowd % |
|---|---:|---:|---:|---:|
| 07:30 | 0.1% | 3.3% | 96.6% | 2.4% |
| 09:30 | 0.2% | 3.5% | 96.3% | 5.5% |
| 11:30 | 0.2% | 2.9% | 96.9% | 6.1% |
| 13:30 | 0.3% | 2.1% | 97.7% | 12.0% |
| 20:30 | 0.6% | 0.0% | 99.4% | 100.0% |

The 20:30 ratio is not evidence of broad bullish conviction: neutral share was 99.4% and absolute bull sum only 0.6%. The 20:30 slot was after market close and cannot explain the intraday price move.

## 3. Index-specific EOD option OI

The official NSE F&O UDiFF Common Bhavcopy archive contains both 30 Dec and 31 Dec session records. On 31 Dec, nearest-expiry EOD aggregate OI was:

| Index | Expiry | CE OI | PE OI | CE change in OI | PE change in OI |
|---|---|---:|---:|---:|---:|
| NIFTY | 05-Jan-2027 | 176,408,115 | 135,102,370 | -13,370,045 | +35,402,055 |
| BANKNIFTY | 25-Jan-2027 | 10,204,950 | 9,041,970 | +180,150 | +98,640 |

The archive's rolling five-session nearest-expiry PE/CE balance diagnostic was NIFTY **-1.77** and BANKNIFTY **-0.61**, both explicitly preliminary and not validated. These are index-specific diagnostics, not a validated intraday signal. The formula and expiry roll matter; they should not be described as a direct measure of all option buyers' directional conviction.

For NIFTY, the separate option-premium snapshot archive has 30 Dec and 31 Dec snapshots at 15:45 IST, both for 05-Jan-2027 expiry. On the 145 common strike/side contracts:
- CE: 79 common contracts; summed OI 2,946,536 → 2,735,567 (change -210,969; -7.16%).
- PE: 66 common contracts; summed OI 1,547,974 → 2,071,970 (change +523,996; +33.85%).
- 85 distinct strikes had both CE and PE sides represented in the common set.

This is a same-expiry, common-contract comparison, but it is still a single EOD snapshot pair, not a sequence. OI increase alone does not identify whether positions were bought or written, and premium/underlying context is needed. It is not a validated directional score.

BANKNIFTY has the daily UDiFF OI aggregate above; the inspected premium-snapshot archive is NIFTY-only. No equivalent timestamped intraday BANKNIFTY chain sequence was established.

## 4. CLIENT participant OI — market-wide, not index-specific

The official participant-wise OI records for 30 and 31 Dec show the following CLIENT changes:

| CLIENT field | 30 Dec | 31 Dec | Change |
|---|---:|---:|---:|
| Index CE long | 3,380,947 | 3,248,290 | -132,657 |
| Index CE short | 3,059,620 | 3,150,723 | +91,103 |
| Index PE long | 2,006,962 | 2,532,554 | +525,592 |
| Index PE short | 2,495,545 | 2,978,468 | +482,923 |
| Index Futures long | 172,747 | 172,971 | +224 |
| Index Futures short | 56,214 | 57,631 | +1,417 |
| Index Futures net | 116,533 | 115,340 | -1,193 |

Using the repository's documented CLIENT CE/PE daily-change formula, the 31 Dec market-wide diagnostic is **-2.1621**. The raw Futures net change is -1,193; the corresponding direct-orientation diagnostic is **-0.0521**. Note that CLIENT Index Futures net position remained positive at +115,340; the small negative diagnostic reflects the day's change, not a net-short position.

These are one shared market-wide CLIENT aggregate. They must not be copied into NIFTY, SENSEX and BANKNIFTY as three independent confirmations. The data does not identify which index or contract generated the position changes.

## 5. Index Futures EOD archive

The 31 Dec NSE IDF archive provides symbol-specific contract rows:

| Index | Expiry | 30 Dec close | 31 Dec close | 31 Dec change in OI |
|---|---|---:|---:|---:|
| NIFTY | 25-Jan-2027 | 25,249.6 | 25,369.0 | +14,430 |
| BANKNIFTY | 25-Jan-2027 | 62,963.4 | 63,146.0 | +24,900 |

Both front common-expiry IDF closes rose and OI increased. This is consistent with price-up/OI-up positioning for those particular contracts, but it does not reveal trader identity or prove net long buildup without the full participant/contract-side context. It is EOD evidence, not morning evidence.

The BSE SENSEX IDF archive shows:
- 31 Dec expiry contract OI fell by 21,400 to 4,520, with expiry on that date; this is expiry-day data and should not be read as a clean directional signal.
- 28-Jan-2027 SENSEX IDF OI rose by 12,000 to 36,650; its close rose from 82,346.5 to 82,635.8.
- 25-Feb-2027 SENSEX IDF OI rose by 1,500 to 3,400; its close rose from 82,813.85 to 83,035.65.

These are BSE SENSEX index futures, not SENSEX options. The inspected repository archives did not establish a matching SENSEX option-chain/OI dataset for this session.

## 6. EOD price outcome

The 31 Dec point-in-time market record reports:
- NIFTY close 25,309.90; day change +0.92%.
- SENSEX close 82,249.19; day change +0.86%.
- BANKNIFTY close 62,959.55; day change +0.49%.

All three indices finished higher, opposite to the reported morning crowd direction. This confirms a **sentiment/price divergence at the day-outcome level**, but does not reconstruct the exact intraday path or establish what the morning market-data components showed.

## 7. Separation and conclusion

| Dimension | What the archive supports | What it does not prove |
|---|---|---|
| Crowd sentiment | Morning/midday Trends archive had bearish tilt; directional activity was thin and neutral share very high | Broad, high-conviction panic across search participants |
| Index-specific EOD options | NIFTY and BANKNIFTY nearest-expiry OI diagnostics were modestly negative; NIFTY common-contract snapshot showed PE OI rising and CE OI falling | Morning option positioning or buyer/writer identity |
| CLIENT CE/PE | Market-wide daily-change diagnostic -2.1621 | Three separate index confirmations |
| CLIENT Futures | Small negative daily-change diagnostic -0.0521; net position remained positive | Market-wide net short positioning |
| Index Futures | NIFTY and BANKNIFTY Jan IDF closes and OI both rose; SENSEX Jan/Feb IDF closes and OI rose | Intraday confirmation or participant-side intent |
| Price outcome | All three indices closed higher | Exact reversal time/path from incomplete intraday archive |

**Research conclusion:** 31 Dec EOD evidence is mixed, not uniformly bearish. The NIFTY/BANKNIFTY nearest-expiry option-OI diagnostics and market-wide CLIENT CE/PE daily-change diagnostic lean negative, while the comparable January NIFTY/BANKNIFTY IDF contracts show price-up/OI-up and SENSEX January/February IDF contracts also rose with OI. The three indices closed higher.

Therefore the correct case label remains:

**Extreme Bearish Crowd Sentiment — Bullish Market Divergence**

Do not relabel the original sentiment as false or failed. Do not claim EOD data confirms the morning sentiment. The exact morning CE/PE/OI/Futures contribution remains **UNKNOWN / INSUFFICIENT** because there is no synchronized morning snapshot for all three indices and no saved morning component snapshot proving the experimental gauge composition.

## 8. Safety and scope

- Offline repository archive analysis only; no Google Trends request, scan, new market-data collection, schedule, workflow, production score, dashboard or production file was changed.
- All diagnostics remain exploratory/unvalidated.
- No numeric composite market-data confirmation score is proposed.
