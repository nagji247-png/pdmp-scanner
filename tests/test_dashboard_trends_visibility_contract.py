import unittest
from pathlib import Path


class DashboardTrendsVisibilityContractTests(unittest.TestCase):
    def test_validated_reading_is_not_expired_by_clock_slot(self):
        source = (Path(__file__).resolve().parents[1] / "dashboard-main.js").read_text(encoding="utf-8")
        start = source.index("function isSharedTrendsReadingVisible(")
        end = source.index("\nfunction isRecoveredManualReadingVisible(", start)
        helper = source[start:end]

        self.assertIn('trends.scan_status !== "success"', helper)
        self.assertIn("trends.scan_trigger !== mood.scan_trigger", helper)
        self.assertIn("return true;", helper)
        self.assertNotIn("const slots =", helper)
        self.assertNotIn("utcBoundary", helper)

    def test_both_dashboard_panels_use_the_shared_visibility_rule(self):
        source = (Path(__file__).resolve().parents[1] / "dashboard-main.js").read_text(encoding="utf-8")
        self.assertIn("isSharedTrendsReadingVisible(data.trends, t)", source)
        self.assertIn("isSharedTrendsReadingVisible(t, combinedMood)", source)

    def test_question_highlights_are_displayed_from_the_exact_same_scan_only(self):
        source = (Path(__file__).resolve().parents[1] / "dashboard-main.js").read_text(encoding="utf-8")
        self.assertIn('🔎 भीड़ के सवाल · Google Trends रुचि सूचकांक', source)
        self.assertIn('दोनों सवाल इसी 35-keyword स्कैन से · अलग API Request नहीं', source)
        self.assertEqual(
            source.count('qh.basis === "same_35_phrase_scan_no_additional_google_trends_request"'),
            2,
        )
        self.assertIn('qh.source_data_time === t.source_data_time', source)
        self.assertIn('questionData.basis === "same_35_phrase_scan_no_additional_google_trends_request"', source)
        self.assertIn('questionData.source_data_time === combinedMood.source_data_time', source)


if __name__ == "__main__":
    unittest.main()
