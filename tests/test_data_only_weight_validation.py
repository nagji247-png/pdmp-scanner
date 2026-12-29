import unittest
from datetime import date, timedelta

from data_only_test_score import DATA_ONLY_COMPONENTS, DATA_ONLY_WEIGHTS
from stock_basket_freshness import load_exchange_calendar, is_exchange_session
from data_only_weight_validation import (
    apply_backtest_validation,
    build_data_only_weight_validation,
)


def make_archive(days=66, component_names=None, bull_first=True):
    names = component_names or DATA_ONLY_COMPONENTS
    start = date(2026, 1, 5)
    calendar = load_exchange_calendar()
    session_days = []
    candidate = start
    while len(session_days) < days:
        if calendar.get("calendar_year") == candidate.year and is_exchange_session(candidate, calendar):
            session_days.append(candidate)
        candidate += timedelta(days=1)
    records = []
    prices = {asset: 1000.0 for asset in ("NIFTY", "SENSEX", "BANKNIFTY")}
    directions = []
    for index in range(days):
        direction = 1 if index < days // 2 else -1
        directions.append(direction)
        market_day = session_days[index]
        indices = {}
        for asset in ("NIFTY", "SENSEX", "BANKNIFTY"):
            breakdown_components = {}
            for name in names:
                score = 5.0 * direction
                breakdown_components[name] = {
                    "score": score,
                    "source": "NSE official EOD archive",
                    "source_date": market_day.isoformat(),
                    "observations": 80,
                    "eligible": False,
                    "validation_status": "DIAGNOSTIC_ONLY",
                }
            indices[asset] = {
                "close": prices[asset],
                "close_as_of": market_day.isoformat(),
                "close_valid": True,
                "component_breakdown": {
                    "experimental_combined_components": breakdown_components,
                    "stock_basket_diagnostic": {
                        "status": "complete_diagnostic",
                        "source_date": market_day.isoformat(),
                        "expected": 3,
                        "matched": 3,
                        "coverage_pct": 100.0,
                        "constituents": [
                            {"symbol": f"{asset}-A", "change_pct": 1.0 * direction},
                            {"symbol": f"{asset}-B", "change_pct": 1.2 * direction},
                            {"symbol": f"{asset}-C", "change_pct": 0.8 * direction},
                        ],
                    },
                },
            }
        records.append({
            "date": market_day.isoformat(),
            "captured_at_ist": market_day.isoformat() + "T20:05:00+05:30",
            "indices": indices,
        })
        # Today's signal is evaluated against the next session's close.
        for asset in prices:
            prices[asset] *= 1.01 if direction > 0 else 0.99
    return {"schema_version": 1, "records": records}


