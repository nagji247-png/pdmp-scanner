import unittest

import fetch_and_score


class ManualTrendsCooldownTests(unittest.TestCase):
    def test_manual_429_does_not_persist_next_scheduled_slot_cooldown(self):
        self.assertFalse(
            fetch_and_score.should_persist_google_trends_cooldown(
                "workflow_dispatch", "Google Trends HTTP 429 Too Many Requests"
            )
        )

    def test_scheduled_429_still_persists_next_scheduled_slot_cooldown(self):
        self.assertTrue(
            fetch_and_score.should_persist_google_trends_cooldown(
                "schedule", "Google Trends HTTP 429 Too Many Requests"
            )
        )

    def test_http_404_does_not_persist_rate_limit_cooldown(self):
        self.assertFalse(
            fetch_and_score.should_persist_google_trends_cooldown(
                "schedule", "Google Trends HTTP 404 Not Found"
            )
        )

    def test_http_403_block_does_not_persist_429_cooldown(self):
        self.assertFalse(
            fetch_and_score.should_persist_google_trends_cooldown(
                "schedule", "Google Trends HTTP 403 Forbidden"
            )
        )

    def test_non_429_failure_does_not_persist_rate_limit_cooldown(self):
        for event in ("workflow_dispatch", "schedule"):
            with self.subTest(event=event):
                self.assertFalse(
                    fetch_and_score.should_persist_google_trends_cooldown(
                        event, "Google Trends empty response"
                    )
                )


if __name__ == "__main__":
    unittest.main()
