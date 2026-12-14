import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
DASHBOARD = ROOT / "dashboard-main.js"


class SharedTrendsDashboardGateTests(unittest.TestCase):
    def test_all_three_panels_use_the_same_shared_scan_gate(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        self.assertIn("function isSharedTrendsReadingVisible", text)
        self.assertIn("isSharedTrendsReadingVisible(data.trends, t)", text)
        self.assertIn("isSharedTrendsReadingVisible(legacy, t)", text)
        self.assertIn("isSharedTrendsReadingVisible(t, combinedMood)", text)

    def test_gate_requires_matching_successful_scan_identity(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        for condition in (
            'trends.scan_status !== "success"',
            'mood.scan_status !== "success"',
            "trends.scan_id !== mood.scan_id",
            "trends.scan_started_at !== mood.scan_started_at",
            "trends.scan_completed_at !== mood.scan_completed_at",
            "trends.scheduled_slot_id !== mood.scheduled_slot_id",
            "trends.scan_trigger !== mood.scan_trigger",
        ):
            self.assertIn(condition, text)

    def test_reading_is_not_expired_by_clock_when_scheduled_slot_is_missed(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        start = text.index("function isSharedTrendsReadingVisible")
        end = text.index("function renderCrowd", start)
        gate = text[start:end]
        self.assertIn("return true;", gate)
        self.assertIn("another scheduled scan actually", gate)
        self.assertNotIn("activeSlot", gate)
        self.assertNotIn("utcBoundary", gate)

    def test_manual_reading_remains_visible_until_next_scan_result(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        start = text.index("function isSharedTrendsReadingVisible")
        end = text.index("function renderCrowd", start)
        gate = text[start:end]
        self.assertIn("Manual scans follow the same rule", gate)
        self.assertIn('trends.scan_status !== "success"', gate)
        self.assertIn('mood.scan_status !== "success"', gate)
        self.assertIn("return true;", gate)

    def test_failed_or_hidden_reading_never_renders_cached_source_timestamp(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        start = text.index("function renderTrends(t, combinedMood)")
        end = text.index("\n}", start) + 2
        render = text[start:end]
        self.assertIn("const failed = !recovered && (!t.ok || !!t.stale || !sharedTrendsVisible);", render)
        self.assertIn(": (!failed && t.cached", render)
        self.assertNotIn(": (t.cached", render)


if __name__ == "__main__":
    unittest.main()