class DataOnlyWeightValidationTests(unittest.TestCase):
    def test_nse_slash_form_index_close_dates_count_as_next_session_outcomes(self):
        archive = make_archive(days=16)
        for record in archive["records"]:
            for asset in ("NIFTY", "BANKNIFTY"):
                close_as_of = record["indices"][asset]["close_as_of"]
                record["indices"][asset]["close_as_of"] = date.fromisoformat(
                    close_as_of
                ).strftime("%d/%m/%Y")

        report = build_data_only_weight_validation(
            archive, archive["records"][-1]["date"]
        )
        self.assertEqual(report["status"], "progressive_research_weights")
        self.assertNotEqual(report["research_weights"], DATA_ONLY_WEIGHTS)
        for name in DATA_ONLY_COMPONENTS:
            item = report["components"][name]
            self.assertGreaterEqual(item["sample_sessions"], 10)
            self.assertGreaterEqual(item["bullish_sessions"], 3)
            self.assertGreaterEqual(item["bearish_sessions"], 3)
            self.assertEqual(item["status"], "VALIDATION_PENDING")

    def test_equal_weights_are_retained_until_component_passes_holdout(self):
        archive = make_archive(days=25)
        report = build_data_only_weight_validation(
            archive, archive["records"][-1]["date"]
        )
        self.assertEqual(report["status"], "progressive_research_weights")
        self.assertEqual(report["weights"], DATA_ONLY_WEIGHTS)
        self.assertNotEqual(report["research_weights"], DATA_ONLY_WEIGHTS)
        self.assertTrue(all(
            row["status"] == "VALIDATION_PENDING"
            for row in report["components"].values()
        ))

    def test_60_plus_two_direction_sessions_enable_adaptive_weights(self):
        archive = make_archive(days=66)
        report = build_data_only_weight_validation(
            archive, archive["records"][-1]["date"]
        )
        self.assertEqual(report["status"], "adaptive_weights_ready")
        self.assertEqual(set(report["weights"]), set(DATA_ONLY_COMPONENTS))
        for name in DATA_ONLY_COMPONENTS:
            item = report["components"][name]
            self.assertEqual(item["status"], "VALIDATED")
            self.assertGreaterEqual(item["sample_sessions"], 60)
            self.assertGreaterEqual(item["bullish_sessions"], 15)
            self.assertGreaterEqual(item["bearish_sessions"], 15)
            self.assertGreater(item["wilson_95_lower_pct"], 50)
            self.assertGreaterEqual(report["weights"][name], 1.0)
            self.assertLessEqual(report["weights"][name], 1.5)

    def test_stock_basket_uses_next_session_constituent_returns_not_index_closes(self):
        archive = make_archive(days=66)
        for index in range(1, len(archive["records"])):
            previous = archive["records"][index - 1]
            target = archive["records"][index]
            for asset in ("NIFTY", "SENSEX", "BANKNIFTY"):
                previous_score = previous["indices"][asset]["component_breakdown"]["experimental_combined_components"]["stock_basket"]["score"]
                actual_direction = -1 if previous_score > 0 else 1
                diagnostic = target["indices"][asset]["component_breakdown"]["stock_basket_diagnostic"]
                diagnostic["constituents"][0]["change_pct"] = 1.0 * actual_direction
                diagnostic["constituents"][1]["change_pct"] = 1.0 * actual_direction
                diagnostic["constituents"][2]["change_pct"] = -1.0 * actual_direction

        report = build_data_only_weight_validation(
            archive, archive["records"][-1]["date"]
        )
        basket = report["components"]["stock_basket"]
        index_component = report["components"]["eod_option_oi"]
        self.assertEqual(basket["sample_sessions"], 65)
        self.assertEqual(basket["hits"], 0)
        self.assertEqual(basket["status"], "VALIDATION_PENDING")
        self.assertEqual(index_component["hits"], 65)
        self.assertEqual(index_component["status"], "VALIDATED")

    def test_stock_basket_missing_next_session_constituent_data_is_not_counted(self):
        archive = make_archive(days=66)
        for asset in ("NIFTY", "SENSEX", "BANKNIFTY"):
            for record in archive["records"][1:]:
                record["indices"][asset]["component_breakdown"]["stock_basket_diagnostic"] = None
        report = build_data_only_weight_validation(
            archive, archive["records"][-1]["date"]
        )
        self.assertEqual(report["components"]["stock_basket"]["sample_sessions"], 0)
        self.assertEqual(report["components"]["stock_basket"]["status"], "VALIDATION_PENDING")

    def test_research_weights_change_progressively_before_60_session_validation(self):
        archive = make_archive(days=16)
        report = build_data_only_weight_validation(
            archive, archive["records"][-1]["date"]
        )
        self.assertEqual(report["status"], "progressive_research_weights")
        self.assertEqual(report["weights"], DATA_ONLY_WEIGHTS)
        self.assertNotEqual(report["research_weights"], DATA_ONLY_WEIGHTS)
        for name in DATA_ONLY_COMPONENTS:
            item = report["components"][name]
            self.assertGreaterEqual(item["sample_sessions"], 10)
            self.assertGreaterEqual(item["bullish_sessions"], 3)
            self.assertGreaterEqual(item["bearish_sessions"], 3)
            self.assertGreater(item["research_weight_multiplier"], 1.0)
            self.assertLessEqual(item["research_weight_multiplier"], 1.20)
            self.assertEqual(item["status"], "VALIDATION_PENDING")

    def test_no_forward_close_means_no_lookahead_or_false_sample(self):
        archive = make_archive(days=60)
        # Remove all closes after the first snapshot; no forward outcome exists.
        for record in archive["records"][1:]:
            for row in record["indices"].values():
                row["close_valid"] = False
                row["close"] = None
                row["component_breakdown"]["stock_basket_diagnostic"] = None
        report = build_data_only_weight_validation(
            archive, archive["records"][-1]["date"]
        )
        self.assertEqual(report["status"], "equal_weight_fallback")
        self.assertEqual(report["components"]["stock_basket"]["sample_sessions"], 0)

    def test_future_dated_component_evidence_is_not_counted(self):
        archive = make_archive(days=66)
        for record in archive["records"]:
            for row in record["indices"].values():
                for component in row["component_breakdown"]["experimental_combined_components"].values():
                    component["source_date"] = "2027-01-01"
        report = build_data_only_weight_validation(
            archive, archive["records"][-1]["date"]
        )
        self.assertEqual(report["status"], "equal_weight_fallback")

    def test_promotion_requires_backtest_and_current_source_evidence(self):
        report = {
            "components": {
                "client_ce_pe": {"status": "VALIDATED"},
                "client_futures": {"status": "VALIDATION_PENDING"},
            }
        }
        rows = {
            "client_ce_pe": {
                "score": 4, "source": "NSE", "source_date": "2026-11-27",
                "observations": 80, "upstream_validation_status": "DIAGNOSTIC_ONLY",
            },
            "client_futures": {
                "score": 5, "source": "NSE", "source_date": "2026-11-27",
                "observations": 80, "upstream_validation_status": "VALIDATED",
            },
        }
        apply_backtest_validation(rows, report)
        self.assertTrue(rows["client_ce_pe"]["eligible"])
        self.assertEqual(rows["client_ce_pe"]["validation_status"], "VALIDATED")
        self.assertFalse(rows["client_futures"]["eligible"])

    def test_invalid_current_evidence_stays_withheld_even_after_backtest(self):
        report = {"components": {"client_ce_pe": {"status": "VALIDATED"}}}
        rows = {
            "client_ce_pe": {
                "score": 4, "source": "", "source_date": "2026-11-27",
                "observations": 80, "upstream_validation_status": "DIAGNOSTIC_ONLY",
            }
        }
        apply_backtest_validation(rows, report)
        self.assertFalse(rows["client_ce_pe"]["eligible"])
        self.assertEqual(rows["client_ce_pe"]["validation_status"], "VALIDATION_PENDING")


if __name__ == "__main__":
    unittest.main()
