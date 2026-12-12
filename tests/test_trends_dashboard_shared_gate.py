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

    def test_gate_requires_matching_scan_identity_and_success(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        for condition in (
            'trends.scan_status !== "success"',
            'mood.scan_status !== "success"',
            "trends.scan_id !== mood.scan_id",
            "trends.scan_started_at !== mood.scan_started_at",
            "stamp >= boundaryUtc",
        ):
            self.assertIn(condition, text)

    def test_gate_uses_ist_schedule_boundaries_not_45_minute_expiry(self):
        text = DASHBOARD.read_text(encoding="utf-8")
        self.assertIn('timeZone: "Asia/Kolkata"', text)
        self.assertIn("const slots = [450, 570, 690, 810, 1230]", text)
        self.assertNotIn("45 * 60 * 1000", text)


if __name__ == "__main__":
    unittest.main()
