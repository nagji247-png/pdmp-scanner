import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import crowd_mood_v2


class FailedTrendsScanVisibilityTests(unittest.TestCase):
    def test_failed_requested_scan_does_not_restore_previous_three_panel_reading(self):
        previous_trends = {
            "ok": True, "source_data_time": "2026-12-12T07:30:00+05:30",
            "bull_score_pct": 45, "bear_score_pct": 40, "neutral_score_pct": 15,
        }
        previous_mood = {
            "ok": True, "source_data_time": "2026-12-12T07:30:00+05:30",
            "bullish_pct": 52, "bearish_pct": 48,
        }
        data = {
            "trends": previous_trends,
            "crowd_mood": previous_mood,
            "crowd_mood_seed": {
                "requested": True, "ok": False, "terms": [],
                "scan_id": "failed-scan-1330",
                "scheduled_slot_id": "1330",
            },
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with patch.object(
                crowd_mood_v2, "_validated_35_phrase_seed",
                side_effect=ValueError("simulated failed scan"),
            ):
                self.assertTrue(crowd_mood_v2.refresh_data_file(path))
            saved = json.loads(path.read_text(encoding="utf-8"))

        self.assertIs(saved["trends"]["ok"], False)
        self.assertIs(saved["crowd_mood"]["ok"], False)
        self.assertEqual(saved["trends"]["scan_id"], "failed-scan-1330")
        self.assertEqual(saved["crowd_mood"]["scan_id"], "failed-scan-1330")
        self.assertEqual(saved["trends"]["scheduled_slot_id"], "1330")
        self.assertEqual(saved["crowd_mood"]["scheduled_slot_id"], "1330")
        self.assertNotIn("previous_trends_snapshot", saved["crowd_mood_seed"])
        self.assertNotIn("previous_crowd_mood_snapshot", saved["crowd_mood_seed"])


if __name__ == "__main__":
    unittest.main()
