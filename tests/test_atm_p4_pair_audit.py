import unittest

from atm_p4_pair_audit import build_p4_audit


def detail(side, classified, direction=None, reason=None):
    return {
        "expiry": "2026-12-01", "strike": 25000, "side": side,
        "distance_from_atm_steps": 7, "distance_band": "ATM_6_10",
        "classified": classified, "direction": direction,
        "category": "long_build_up" if classified else None,
        "oi_change": 100 if side == "CE" else -100,
        "oi_change_quantity": 100 if classified else None,
        "premium_change": 2 if classified else 0,
        "previous_premium": 100, "current_premium": 102 if classified else 100,
        "reason": reason,
    }


def report_with_pairs():
    observations = []
    fixtures = [
        (detail("CE", True, "bullish"), detail("PE", True, "bullish")),
        (detail("CE", True, "bearish"), detail("PE", False, reason="ZERO_OI_CHANGE")),
        (detail("CE", False, reason="ZERO_PREMIUM_CHANGE"), detail("PE", True, "bullish")),
        (detail("CE", False, reason="ZERO_OI_CHANGE"), detail("PE", False, reason="ZERO_OI_CHANGE")),
    ]
    for i, pair in enumerate(fixtures):
        expected = [{
            "expiry": "2026-12-01", "strike": 25000, "side": side,
            "distance_from_atm_steps": 7, "distance_band": "ATM_6_10",
            "availability": "MATCHED",
        } for side in ("CE", "PE")]
        observations.append({
            "signal_date": f"2026-11-{20+i:02d}",
            "next_session_date": f"2026-11-{21+i:02d}",
            "windows": {"atm_plus_minus_10": {
                "contract_details": list(pair), "expected_contracts": expected,
            }},
        })
    return {
        "status": "exploratory_only",
        "by_asset": {"NIFTY": {"observations": observations},
                     "BANKNIFTY": {"observations": []}},
    }


class P4PairAuditTests(unittest.TestCase):
    def test_four_classification_states_are_distinguished(self):
        legs, pairs, summary = build_p4_audit(report_with_pairs())
        self.assertEqual(len(legs), 8)
        self.assertEqual(len(pairs), 4)
        self.assertEqual(summary["pair_status_counts"], {
            "BOTH_CLASSIFIED": 1,
            "BOTH_UNCLASSIFIED": 1,
            "CE_ONLY_CLASSIFIED": 1,
            "PE_ONLY_CLASSIFIED": 1,
        })


    def test_missing_ce_pe_and_both_missing_are_counted_from_expected_grid(self):
        report = report_with_pairs()
        # Remove CE from pair 1, PE from pair 2, and both legs from pair 3.
        observations = report["by_asset"]["NIFTY"]["observations"]
        observations[0]["windows"]["atm_plus_minus_10"]["contract_details"] = [
            row for row in observations[0]["windows"]["atm_plus_minus_10"]["contract_details"]
            if row["side"] != "CE"
        ]
        observations[1]["windows"]["atm_plus_minus_10"]["contract_details"] = [
            row for row in observations[1]["windows"]["atm_plus_minus_10"]["contract_details"]
            if row["side"] != "PE"
        ]
        observations[2]["windows"]["atm_plus_minus_10"]["contract_details"] = []
        _legs, pairs, summary = build_p4_audit(report)
        statuses = {row["signal_date"]: row["pair_status"] for row in pairs}
        self.assertEqual(statuses["2026-11--20".replace("--", "-")], "MISSING_CE")
        self.assertEqual(statuses["2026-11-21"], "MISSING_PE")
        self.assertEqual(statuses["2026-11-22"], "BOTH_MISSING")
        self.assertEqual(summary["expected_pair_count"], 4)
        self.assertEqual(summary["expected_leg_count"], 8)
        self.assertEqual(summary["missing_leg_count"], 4)

    def test_missing_expected_grid_fails_closed(self):
        report = report_with_pairs()
        for obs in report["by_asset"]["NIFTY"]["observations"]:
            obs["windows"]["atm_plus_minus_10"].pop("expected_contracts")
        with self.assertRaisesRegex(ValueError, "expected-contract grid missing"):
            build_p4_audit(report)

    def test_direction_agreement_is_reported_without_claiming_independent_signal(self):
        _legs, pairs, summary = build_p4_audit(report_with_pairs())
        self.assertTrue(pairs[0]["oi_direction_match"])
        self.assertIn("not independent confirmation", summary["oi_direction_match_limit"])

    def test_duplicate_contract_leg_fails_closed(self):
        report = report_with_pairs()
        report["by_asset"]["NIFTY"]["observations"][0]["windows"]["atm_plus_minus_10"]["contract_details"].append(
            detail("CE", True, "bullish")
        )
        with self.assertRaisesRegex(ValueError, "duplicate P4 contract leg"):
            build_p4_audit(report)

    def test_other_distance_bands_are_excluded(self):
        report = report_with_pairs()
        report["by_asset"]["NIFTY"]["observations"][0]["windows"]["atm_plus_minus_10"]["contract_details"].append({
            **detail("CE", True, "bullish"), "distance_band": "ATM_3_5", "strike": 24900
        })
        legs, pairs, _summary = build_p4_audit(report)
        self.assertEqual(len(legs), 8)
        self.assertEqual(len(pairs), 4)


if __name__ == "__main__":
    unittest.main()
