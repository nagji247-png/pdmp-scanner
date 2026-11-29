import unittest

from data_only_test_score import (DATA_ONLY_COMPONENTS, build_data_only_test_score, build_source_validated_progress_score)


def valid_component(score, source_date="2026-11-27", observations=81):
    return {
        "score": score,
        "source": "NSE official market data",
        "source_date": source_date,
        "observations": observations,
        "eligible": True,
        "validation_status": "VALIDATED",
    }


class DataOnlyTestScoreTests(unittest.TestCase):
    def test_only_the_six_market_data_categories_are_allowed(self):
        self.assertEqual(DATA_ONLY_COMPONENTS, (
            "eod_option_oi", "atm_ce_pe", "client_ce_pe",
            "client_futures", "index_futures", "stock_basket",
        ))

    def test_news_and_google_trends_cannot_change_the_score(self):
        components = {
            "eod_option_oi": valid_component(4),
            "client_ce_pe": valid_component(2),
        }
        weights = {"eod_option_oi": 1, "client_ce_pe": 1}
        baseline = build_data_only_test_score(components, weights, "2026-11-29")
        contaminated = dict(components)
        contaminated.update({
            "news": valid_component(-10),
            "search": valid_component(10),
            "google_trends": valid_component(-10),
            "sentiment": valid_component(10),
        })
        changed = build_data_only_test_score(contaminated, weights, "2026-11-29")
        self.assertEqual(baseline, changed)
        self.assertEqual(baseline["score"], 3.0)
        self.assertEqual(baseline["included_components"], ["eod_option_oi", "client_ce_pe"])

    def test_overlapping_eod_oi_and_atm_components_are_not_double_counted(self):
        result = build_data_only_test_score(
            {
                "eod_option_oi": valid_component(4),
                "atm_ce_pe": valid_component(-8),
                "client_ce_pe": valid_component(6),
            },
            {
                "eod_option_oi": 15,
                "atm_ce_pe": 15,
                "client_ce_pe": 15,
            },
            "2026-11-29",
        )
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["score"], 6.0)
        self.assertEqual(result["included_components"], ["client_ce_pe"])
        self.assertIn("eod_option_oi", result["withheld_components"])
        self.assertIn("atm_ce_pe", result["withheld_components"])
        self.assertIn("same archive", result["withheld_components"]["eod_option_oi"])

    def test_unvalidated_or_insufficient_components_are_withheld(self):
        components = {
            "eod_option_oi": valid_component(5),
            "atm_ce_pe": {**valid_component(8), "validation_status": "DIAGNOSTIC_ONLY"},
            "client_ce_pe": valid_component(7, observations=14),
        }
        result = build_data_only_test_score(
            components,
            {"eod_option_oi": 15, "atm_ce_pe": 10, "client_ce_pe": 15},
            "2026-11-29",
        )
        self.assertEqual(result["score"], 5.0)
        self.assertEqual(result["included_components"], ["eod_option_oi"])
        self.assertIn("atm_ce_pe", result["withheld_components"])
        self.assertIn("client_ce_pe", result["withheld_components"])

    def test_equal_base_weights_produce_equal_contribution(self):
        from data_only_test_score import DATA_ONLY_WEIGHTS
        self.assertEqual(set(DATA_ONLY_WEIGHTS), set(DATA_ONLY_COMPONENTS))
        self.assertEqual(set(DATA_ONLY_WEIGHTS.values()), {1.0})
        result = build_data_only_test_score(
            {
                "client_ce_pe": valid_component(6),
                "client_futures": valid_component(-2),
                "index_futures": valid_component(2),
            },
            DATA_ONLY_WEIGHTS,
            "2026-11-29",
        )
        self.assertEqual(result["score"], 2.0)
        self.assertEqual(result["normalized_weights_pct"], {
            "client_ce_pe": 33.33,
            "client_futures": 33.33,
            "index_futures": 33.33,
        })

    def test_eligibility_requires_explicit_upstream_validation_flag(self):
        item = {**valid_component(5), "eligible": False}
        result = build_data_only_test_score(
            {"client_ce_pe": item},
            {"client_ce_pe": 1},
            "2026-11-29",
        )
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "not_yet_eligible")

    def test_missing_components_renormalize_only_eligible_weights(self):
        result = build_data_only_test_score(
            {"eod_option_oi": valid_component(4), "index_futures": valid_component(-2)},
            {"eod_option_oi": 15, "index_futures": 15},
            "2026-11-29",
        )
        self.assertEqual(result["score"], 1.0)
        self.assertEqual(result["normalized_weights_pct"], {
            "eod_option_oi": 50.0, "index_futures": 50.0
        })

    def test_extremely_large_finite_weights_normalize_without_overflow(self):
        result = build_data_only_test_score(
            {
                "eod_option_oi": valid_component(4),
                "index_futures": valid_component(-2),
            },
            {"eod_option_oi": 1e308, "index_futures": 1e308},
            "2026-11-29",
        )
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["score"], 1.0)
        self.assertEqual(result["normalized_weights_pct"], {
            "eod_option_oi": 50.0, "index_futures": 50.0
        })
        self.assertIsNone(result["weight_total"])

    def test_stale_future_and_missing_dates_are_rejected(self):
        for source_date in ("2026-11-20", "2026-11-30", None):
            result = build_data_only_test_score(
                {"eod_option_oi": valid_component(3, source_date=source_date)},
                {"eod_option_oi": 15},
                "2026-11-29",
            )
            self.assertIsNone(result["score"])
            self.assertEqual(result["status"], "not_yet_eligible")

    def test_date_with_trailing_garbage_is_rejected(self):
        for source_date in ("2026-11-27garbage", "2026-11-27T00:00:00", "2026-2-7"):
            result = build_data_only_test_score(
                {"eod_option_oi": valid_component(3, source_date=source_date)},
                {"eod_option_oi": 15},
                "2026-11-29",
            )
            self.assertIsNone(result["score"])
            self.assertIn("eod_option_oi", result["withheld_components"])

    def test_fractional_observation_counts_are_rejected(self):
        for observations in (60.5, 59, True, 0):
            result = build_data_only_test_score(
                {"eod_option_oi": valid_component(3, observations=observations)},
                {"eod_option_oi": 15},
                "2026-11-29",
            )
            self.assertIsNone(result["score"])
            self.assertIn("eod_option_oi", result["withheld_components"])

    def test_invalid_global_thresholds_fail_closed(self):
        for minimum, max_age in ((0, 3), (60.5, 3), (60, -1), (60, 3.5), (True, 3)):
            result = build_data_only_test_score(
                {"eod_option_oi": valid_component(3)},
                {"eod_option_oi": 15},
                "2026-11-29",
                minimum_observations=minimum,
                max_age_days=max_age,
            )
            self.assertIsNone(result["score"])
            self.assertEqual(result["status"], "unavailable")

    def test_no_default_weights_or_fake_score(self):
        result = build_data_only_test_score(
            {"eod_option_oi": valid_component(3)},
            {},
            "2026-11-29",
        )
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "not_yet_eligible")


    def test_score_boundaries_are_inclusive_and_out_of_range_is_rejected(self):
        for score in (-10, 10):
            result = build_data_only_test_score(
                {"client_ce_pe": valid_component(score)},
                {"client_ce_pe": 1},
                "2026-11-29",
            )
            self.assertEqual(result["score"], float(score))
        for score in (-10.01, 10.01, True, float("inf"), float("nan")):
            result = build_data_only_test_score(
                {"client_ce_pe": valid_component(score)},
                {"client_ce_pe": 1},
                "2026-11-29",
            )
            self.assertIsNone(result["score"])
            self.assertIn("client_ce_pe", result["withheld_components"])

    def test_boolean_and_non_positive_weights_are_rejected(self):
        for weight in (True, False, 0, -1, float("inf"), float("nan")):
            result = build_data_only_test_score(
                {"client_ce_pe": valid_component(5)},
                {"client_ce_pe": weight},
                "2026-11-29",
            )
            self.assertIsNone(result["score"])
            self.assertEqual(result["status"], "not_yet_eligible")
            self.assertIn("client_ce_pe", result["withheld_components"])

    def test_unknown_weight_keys_cannot_create_score_components(self):
        result = build_data_only_test_score(
            {"news": valid_component(10), "google_trends": valid_component(-10)},
            {"news": 100, "google_trends": 100},
            "2026-11-29",
        )
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "not_yet_eligible")
        self.assertEqual(result["included_components"], [])


    def test_source_validated_progress_score_uses_only_explicitly_validated_components(self):
        components = {
            "eod_option_oi": {
                **valid_component(4, observations=8),
                "upstream_eligible": True,
                "upstream_validation_status": "VALIDATED",
            },
            "client_ce_pe": {
                **valid_component(-2, observations=25),
                "upstream_eligible": False,
                "upstream_validation_status": "VALIDATION_PENDING",
            },
            "index_futures": {
                **valid_component(9, observations=100),
                "upstream_eligible": True,
                "upstream_validation_status": "DIAGNOSTIC_ONLY",
            },
        }
        progress_rows = {
            key: {
                **row,
                "eligible": row["upstream_eligible"],
                "validation_status": row["upstream_validation_status"],
            }
            for key, row in components.items()
        }
        result = build_source_validated_progress_score(
            progress_rows, {"eod_option_oi": 1, "client_ce_pe": 1, "index_futures": 1},
            "2026-11-29",
        )
        self.assertEqual(result["status"], "available")
        self.assertEqual(result["score"], 4.0)
        self.assertEqual(result["included_components"], ["eod_option_oi"])
        self.assertEqual(result["score_type"], "SOURCE_VALIDATED_PROGRESS_ONLY")
        self.assertTrue(result["predictive_backtest_required"])

    def test_source_progress_score_does_not_promote_unvalidated_or_stale_data(self):
        rows = {
            "eod_option_oi": {
                **valid_component(4, source_date="2026-11-20", observations=10),
                "eligible": True, "validation_status": "VALIDATED",
            },
            "client_ce_pe": {
                **valid_component(-3, observations=10),
                "eligible": False, "validation_status": "VALIDATION_PENDING",
            },
        }
        result = build_source_validated_progress_score(
            rows, {"eod_option_oi": 1, "client_ce_pe": 1}, "2026-11-29",
        )
        self.assertIsNone(result["score"])
        self.assertEqual(result["status"], "not_yet_eligible")
        self.assertEqual(result["included_components"], [])


if __name__ == "__main__":
    unittest.main()
