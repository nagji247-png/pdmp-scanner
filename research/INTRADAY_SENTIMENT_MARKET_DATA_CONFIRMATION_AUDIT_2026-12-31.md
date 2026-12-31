# Intraday Crowd Sentiment vs Market-Data Confirmation — Research Note
Date: 2026-12-31
Scope: research only; offline archive audit; no production changes.

## 1. Question being tested

An Extreme Bearish crowd reading can exist even when CE/PE, OI, futures positioning, or breadth contributes nothing. That must not be presented as a market-data-confirmed bearish signal.

Keep three independent dimensions:

1. **Crowd sentiment** — what retail/search crowd appears to believe (Bullish, Bearish, Extreme Bullish, Extreme Bearish, or Thin/Unknown).
2. **Market-data confirmation** — what independently available options/OI/futures/breadth evidence supports (Bullish, Bearish, Mixed, Neutral, or Insufficient).
3. **Price outcome** — what the index actually does over a separately defined time window.

Never feed price into crowd sentiment. Never convert missing market data into Neutral or a zero-valued directional vote.

## 2. 31-Dec-2026 archive audit

The available main-branch `data.json` snapshot is updated at **2026-12-31 15:40Z (21:10 IST)**, after the market close. It is not a morning snapshot and cannot establish what market-data components contributed to the user-reported morning readings (NIFTY -5.60, SENSEX -5.60, BANKNIFTY -7.88).

The saved `index_score_method` for this snapshot says:
- mode: `news_only_fallback`
- normalized weights: News 100%, Crowd 0%
- CLIENT participant OI excluded from the published index score; diagnostic only.

This confirms that the published index score at that saved snapshot was not market-positioning-confirmed. It does not prove the exact composition of the user's separate morning experimental gauges.

### Market-data diagnostics present in the post-close snapshot

| Evidence | NIFTY | SENSEX | BANKNIFTY | Timing / limitation |
|---|---:|---:|---:|---|
| Nearest-expiry EOD PE/CE OI balance | -1.69 | unavailable | -0.65 | Source date 30-Dec; five sessions; index-specific where present |
| CLIENT CE/PE quantity diagnostic | -2.1621 | -2.1621 | -2.1621 | 31-Dec EOD; one shared market-wide aggregate, not three independent index readings |
| CLIENT index-futures diagnostic | -0.0521 | -0.0521 | -0.0521 | 31-Dec EOD; shared market-wide; diagnostic only |
| ATM CE/PE classified OI | unavailable for 31-Dec | unavailable | unavailable for 31-Dec | New 31-Dec EOD option session not present in this snapshot |
| Index futures IDF | unavailable/current-date mismatch | unavailable | unavailable/current-date mismatch | Latest archive did not meet expected source-date gate |
| Stock-basket breadth diagnostic | -0.80 | -2.00 | +4.29 | Source date 30-Dec; exploratory and not a direct substitute for index options |

All values above are diagnostic/research fields, not validated live intraday signals. The same CLIENT values must not be counted as three separate index confirmations.

## 3. Required detector design

The research detector should output a three-part state, not collapse all inputs into one score:

- `CROWD_STATE`: direction and intensity from the validated crowd source.
- `MARKET_CONFIRMATION`: directional evidence from market data, with each component's timestamp, scope, freshness, and eligibility.
- `PRICE_RELATION`: aligned, divergent, or not evaluable over a stated price window.

Example:
- Crowd: EXTREME BEARISH
- Market confirmation: INSUFFICIENT (no eligible CE/PE or futures evidence)
- Price relation: BULLISH DIVERGENCE (price rising against bearish crowd)

This must not be shortened to “market is extremely bearish.” It means the crowd is extremely bearish; market-data confirmation is insufficient; price is moving the other way.

## 4. Market-data evidence rules

- Index-specific option-chain / OI evidence can confirm only its own index and expiry.
- CLIENT participant CE/PE and CLIENT index futures are market-wide aggregates. Display once as shared evidence; do not copy them as three independent votes.
- Daily EOD data may confirm a daily/next-session hypothesis only. It cannot be used as intraday confirmation for a morning reading.
- Intraday confirmation requires timestamped, contemporaneous intraday market-data snapshots. If none exist in the archive, the detector must say `INSUFFICIENT`; do not fabricate 5-minute values from EOD records.
- Missing, stale, invalid, unclassified, or non-comparable evidence is excluded and explicitly labelled. It is not a neutral vote.
- A numerical confirmation score is withheld until the component definitions, independence/double-counting rules, timestamps, and out-of-sample tests are adequate.

## 5. Offline feasibility and limits

The archive contains daily participant OI and EOD option/futures diagnostics, but these do not establish a timestamp-aligned morning CE/PE confirmation series. Existing 30-minute NIFTY bars have previously shown inconsistent 15/30-minute spacing; they cannot be treated as a clean fixed-interval intraday series without normalization. There is no equivalent complete intraday price archive for all three indices.

Therefore:
- The 31-Dec case supports the conceptual separation of crowd belief, market-data confirmation, and price outcome.
- It does **not** yet support a historical intraday accuracy claim or a calibrated confirmation score.
- Existing data can support an exploratory daily/EOD comparison only, with source-date labels.
- No new collection, extra scans, Google Trends requests, polling, schedule changes, or production dashboard/scoring changes are authorized by this research note.

## 6. Decision

Proceed with an offline-only feasibility audit of timestamped price and market-data archives. Keep this detector research-only and separate from all existing TRINETRA production scores and gauges.