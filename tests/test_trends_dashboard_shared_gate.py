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

    def test_scheduled_reading_expires_at_next_slot_even_if_it_did_not_run(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        start = text.index("function isSharedTrendsReadingVisible")
        end = text.index("function renderCrowd", start)
        gate = text[start:end]
        self.assertIn("trends.scheduled_slot_id === activeSlot.id", gate)
        self.assertIn("stamp >= boundary", gate)
        self.assertIn('timeZone: "Asia/Kolkata"', gate)

    def test_manual_reading_is_visible_until_next_scheduled_slot(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        start = text.index("function isSharedTrendsReadingVisible")
        end = text.index("function renderCrowd", start)
        gate = text[start:end]
        self.assertIn('trends.scan_trigger === "manual"', gate)
        self.assertIn("slots.find(item => item.minute > manualTime.minute)", gate)
        self.assertIn("now.getTime() < utcBoundary(nextDate, next.minute)", gate)

    def test_failed_or_hidden_reading_never_renders_cached_source_timestamp(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        start = text.index("function renderTrends(t, combinedMood)")
        end = text.index("\\n}", start) + 2
        render = text[start:end]
        self.assertIn("const failed = !recovered && (!t.ok || !!t.stale || !sharedTrendsVisible);", render)
        self.assertIn(": (!failed && t.cached", render)
        self.assertNotIn(": (t.cached", render)


if __name__ == "__main__":
    unittest.main()
