import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import crowd_mood_v2
import fetch_and_score as fas


class TrendsScanPublicationContractTests(unittest.TestCase):
    def test_publisher_stamps_matching_identity_on_trends_and_crowd_mood(self):
        started = "2026-12-13T08:00:00+00:00"
        scan_id = "manual-scan-test-123"
        seed = {
            "requested": True,
            "ok": True,
            "scan_id": scan_id,
            "scan_started_at": started,
            "scan_trigger": "manual",
            "scheduled_slot_id": None,
            "source_data_time": started,
            "terms": [],
        }
        data = {
            "trends": {
                "ok": True, "stale": False, "scan_status": "success",
                "scan_id": scan_id, "scan_started_at": started,
                "scan_trigger": "manual", "scheduled_slot_id": None,
                "source_data_time": started,
            },
            "crowd_mood_seed": seed,
            "crowd_mood": {"ok": False},
        }
        mood = {
            "ok": True, "stale": False,
            "source_data_time": started,
            "valid_until_utc": "2026-12-13T10:00:00Z",
            "source_timeframe": "now 1-d",
            "today_basis": "now_1d_35_phrase_scan",
            "bullish_pct": 50.0, "bearish_pct": 50.0,
            "bull_score_pct": 45.0, "bear_score_pct": 45.0,
            "neutral_score_pct": 10.0,
        }
        highlights = {
            "ok": True, "source_timeframe": "now 1-d",
            "anchor": crowd_mood_v2.ANCHOR,
            "source_data_time": started,
            "items": [
                {**item, "interest": 25.0}
                for item in crowd_mood_v2.QUESTION_HIGHLIGHTS
            ],
        }

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(crowd_mood_v2, "_validated_35_phrase_seed", return_value=mood), patch.object(
                crowd_mood_v2, "fetch_question_highlights", return_value=highlights
            ), patch.object(
                crowd_mood_v2, "_combined_question_score", return_value={"combined_ok": True}
            ):
                self.assertTrue(crowd_mood_v2.refresh_data_file(path))
            saved = json.loads(path.read_text(encoding="utf-8"))

        trends = saved["trends"]
        published_mood = saved["crowd_mood"]
        for key in ("scan_id", "scan_started_at", "scan_completed_at", "scan_trigger", "scheduled_slot_id"):
            self.assertEqual(trends.get(key), published_mood.get(key), key)
        self.assertEqual(trends["scan_id"], scan_id)
        self.assertEqual(trends["scan_trigger"], "manual")
        self.assertEqual(trends["scan_status"], "success")
        self.assertEqual(published_mood["scan_status"], "success")
        self.assertEqual(trends["scan_completed_at"], published_mood["scan_completed_at"])
        self.assertTrue(trends["scan_completed_at"])

    def test_question_highlight_failure_hides_all_three_panels(self):
        started = "2026-12-13T08:00:00+00:00"
        seed = {
            "requested": True, "ok": True, "scan_id": "scan-question-fail",
            "scan_started_at": started, "scan_trigger": "scheduled",
            "scheduled_slot_id": "1330", "source_data_time": started, "terms": [],
        }
        data = {
            "trends": {"ok": True, "stale": False, "scan_status": "success",
                       "scan_id": seed["scan_id"], "scan_started_at": started,
                       "scan_trigger": "scheduled", "scheduled_slot_id": "1330",
                       "source_data_time": started},
            "crowd_mood_seed": seed,
        }
        mood = {
            "ok": True, "stale": False, "source_data_time": started,
            "valid_until_utc": "2026-12-13T10:00:00Z",
            "source_timeframe": "now 1-d", "today_basis": "now_1d_35_phrase_scan",
            "bullish_pct": 50.0, "bearish_pct": 50.0,
            "bull_score_pct": 45.0, "bear_score_pct": 45.0, "neutral_score_pct": 10.0,
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(crowd_mood_v2, "_validated_35_phrase_seed", return_value=mood), patch.object(
                crowd_mood_v2, "fetch_question_highlights", side_effect=RuntimeError("simulated question 429")
            ), patch.object(
                crowd_mood_v2, "_combined_question_score",
                return_value={"combined_ok": False, "combined_basis": "equal_weight_three_way_search_mix_and_question_interest"}
            ):
                self.assertTrue(crowd_mood_v2.refresh_data_file(path))
            saved = json.loads(path.read_text(encoding="utf-8"))

        self.assertTrue(saved["trends"]["ok"])
        self.assertTrue(saved["crowd_mood"]["ok"])
        self.assertEqual(saved["trends"]["scan_status"], "success")
        self.assertEqual(saved["crowd_mood"]["scan_status"], "success")
        self.assertFalse(saved["crowd_mood"]["combined_ok"])
        self.assertFalse(saved["crowd_mood"]["question_highlights"]["ok"])

    def test_pdmp_workflow_runs_publisher_and_preserves_local_trends_for_scan_runs(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/scan.yml").read_text(encoding="utf-8")
        self.assertIn("run: python crowd_mood_v2.py", workflow)
        self.assertIn("TRENDS_SCAN_REQUESTED: ${{ steps.trends_slot_selection.outputs.enabled }}", workflow)
        self.assertIn('if [ "$TRENDS_SCAN_REQUESTED" != "true" ]', workflow)
        self.assertIn("This PDMP run owns Google Trends; keeping its current publication.", workflow)


    def test_failed_manual_trends_scan_preserves_previous_publication(self):
        previous_seed = {"requested": False, "ok": False, "terms": []}
        previous_trends = {
            "ok": True, "scan_id": "last-success", "scan_trigger": "scheduled",
            "scheduled_slot_id": "1330", "crowd_terms": [{"term": "nifty", "now": 1}],
        }
        seed = fas.build_isolated_crowd_mood_seed(
            trends=previous_trends, trends_scan=True, fresh_trends={"ok": False, "error": "429"},
            now_utc=__import__("datetime").datetime(2026, 12, 14, tzinfo=__import__("datetime").timezone.utc),
            slot_id="", event_name="workflow_dispatch", previous_seed=previous_seed,
        )
        self.assertIs(seed["requested"], False)
        self.assertEqual(seed["status"], "manual_scan_failed_preserved_previous")

    def test_failed_scheduled_trends_scan_requests_failure_publication(self):
        import datetime as dt
        now = dt.datetime(2026, 12, 14, tzinfo=dt.timezone.utc)
        failed_trends = {
            "ok": False, "scan_id": "scheduled-failure", "scan_trigger": "scheduled",
            "scheduled_slot_id": "1330", "scan_started_at": now.isoformat(),
        }
        seed = fas.build_isolated_crowd_mood_seed(
            trends=failed_trends, trends_scan=True, fresh_trends={"ok": False, "error": "429"},
            now_utc=now, slot_id="1330", event_name="schedule", previous_seed=None,
        )
        self.assertIs(seed["requested"], True)
        self.assertIs(seed["ok"], False)
        self.assertEqual(seed["scan_id"], "scheduled-failure")


if __name__ == "__main__":
    unittest.main()
