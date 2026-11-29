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
        observations.append({
            "signal_date": f"2026-11-{20+i:02d}",
            "next_session_date": f"2026-11-{21+i:02d}",
            "windows": {"atm_plus_minus_10": {"contract_details": list(pair)}},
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
