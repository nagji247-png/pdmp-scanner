import tempfile
import unittest
from pathlib import Path

from stock_universe_filter import (
    ACTIVITY_WINDOW_SESSIONS,
    MIN_ACTIVE_SESSIONS,
    build_stock_universe_filter,
    write_eligible_universe,
)


def company(symbol, cap, cap_date="2026-12-11", source="NSE official PR MCAP report"):
    return {
        "symbol": symbol,
        "fundamentals": {
            "market_cap": cap,
            "market_cap_source": source,
            "market_cap_as_of": cap_date,
        },
    }


def archive_with_activity(active_counts, sessions=45):
    records = []
    start = __import__("datetime").date(2026, 10, 1)
    for index in range(sessions):
        day = start + __import__("datetime").timedelta(days=index)
        # Unique ISO dates are enough for this unit fixture; session-calendar
        # validation is performed by the official archive capture workflow.
        rows = []
        for symbol, count in active_counts.items():
            rows.append({"symbol": symbol, "volume": 100 if index < count else 0})
        records.append({"date": day.isoformat(), "equity_rows": rows})
    return {"records": records}


class StockUniverseFilterTests(unittest.TestCase):
    def test_1000_crore_boundary_is_inclusive_and_low_cap_is_excluded(self):
        companies = [
            company("AT_FLOOR", 10_000_000_000),
            company("BELOW", 9_999_999_999),
        ]
        result = build_stock_universe_filter(
            companies, archive_with_activity({"AT_FLOOR": 20, "BELOW": 20}),
            market_cap_as_of="2026-12-11",
        )
        self.assertIn("AT_FLOOR", result["eligible_symbols"])
        self.assertNotIn("BELOW", result["eligible_symbols"])
        self.assertEqual(result["summary"]["excluded_market_cap_below_floor_symbols"], ["BELOW"])

    def test_20_of_45_is_included_and_19_of_45_is_excluded(self):
        companies = [company("PASS", 11_000_000_000), company("FAIL", 11_000_000_000)]
        result = build_stock_universe_filter(
            companies, archive_with_activity({"PASS": 20, "FAIL": 19}),
            market_cap_as_of="2026-12-11",
        )
        self.assertIn("PASS", result["eligible_symbols"])
        self.assertNotIn("FAIL", result["eligible_symbols"])
        self.assertEqual(result["summary"]["excluded_low_activity"][0]["active_days"], 19)

    def test_be_and_bz_positive_volume_count_as_active_sessions_once_per_day(self):
        records = []
        start = __import__("datetime").date(2026, 10, 1)
        for index in range(45):
            day = start + __import__("datetime").timedelta(days=index)
            # Keep all 45 archive dates non-empty so _validated_window
            # treats them as validated sessions, even when no target symbol traded.
            rows = [{"symbol": "SESSION_MARKER", "series": "EQ", "volume": 0}]
            if index < 20:
                rows.extend([
                    {"symbol": "BE_ONLY", "series": "BE", "volume": 100},
                    {"symbol": "BZ_ONLY", "series": "BZ", "volume": 100},
                ])
            # A symbol appearing in two listed series on one date must count
            # as one active session, not two.
            if index < 10:
                rows.extend([
                    {"symbol": "DOUBLE", "series": "BE", "volume": 100},
                    {"symbol": "DOUBLE", "series": "BZ", "volume": 100},
                ])
            records.append({"date": day.isoformat(), "equity_rows": rows})
        result = build_stock_universe_filter(
            [company("BE_ONLY", 11_000_000_000),
             company("BZ_ONLY", 11_000_000_000),
             company("DOUBLE", 11_000_000_000)],
            {"records": records}, market_cap_as_of="2026-12-11",
        )
        self.assertIn("BE_ONLY", result["eligible_symbols"])
        self.assertIn("BZ_ONLY", result["eligible_symbols"])
        self.assertEqual(
            next(row["active_days"] for row in result["summary"]["excluded_low_activity"]
                 if row["symbol"] == "DOUBLE"),
            10,
        )

    def test_zero_activity_is_excluded_when_full_window_exists(self):
        result = build_stock_universe_filter(
            [company("NO_TRADE", 11_000_000_000)],
            archive_with_activity({"NO_TRADE": 0}),
            market_cap_as_of="2026-12-11",
        )
        self.assertEqual(result["eligible_symbols"], [])

    def test_missing_or_stale_official_market_cap_is_not_guessed(self):
        companies = [
            company("YAHOO_ONLY", 9_000_000_000, source="Yahoo Finance (fallback only)"),
            company("STALE_NSE", 9_000_000_000, cap_date="2026-12-10"),
        ]
        result = build_stock_universe_filter(
            companies, archive_with_activity({"YAHOO_ONLY": 45, "STALE_NSE": 45}),
            market_cap_as_of="2026-12-11",
        )
        self.assertEqual(set(result["eligible_symbols"]), {"YAHOO_ONLY", "STALE_NSE"})
        self.assertEqual(result["summary"]["market_cap_unknown_count"], 2)

    def test_permitted_symbols_are_separate_from_truly_unknown_caps(self):
        companies = [
            company("PERMITTED", None, source=""),
            company("TRULY_UNKNOWN", None, source=""),
        ]
        result = build_stock_universe_filter(
            companies,
            archive_with_activity({"PERMITTED": 45, "TRULY_UNKNOWN": 45}),
            market_cap_as_of="2026-12-11",
            market_cap_permitted_symbols=["permitted"],
        )
        self.assertEqual(result["summary"]["market_cap_permitted_count"], 1)
        self.assertEqual(result["summary"]["market_cap_permitted_symbols"], ["PERMITTED"])
        self.assertEqual(result["summary"]["market_cap_unknown_count"], 1)
        self.assertEqual(result["summary"]["market_cap_unknown_symbols"], ["TRULY_UNKNOWN"])
        self.assertEqual(result["eligible_symbols"], ["TRULY_UNKNOWN"])
        self.assertEqual(result["permitted_symbols"], ["PERMITTED"])

    def test_activity_filter_waits_until_45_validated_sessions_exist(self):
        companies = [company("LOW_ACTIVITY", 11_000_000_000)]
        result = build_stock_universe_filter(
            companies, archive_with_activity({"LOW_ACTIVITY": 0}, sessions=44),
            market_cap_as_of="2026-12-11",
        )
        self.assertIn("LOW_ACTIVITY", result["eligible_symbols"])
        self.assertFalse(result["summary"]["activity_filter_applied"])
        self.assertEqual(result["summary"]["activity_pending_sessions"], 1)

    def test_dashboard_payload_separates_permitted_companies(self):
        companies = [
            company("LISTED_KEEP", 11_000_000_000),
            company("PERMITTED", None, source=""),
        ]
        result = build_stock_universe_filter(
            companies, archive_with_activity({"LISTED_KEEP": 45, "PERMITTED": 45}),
            market_cap_as_of="2026-12-11",
            market_cap_permitted_symbols=["PERMITTED"],
        )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "eligible.json"
            payload = write_eligible_universe(
                output, companies, result, "2026-12-13T00:00:00Z"
            )
            self.assertEqual([row["symbol"] for row in payload["companies"]], ["LISTED_KEEP"])
            self.assertEqual([row["symbol"] for row in payload["permitted_companies"]], ["PERMITTED"])
            self.assertEqual(payload["permitted_companies_count"], 1)

    def test_dashboard_payload_contains_only_eligible_symbols(self):
        companies = [company("KEEP", 11_000_000_000), company("DROP", 9_000_000_000)]
        result = build_stock_universe_filter(
            companies, archive_with_activity({"KEEP": 45, "DROP": 45}),
            market_cap_as_of="2026-12-11",
        )
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "eligible.json"
            payload = write_eligible_universe(
                output, companies, result, "2026-12-13T00:00:00Z"
            )
            self.assertEqual([row["symbol"] for row in payload["companies"]], ["KEEP"])
            self.assertEqual(payload["permitted_companies"], [])
            self.assertEqual(payload["permitted_companies_count"], 0)
            self.assertTrue(output.exists())


if __name__ == "__main__":
    unittest.main()
