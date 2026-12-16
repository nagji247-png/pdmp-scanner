import json
import tempfile
import unittest
from pathlib import Path

from market_mood_index import (build_snapshot, build_index_component, build_participant_component,
                                calculate_historical_score, classify_price_oi_quadrant)


class MarketMoodIndexInputTests(unittest.TestCase):
    def test_participant_component_uses_fii_dii_pro_and_excludes_client(self):
        data = {"source": "NSE official participant-wise OI", "records": [{
            "date": "2026-12-11",
            "participants": {
                "FII": {"future_index_net": -86149},
                "DII": {"future_index_net": 14064},
                "PRO": {"future_index_net": -11529},
                "CLIENT": {"future_index_net": 83614},
            },
        }]}
        result = build_participant_component(data)
        self.assertEqual(result["combined_net"], -83614)
        self.assertNotIn("CLIENT", result["participants"])
        self.assertFalse(result["client_counted_separately"])

    def test_index_component_requires_same_session_for_spot_and_futures(self):
        spot = [{"date": "2026-12-14", "source": "NSE", "indices": {"Nifty 50": 25931.5}}]
        futures = [{"date": "2026-12-11", "source": "NSE", "contracts": [{
            "symbol": "NIFTY", "expiry": "2026-12-29", "open_interest": 100000,
            "change_in_oi": 5000, "close": 26000,
        }]}]
        result = build_index_component("NIFTY", spot, futures, ("Nifty 50",))
        self.assertEqual(result["status"], "date_mismatch")
        self.assertEqual(result["spot_date"], "2026-12-14")

    def test_index_component_uses_front_month_only_and_computes_oi_change_pct(self):
        spot = [
            {"date": "2026-12-10", "source": "NSE official", "indices": {"Nifty 50": 25719.45}},
            {"date": "2026-12-11", "source": "NSE official", "indices": {"Nifty 50": 25921.8}},
        ]
        futures = [{"date": "2026-12-11", "source": "NSE official", "contracts": [
            {"symbol": "NIFTY", "expiry": "2026-12-29", "open_interest": 105000,
             "change_in_oi": 5000, "close": 26016.7},
            {"symbol": "NIFTY", "expiry": "2027-01-25", "open_interest": 25000,
             "change_in_oi": 1000, "close": 26190.3},
        ]}]
        result = build_index_component("NIFTY", spot, futures, ("Nifty 50",))
        self.assertEqual(result["status"], "raw_ready")
        self.assertEqual(result["front_expiry"], "2026-12-29")
        self.assertEqual(result["open_interest"], 105000)
        self.assertEqual(result["change_in_oi_pct"], 5.0)
        self.assertAlmostEqual(result["spot_change_pct"], 0.7868, places=4)


    def test_research_only_futures_archive_is_not_score_ready(self):
        spot = [
            {"date": "2026-12-10", "source": "NSE official", "indices": {"Nifty 50": 25719.45}},
            {"date": "2026-12-11", "source": "NSE official", "indices": {"Nifty 50": 25921.8}},
        ]
        futures = [{"date": "2026-12-11", "source": "NSE official", "research_only": True,
                    "score_eligible": False, "contracts": [{
                        "symbol": "NIFTY", "expiry": "2026-12-29", "open_interest": 105000,
                        "change_in_oi": 5000, "close": 26016.7,
                    }]}]
        result = build_index_component("NIFTY", spot, futures, ("Nifty 50",))
        self.assertEqual(result["status"], "research_only_futures")
        self.assertTrue(result["futures_research_only"])

    def test_research_only_nse_spot_is_not_marked_raw_ready(self):
        spot = [
            {"date": "2026-12-10", "source": "NSE official", "indices": {"Nifty 50": 25719.45}},
            {"date": "2026-12-11", "source": "NSE official", "research_only": True,
             "score_eligible": False, "indices": {"Nifty 50": 25921.8}},
        ]
        futures = [{"date": "2026-12-11", "source": "NSE official", "contracts": [{
            "symbol": "NIFTY", "expiry": "2026-12-29", "open_interest": 105000,
            "change_in_oi": 5000, "close": 26016.7,
        }]}]
        result = build_index_component("NIFTY", spot, futures, ("Nifty 50",))
        self.assertEqual(result["status"], "research_only_spot")
        self.assertTrue(result["spot_research_only"])
        self.assertFalse(result["futures_research_only"])

    def test_snapshot_never_publishes_score_when_weights_are_unapproved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "participant_oi_history.json").write_text(json.dumps({
                "records": [{"date": "2026-12-11", "participants": {
                    "FII": {"future_index_net": -100},
                    "DII": {"future_index_net": 50},
                    "PRO": {"future_index_net": -25},
                }}]
            }), encoding="utf-8")
            (root / "nse_index_futures_archive.json").write_text(json.dumps({
                "records": [{"date": "2026-12-11", "contracts": [
                    {"symbol": "NIFTY", "expiry": "2026-12-29", "open_interest": 1000, "change_in_oi": 50, "close": 100},
                    {"symbol": "BANKNIFTY", "expiry": "2026-12-29", "open_interest": 2000, "change_in_oi": -50, "close": 200},
                ]}]
            }), encoding="utf-8")
            (root / "nse_index_close_archive.json").write_text(json.dumps({
                "records": [
                    {"date": "2026-12-10", "source": "NSE official",
                     "indices": {"Nifty 50": 25719.45, "Nifty Bank": 63869.55}},
                    {"date": "2026-12-11", "source": "NSE official",
                     "indices": {"Nifty 50": 25921.8, "Nifty Bank": 64552.9}}
                ]
            }), encoding="utf-8")
            (root / "bse_sensex_close_archive.json").write_text(json.dumps({
                "records": [
                    {"date": "2026-12-10", "close": 83839.77, "source": "BSE official", "research_only": False},
                    {"date": "2026-12-11", "close": 84605.19, "source": "BSE official", "research_only": False}
                ]
            }), encoding="utf-8")
            (root / "bse_sensex_futures_archive.json").write_text(json.dumps({
                "records": [{"date": "2026-12-11", "source": "BSE official",
                             "contracts": [{"symbol": "SENSEX", "expiry": "2026-12-29",
                             "open_interest": 3000, "change_in_oi": 100, "close": 84600}]}]
            }), encoding="utf-8")
            result = build_snapshot(tmp)
            self.assertEqual(result["status"], "raw_inputs_ready")
            self.assertEqual(result["aligned_session"], "2026-12-11")
            self.assertIsNone(result["score"])
            self.assertEqual(result["score_status"], "insufficient_common_sessions")

    def test_missing_sensex_futures_keeps_snapshot_incomplete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bse_sensex_close_archive.json").write_text(json.dumps({
                "records": [
                    {"date": "2026-12-10", "close": 83839.77, "source": "BSE"},
                    {"date": "2026-12-11", "close": 84605.19, "source": "BSE"}
                ]
            }), encoding="utf-8")
            result = build_snapshot(tmp)
            self.assertEqual(result["components"]["sensex_price_oi"]["status"], "missing_futures_oi")
            self.assertEqual(result["status"], "incomplete")
            self.assertIsNone(result["score"])



    def test_weighted_historical_score_uses_approved_weights_and_is_bounded(self):
        sessions = []
        for day in range(22):
            sessions.append({"date": f"2026-11-{12 + day:02d}",
                "participant_futures": {"combined_net": day - 11},
                "nifty_price_oi": {"spot_change_pct": .5, "change_in_oi_pct": 1},
                "banknifty_price_oi": {"spot_change_pct": -.5, "change_in_oi_pct": 1},
                "sensex_price_oi": {"spot_change_pct": .5, "change_in_oi_pct": -1}})
        score, details = calculate_historical_score(sessions)
        self.assertGreaterEqual(score, 0)
        self.assertLessEqual(score, 100)
        self.assertEqual(details["weights"], {"participant_futures": 30, "nifty_price_oi": 30, "banknifty_price_oi": 25, "sensex_price_oi": 15})
        self.assertFalse(details["score_eligible"])

    def test_zero_index_change_is_missing_not_imputed_as_neutral(self):
        sessions = []
        for day in range(22):
            sessions.append({"date": f"2026-11-{day + 1:02d}",
                "participant_futures": {"combined_net": day - 10},
                "nifty_price_oi": {"spot_change_pct": .5, "change_in_oi_pct": 1},
                "banknifty_price_oi": {"spot_change_pct": -.5, "change_in_oi_pct": 1},
                "sensex_price_oi": {"spot_change_pct": .5, "change_in_oi_pct": 1}})
        sessions[0]["sensex_price_oi"]["spot_change_pct"] = 0
        score, details = calculate_historical_score(sessions)
        self.assertIsNone(score)
        self.assertEqual(details["status"], "incomplete_index_history")
        self.assertEqual(details["available"], 21)


    def test_all_four_price_oi_quadrants_are_classified_correctly(self):
        cases = [
            ({"spot_change_pct": 1.2, "change_in_oi_pct": 3.4}, "long_build_up", 1.0),
            ({"spot_change_pct": -1.2, "change_in_oi_pct": 3.4}, "short_build_up", -1.0),
            ({"spot_change_pct": 1.2, "change_in_oi_pct": -3.4}, "short_covering", 1.0),
            ({"spot_change_pct": -1.2, "change_in_oi_pct": -3.4}, "long_unwinding", -1.0),
        ]
        for item, expected_quadrant, expected_direction in cases:
            result = classify_price_oi_quadrant(item)
            self.assertEqual(result["quadrant"], expected_quadrant)
            self.assertEqual(result["direction"], expected_direction)

    def test_zero_or_missing_price_oi_does_not_get_a_quadrant(self):
        self.assertIsNone(classify_price_oi_quadrant({"spot_change_pct": 0, "change_in_oi_pct": 2}))
        self.assertIsNone(classify_price_oi_quadrant({"spot_change_pct": 2, "change_in_oi_pct": 0}))
        self.assertIsNone(classify_price_oi_quadrant({"spot_change_pct": None, "change_in_oi_pct": 2}))

    def test_historical_score_requires_22_sessions(self):
        score, details = calculate_historical_score([])
        self.assertIsNone(score)
        self.assertEqual(details["status"], "insufficient_common_sessions")
        self.assertEqual(details["required"], 22)

if __name__ == "__main__":
    unittest.main()
