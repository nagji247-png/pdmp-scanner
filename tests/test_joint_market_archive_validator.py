import unittest
from joint_market_archive_validator import choose_audit_dates, compare_contracts, compare_spot_values, numeric_equal

class JointMarketArchiveValidatorTests(unittest.TestCase):
    def test_numeric_comparison_tolerance(self):
        self.assertTrue(numeric_equal(25562.55, 25562.5500001))
        self.assertFalse(numeric_equal(25562.55, 25562.56))

    def test_spot_requires_both_target_indices(self):
        checks = compare_spot_values(
            {"NIFTY50": 100.0, "NIFTYBANK": 201.0},
            {"Nifty 50": 100.0, "Nifty Bank": 200.0},
            {"NIFTY50": ("NIFTY50", "Nifty 50"), "NIFTYBANK": ("NIFTYBANK", "Nifty Bank")},
        )
        self.assertEqual([x["status"] for x in checks], ["PASS", "FAIL"])

    def test_contracts_compare_expiry_oi_change_and_close(self):
        old = [{"symbol":"NIFTY","expiry":"2026-12-29","open_interest":100,"change_in_oi":-5,"close":25000.0}]
        fresh = [{"symbol":"NIFTY","expiry":"2026-12-29","open_interest":100,"change_in_oi":-5,"close":25000.0}]
        self.assertTrue(all(x["status"] == "PASS" for x in compare_contracts(old, fresh, {"NIFTY"})))
        fresh[0]["open_interest"] = 101
        self.assertTrue(any(x["field"].endswith(".open_interest") and x["status"] == "FAIL"
                            for x in compare_contracts(old, fresh, {"NIFTY"})))

    def test_union_date_selection_exposes_missing_rows(self):
        archives = {
            "a":{"records":[{"date":"2026-12-18"},{"date":"2026-12-21"}]},
            "b":{"records":[{"date":"2026-12-18"},{"date":"2026-12-20"}]},
        }
        self.assertEqual(choose_audit_dates(archives, 3), ["2026-12-18","2026-12-20","2026-12-21"])

if __name__ == "__main__":
    unittest.main()
