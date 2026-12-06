import unittest

from component_scoring import build_component, combine_components
from provisional_component_scoring import (
    PROVISIONAL_WEIGHTS,
    client_marketwide_components,
    index_oi_balance_component,
    source_date_is_fresh,
    validated_components_only,
)


class ProvisionalComponentScoringTests(unittest.TestCase):
    def test_validated_components_only_excludes_unvalidated_and_incomplete_rows(self):
        rows = {
            "news": {"score": 2, "source": "RSS", "source_date": "2026-11-27", "validation_status": "VALIDATED"},
            "stock_basket": {"score": 4, "source": "NSE", "source_date": "2026-11-27", "validation_status": "PENDING"},
            "eod_oi": {"score": 1, "source": "NSE", "source_date": "2026-11-27"},
            "client_ce_pe": {"score": -2, "source": "NSE", "source_date": "2026-11-27", "validation_status": "VALIDATED"},
            "client_futures": {"score": 3, "source": "", "source_date": "2026-11-27", "validation_status": "VALIDATED"},
            "search": {"score": 5, "source": "Google Trends", "source_date": "2026-11-27", "validation_status": "validated"},
        }
        result = validated_components_only(rows)
        self.assertEqual(list(result), ["client_ce_pe"])

    def test_validated_only_score_renormalizes_weights_as_validation_arrives(self):
        rows = {
            "stock_basket": build_component(2, "NSE basket", "2026-11-27", PROVISIONAL_WEIGHTS["stock_basket"],
                                            validation_status="VALIDATED"),
            "eod_oi": build_component(6, "NSE OI", "2026-11-27", PROVISIONAL_WEIGHTS["eod_oi"],
                                      validation_status="PENDING"),
            "client_ce_pe": build_component(-4, "NSE CLIENT CE/PE", "2026-11-27", PROVISIONAL_WEIGHTS["client_ce_pe"],
                                            validation_status="VALIDATED"),
        }
        validated = validated_components_only(rows)
        result = combine_components(validated, PROVISIONAL_WEIGHTS)
        self.assertEqual(result["included_components"], ["stock_basket", "client_ce_pe"])
        self.assertEqual(result["normalized_weights_pct"], {"stock_basket": 57.14, "client_ce_pe": 42.86})
        self.assertEqual(result["score"], -0.57)

    def test_source_date_freshness_rejects_stale_future_and_missing_dates(self):
        self.assertTrue(source_date_is_fresh("2026-11-08", "2026-11-11"))
        self.assertTrue(source_date_is_fresh("2026-11-11", "2026-11-11"))
        self.assertFalse(source_date_is_fresh("2026-11-06", "2026-11-11"))
        self.assertFalse(source_date_is_fresh("2026-11-12", "2026-11-11"))
        self.assertFalse(source_date_is_fresh(None, "2026-11-11"))

    def test_user_approved_weights_are_configured(self):
        self.assertEqual(PROVISIONAL_WEIGHTS, {
            "stock_basket": 30.76923076923077,
            "eod_oi": 23.076923076923077,
            "client_ce_pe": 23.076923076923077,
            "client_futures": 23.076923076923077,
        })
        self.assertAlmostEqual(sum(PROVISIONAL_WEIGHTS.values()), 100.0)

    def test_only_four_research_components_use_weighted_average(self):
        scores = {
            "stock_basket": 6,
            "eod_oi": 4,
            "client_ce_pe": -2,
            "client_futures": 5,
        }
        components = {
            name: build_component(score, name, "2026-11-06", PROVISIONAL_WEIGHTS[name])
            for name, score in scores.items()
        }
        result = combine_components(components, PROVISIONAL_WEIGHTS)
        self.assertEqual(result["score"], 3.46)
        self.assertEqual(result["included_components"], list(scores))
        self.assertEqual(result["weight_total"], 100.0)

    def test_missing_components_renormalize_available_weights(self):
        components = {
            "eod_oi": build_component(2, "NSE OI", "2026-11-06", PROVISIONAL_WEIGHTS["eod_oi"]),
            "stock_basket": build_component(8, "Official basket", "2026-11-06", PROVISIONAL_WEIGHTS["stock_basket"]),
        }
        result = combine_components(components, PROVISIONAL_WEIGHTS)
        self.assertEqual(result["score"], 5.43)
        self.assertEqual(result["included_components"], ["eod_oi", "stock_basket"])
        self.assertEqual(result["normalized_weights_pct"], {
            "eod_oi": 42.86, "stock_basket": 57.14
        })

    def test_nearest_expiry_oi_balance_averages_available_sessions(self):
        archive = {
            "records": [
                {
                    "date": "2026-11-04",
                    "symbols": {"NIFTY": {"by_expiry": {
                        "2026-11-05": {
                            "CE": {"open_interest": 100, "contracts": 10},
                            "PE": {"open_interest": 300, "contracts": 10},
                        },
                        "2026-11-26": {
                            "CE": {"open_interest": 900, "contracts": 10},
                            "PE": {"open_interest": 100, "contracts": 10},
                        },
                    }}},
                },
                {
                    "date": "2026-11-05",
                    "symbols": {"NIFTY": {"by_expiry": {
                        "2026-11-06": {
                            "CE": {"open_interest": 200, "contracts": 10},
                            "PE": {"open_interest": 200, "contracts": 10},
                        },
                    }}},
                },
                {
                    "date": "2026-11-06",
                    "symbols": {"NIFTY": {"by_expiry": {
                        "2026-11-23": {
                            "CE": {"open_interest": 100, "contracts": 10},
                            "PE": {"open_interest": 300, "contracts": 10},
                        },
                    }}},
                },
            ]
        }
        component = index_oi_balance_component(
            archive, "NIFTY", "2026-11-06", weight=PROVISIONAL_WEIGHTS["eod_oi"]
        )
        self.assertIsNotNone(component)
        self.assertEqual(component["score"], 3.33)
        self.assertEqual(component["source_date"], "2026-11-06")
        self.assertEqual(component["observations"], 3)
        self.assertEqual(component["session_dates"], [
            "2026-11-04", "2026-11-05", "2026-11-06"
        ])

    def test_oi_balance_rejects_missing_or_incomplete_contract_sides(self):
        archive = {"records": [{
            "date": "2026-11-06",
            "symbols": {"BANKNIFTY": {"by_expiry": {
                "2026-11-23": {
                    "CE": {"open_interest": 100, "contracts": 10},
                    "PE": {"open_interest": 100, "contracts": 0},
                },
            }}},
        }]}
        self.assertIsNone(index_oi_balance_component(
            archive, "BANKNIFTY", "2026-11-06"
        ))

    def test_oi_balance_rejects_stale_archive_even_when_old_rows_are_valid(self):
        archive = {"records": [{
            "date": "2026-11-06",
            "symbols": {"NIFTY": {"by_expiry": {
                "2026-11-26": {
                    "CE": {"open_interest": 100, "contracts": 10},
                    "PE": {"open_interest": 300, "contracts": 10},
                },
            }}},
        }]}
        self.assertIsNone(index_oi_balance_component(
            archive, "NIFTY", "2026-11-11",
            weight=PROVISIONAL_WEIGHTS["eod_oi"],
        ))

    def test_marketwide_client_ce_pe_quantity_score_is_separate_from_futures(self):
        evidence = {
            "ce_long": {"change": 10, "change_pct_prior_gross": 5.0, "contrarian_bias": "bearish"},
            "ce_short": {"change": 5, "change_pct_prior_gross": 5.0, "contrarian_bias": "bullish"},
            "pe_long": {"change": 4, "change_pct_prior_gross": 5.0, "contrarian_bias": "bullish"},
            "pe_short": {"change": 2, "change_pct_prior_gross": 5.0, "contrarian_bias": "bearish"},
            "futures_long": {"change": 4, "change_pct_prior_gross": 4.0, "contrarian_bias": "bearish"},
            "futures_short": {"change": 2, "change_pct_prior_gross": 2.0, "contrarian_bias": "bullish"},
        }
        result = client_marketwide_components({
            "available": True,
            "source": "NSE participant-wise OI",
            "source_date": "2026-11-06",
            "previous_date": "2026-11-05",
            "evidence_components": evidence,
        })
        self.assertEqual(set(result), {"client_ce_pe"})
        self.assertAlmostEqual(result["client_ce_pe"]["score"], 10.0 * 3 / 21, places=4)
        self.assertEqual(result["client_ce_pe"]["call_net_change"], 5)
        self.assertEqual(result["client_ce_pe"]["put_net_change"], -2)
        self.assertEqual(result["client_ce_pe"]["combined_net_change"], 3)
        self.assertEqual(result["client_ce_pe"]["directional_reading"], "bullish_client_positioning")
        self.assertIn("market-wide", result["client_ce_pe"]["scope"])
        self.assertTrue(result["client_ce_pe"]["not_validated_predictor"])

    def test_client_components_reject_stale_participant_report(self):
        evidence = {
            "ce_long": {"change_pct_prior_gross": 5.0, "contrarian_bias": "bearish"},
            "ce_short": {"change_pct_prior_gross": 5.0, "contrarian_bias": "bullish"},
            "pe_long": {"change_pct_prior_gross": 5.0, "contrarian_bias": "bullish"},
            "pe_short": {"change_pct_prior_gross": 5.0, "contrarian_bias": "bearish"},
            "futures_long": {"change_pct_prior_gross": 4.0, "contrarian_bias": "bearish"},
            "futures_short": {"change_pct_prior_gross": 2.0, "contrarian_bias": "bullish"},
        }
        self.assertEqual(client_marketwide_components({
            "available": True,
            "source": "NSE participant-wise OI",
            "source_date": "2026-11-06",
            "evidence_components": evidence,
        }, scan_date="2026-11-11"), {})

    def test_client_scores_require_all_fields_and_dated_marketwide_context(self):
        result = client_marketwide_components({
            "available": True,
            "source_date": "2026-11-06",
            "evidence_components": {
                "ce_long": {"change_pct_prior_gross": 2, "contrarian_bias": "bearish"},
            },
        })
        self.assertEqual(result, {})


if __name__ == "__main__":
    unittest.main()
