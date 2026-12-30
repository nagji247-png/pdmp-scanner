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

    def test_question_highlights_are_suppressed_and_excluded_from_score_panels(self):
        source = (Path(__file__).resolve().parents[1] / "dashboard-main.js").read_text(encoding="utf-8")
        self.assertIn('🔎 भीड़ के सवाल · Google Trends रुचि सूचकांक', source)
        self.assertIn('const qItems = [];', source)
        self.assertIn('questionHtml', source)
        self.assertIn('qh.ok === false && Array.isArray(qh.items) && qh.items.length === 0', source)
        self.assertIn('combinedMood.combined_basis === "single_35_phrase_scan_excluding_two_zero_weight_market_questions"', source)
        self.assertIn('questionsExcluded', source)
        self.assertIn('legacyZeroQuestions', source)
        self.assertIn('t.crowd_terms.filter(p => !["kya share market girega", "kya share market upar jayega"]', source)
        self.assertIn('const valid = t.ok === true && !t.stale && questionsExcluded && mainFresh', source)


if __name__ == "__main__":
    unittest.main()
