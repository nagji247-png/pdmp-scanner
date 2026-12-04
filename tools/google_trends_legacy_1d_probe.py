"""Opt-in probe for the historical Google Trends now-1-d phrase route.

This is intentionally isolated from the production scan and dashboard. It makes
no network requests unless --live is supplied. A live run makes exactly one
_fetch_trends-style batch, performs no retry/fallback, and prints only a compact
summary plus the number of pytrends payload builds.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Running a script from tools/ puts that folder, not the repository root,
# at sys.path[0]. Add the repository root so fetch_and_score.py is importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--live",
        action="store_true",
        help="Explicitly allow one live Google Trends batch (may be rejected by Google)",
    )
    args = parser.parse_args()
    if not args.live:
        print("SAFE MODE: no Google request sent. Re-run with --live to opt in.")
        return 2

    try:
        import pytrends.request as pytrends_request

        original_trend_req = pytrends_request.TrendReq
        stats = {"payload_builds": 0}

        class CountedTrendReq:
            def __init__(self, *a, **kw):
                self._client = original_trend_req(*a, **kw)

            def build_payload(self, *a, **kw):
                stats["payload_builds"] += 1
                return self._client.build_payload(*a, **kw)

            def __getattr__(self, name):
                return getattr(self._client, name)

        pytrends_request.TrendReq = CountedTrendReq

        # Import only after the wrapper is installed: _trends_once imports
        # TrendReq inside the function, so all payload builds are counted.
        import fetch_and_score as scanner

        result = scanner._trends_once(timeframe="now 1-d", recent_points=24)
        print("RESULT: fresh route returned valid data")
        print(f"PAYLOAD_BUILDS: {stats['payload_builds']}")
        print(f"BULLISH: {result.get('bull_score_pct')}")
        print(f"BEARISH: {result.get('bear_score_pct')}")
        print(f"NEUTRAL: {result.get('neutral_score_pct')}")
        print(f"OBSERVATION_UTC: {result.get('source_data_time')}")
        return 0
    except Exception as exc:
        print(f"RESULT: route failed ({type(exc).__name__})")
        print(f"ERROR: {exc}")
        print(f"PAYLOAD_BUILDS: {stats.get('payload_builds', 0) if 'stats' in locals() else 0}")
        print("NO_RETRY: no fallback or second attempt was made")
        return 1


if __name__ == "__main__":
    sys.exit(main())
