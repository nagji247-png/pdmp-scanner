import unittest

from nse_option_buildup import (
    build_option_buildup_diagnostic, validate_option_buildup_diagnostic,
)


class NSEOptionBuildupTests(unittest.TestCase):
    def _contract(self, expiry, side, strike, close, oi):
        return {
            "expiry": expiry, "side": side, "strike": strike,
            "close": close, "open_interest": oi,
        }

    def test_all_four_patterns_use_same_contract_and_oi_quantity(self):
        old = [
            self._contract("2026-11-17", "CE", 25000, 100, 1000),
            self._contract("2026-11-17", "PE", 25000, 100, 1000),
            self._contract("2026-11-17", "CE", 25100, 100, 1000),
            self._contract("2026-11-17", "PE", 25100, 100, 1000),
        ]
        new = [
            self._contract("2026-11-17", "CE", 25000, 110, 1200),  # long build-up
            self._contract("2026-11-17", "PE", 25000, 90, 1300),   # short build-up
            self._contract("2026-11-17", "CE", 25100, 110, 800),  # short covering
            self._contract("2026-11-17", "PE", 25100, 90, 700),   # long unwinding
        ]
        archive = {"records": [
            {"date": "2026-11-12", "fetched_at": "2026-11-12T14:45:00Z", "option_contracts": {"NIFTY": {"contracts": old}}},
            {"date": "2026-11-13", "fetched_at": "2026-11-13T15:02:00Z", "option_contracts": {"NIFTY": {"contracts": new}}},
        ]}
        result = build_option_buildup_diagnostic(
            archive, "NIFTY", as_of_date="2026-11-13", min_matched_contracts=4
        )
        self.assertTrue(result["available"])
        self.assertEqual(result["source_date"], "2026-11-13")
        self.assertEqual(result["fetched_at"], "2026-11-13T15:02:00Z")
        self.assertEqual(result["categories"]["long_build_up"]["oi_quantity"], 200)
        self.assertEqual(result["categories"]["short_build_up"]["oi_quantity"], 300)
        self.assertEqual(result["categories"]["short_covering"]["oi_quantity"], 200)
        self.assertEqual(result["categories"]["long_unwinding"]["oi_quantity"], 300)
        self.assertEqual(result["classified_contracts"], 4)
        self.assertFalse(result["included_in_asset_final"])
        detail = result["categories"]["long_build_up"]["contract_details"][0]
        self.assertEqual(detail["expiry"], "2026-11-17")
        self.assertEqual(detail["side"], "CE")
        self.assertEqual(detail["strike"], 25000)
        self.assertEqual(detail["previous_close"], 100)
        self.assertEqual(detail["current_close"], 110)
        self.assertEqual(detail["oi_change"], 200)
        self.assertEqual(detail["previous_oi"], 1000)
        self.assertEqual(detail["current_oi"], 1200)
        self.assertEqual(len(result["categories"]["short_build_up"]["contract_details"]), 1)

    def test_does_not_match_different_expiry_or_strike(self):
        archive = {"records": [
            {"date": "2026-11-12", "option_contracts": {"NIFTY": {"contracts": [
                self._contract("2026-11-17", "CE", 25000, 100, 1000)
            ]}}},
            {"date": "2026-11-13", "option_contracts": {"NIFTY": {"contracts": [
                self._contract("2026-11-24", "CE", 25000, 110, 1200)
            ]}}},
        ]}
        result = build_option_buildup_diagnostic(
            archive, "NIFTY", as_of_date="2026-11-13", min_matched_contracts=1
        )
        self.assertFalse(result["available"])
        self.assertEqual(result["matched_contracts"], 0)

    def test_old_archive_is_unavailable_when_new_eod_session_is_expected(self):
        old = [
            self._contract("2026-11-17", "CE", 25000, 100, 1000),
            self._contract("2026-11-17", "PE", 25000, 100, 1000),
        ]
        new = [
            self._contract("2026-11-17", "CE", 25000, 110, 1200),
            self._contract("2026-11-17", "PE", 25000, 90, 1300),
        ]
        archive = {"records": [
            {"date": "2026-11-12", "option_contracts": {"NIFTY": {"contracts": old}}},
            {"date": "2026-11-13", "option_contracts": {"NIFTY": {"contracts": new}}},
        ]}
        result = build_option_buildup_diagnostic(
            archive, "NIFTY", as_of_date="2026-11-16",
            expected_source_date="2026-11-16", min_matched_contracts=1
        )
        self.assertFalse(result["available"])
        self.assertEqual(result["source_date"], "2026-11-13")
        self.assertEqual(result["expected_source_date"], "2026-11-16")
        self.assertIn("नया NSE EOD सत्र", result["reason"])
        self.assertEqual(result["display_status"], "STALE")
        self.assertTrue(result["display_snapshot"]["available"])
        self.assertEqual(result["display_snapshot"]["source_date"], "2026-11-13")
        self.assertFalse(result["available"])
        self.assertFalse(result["display_snapshot"]["included_in_asset_final"])

    def test_missing_calendar_guard_never_treats_old_archive_as_current(self):
        old = [
            self._contract("2026-11-17", "CE", 25000, 100, 1000),
            self._contract("2026-11-17", "PE", 25000, 100, 1000),
        ]
        new = [
            self._contract("2026-11-17", "CE", 25000, 110, 1200),
            self._contract("2026-11-17", "PE", 25000, 90, 1300),
        ]
        archive = {"records": [
            {"date": "2026-11-12", "option_contracts": {"NIFTY": {"contracts": old}}},
            {"date": "2026-11-13", "option_contracts": {"NIFTY": {"contracts": new}}},
        ]}
        result = build_option_buildup_diagnostic(
            archive, "NIFTY", as_of_date="2027-01-04",
            expected_source_date="NSE_CALENDAR_UNAVAILABLE", min_matched_contracts=1
        )
        self.assertFalse(result["available"])
        self.assertIn("आधिकारिक NSE ट्रेडिंग कैलेंडर", result["reason"])
        self.assertNotIn("display_snapshot", result)

    def test_exchange_holiday_gap_does_not_stale_expected_latest_session(self):
        old = [
            self._contract("2026-12-29", "CE", 26000, 100, 1000),
            self._contract("2026-12-29", "PE", 26000, 100, 1000),
        ]
        new = [
            self._contract("2026-12-29", "CE", 26000, 110, 1200),
            self._contract("2026-12-29", "PE", 26000, 90, 1300),
        ]
        archive = {"records": [
            {"date": "2026-12-23", "option_contracts": {"NIFTY": {"contracts": old}}},
            {"date": "2026-12-24", "option_contracts": {"NIFTY": {"contracts": new}}},
        ]}
        # 25 Dec is an exchange holiday; 26-27 Dec are the weekend.
        # On 28 Dec before the new EOD file is published, 24 Dec is still
        # the expected latest completed NSE session and must remain usable.
        result = build_option_buildup_diagnostic(
            archive, "NIFTY", as_of_date="2026-12-28",
            expected_source_date="2026-12-24", max_age_days=3,
            min_matched_contracts=1
        )
        self.assertTrue(result["available"])
        self.assertEqual(result["source_date"], "2026-12-24")
        self.assertEqual(result["matched_contracts"], 2)
        self.assertEqual(result["classified_contracts"], 2)
        self.assertIsNone(result["reason"])

    def test_unavailable_when_archive_stale_or_insufficient(self):
        archive = {"records": [
            {"date": "2026-11-06", "option_contracts": {"BANKNIFTY": {"contracts": [
                self._contract("2026-11-23", "PE", 58000, 100, 1000)
            ]}}},
            {"date": "2026-11-09", "option_contracts": {"BANKNIFTY": {"contracts": [
                self._contract("2026-11-23", "PE", 58000, 110, 1200)
            ]}}},
        ]}
        stale = build_option_buildup_diagnostic(
            archive, "BANKNIFTY", as_of_date="2026-11-13", max_age_days=3,
            min_matched_contracts=1
        )
        self.assertFalse(stale["available"])
        insufficient = build_option_buildup_diagnostic(
            archive, "BANKNIFTY", as_of_date="2026-11-09", min_matched_contracts=20
        )
        self.assertFalse(insufficient["available"])

    def test_unchanged_price_or_oi_is_not_classified(self):
        rows = [
            self._contract("2026-11-17", "CE", 25000, 100, 1000),
            self._contract("2026-11-17", "PE", 25000, 100, 1000),
        ]
        changed = [
            self._contract("2026-11-17", "CE", 10000, 110, 1200),
            self._contract("2026-11-17", "PE", 25000, 110, 1000),
        ]
        archive = {"records": [
            {"date": "2026-11-12", "option_contracts": {"NIFTY": {"contracts": rows}}},
            {"date": "2026-11-13", "option_contracts": {"NIFTY": {"contracts": changed}}},
        ]}
        result = build_option_buildup_diagnostic(
            archive, "NIFTY", as_of_date="2026-11-13", min_matched_contracts=1
        )
        self.assertFalse(result["available"])
        self.assertEqual(result["classified_contracts"], 0)


    def test_integrity_guard_accepts_consistent_summary_and_details(self):
        diagnostic = {
            "available": True,
            "status": "AVAILABLE",
            "matched_contracts": 2,
            "classified_contracts": 1,
            "categories": {
                "long_build_up": {"label": "LONG BUILD-UP", "contracts": 1,
                                  "contract_details": [{"strike": 25000}]},
                "short_build_up": {"label": "SHORT BUILD-UP", "contracts": 0,
                                   "contract_details": []},
                "short_covering": {"label": "SHORT COVERING", "contracts": 0,
                                   "contract_details": []},
                "long_unwinding": {"label": "LONG UNWINDING", "contracts": 0,
                                   "contract_details": []},
            },
        }
        checked = validate_option_buildup_diagnostic(diagnostic, min_matched_contracts=1)
        self.assertTrue(checked["available"])
        self.assertEqual(checked["integrity_validation"], "PASSED")
        self.assertEqual(checked["categories"]["long_build_up"]["contracts"], 1)

    def test_integrity_guard_blocks_nifty_zero_counter_with_469_details(self):
        diagnostic = {
            "available": False,
            "status": "UNAVAILABLE",
            "source_date": "2026-11-16",
            "matched_contracts": 0,
            "classified_contracts": 0,
            "categories": {
                "long_build_up": {"label": "LONG BUILD-UP", "contracts": 37,
                                  "contract_details": [{} for _ in range(37)]},
                "short_build_up": {"label": "SHORT BUILD-UP", "contracts": 175,
                                   "contract_details": [{} for _ in range(175)]},
                "short_covering": {"label": "SHORT COVERING", "contracts": 96,
                                   "contract_details": [{} for _ in range(96)]},
                "long_unwinding": {"label": "LONG UNWINDING", "contracts": 161,
                                   "contract_details": [{} for _ in range(161)]},
            },
        }
        checked = validate_option_buildup_diagnostic(diagnostic)
        self.assertFalse(checked["available"])
        self.assertEqual(checked["integrity_validation"], "FAILED")
        self.assertEqual(checked["reported_classified_contracts"], 0)
        self.assertEqual(checked["matched_contracts"], 0)
        self.assertEqual(checked["classified_contracts"], 0)
        self.assertTrue(all(
            item["contracts"] == 0 and "contract_details" not in item
            for item in checked["categories"].values()
        ))

    def test_integrity_guard_rejects_category_detail_count_mismatch(self):
        diagnostic = {
            "available": False,
            "status": "UNAVAILABLE",
            "matched_contracts": 1,
            "classified_contracts": 1,
            "categories": {
                "long_build_up": {"contracts": 1, "contract_details": []},
                "short_build_up": {"contracts": 0, "contract_details": []},
                "short_covering": {"contracts": 0, "contract_details": []},
                "long_unwinding": {"contracts": 0, "contract_details": []},
            },
        }
        checked = validate_option_buildup_diagnostic(diagnostic)
        self.assertEqual(checked["integrity_validation"], "FAILED")
        self.assertEqual(checked["classified_contracts"], 0)



if __name__ == "__main__":
    unittest.main()
