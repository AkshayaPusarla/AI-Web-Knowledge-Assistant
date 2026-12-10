import json
import os
import unittest
from unittest.mock import Mock, patch

from app.services.category_classifier import classify_website_category


class WebsiteCategoryClassifierTests(unittest.TestCase):
    @patch.dict(os.environ, {"GROQ_API_KEY": "test-key", "GROQ_MODEL": "test-model"})
    @patch("app.services.category_classifier.httpx.post")
    def test_ai_is_primary_and_uses_full_site_context(self, mock_post):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": json.dumps({
                "category": "Badminton",
                "confidence": 0.94,
            })}}]
        }
        mock_post.return_value = response

        result = classify_website_category(
            url="https://example-sports.test",
            title="Court Booking Platform",
            description="Find and reserve badminton courts",
            headings=["Badminton courts", "Book a court", "Membership"],
            content="Reserve a badminton court near you.",
        )

        self.assertEqual(result["category"], "Badminton")
        self.assertEqual(result["method"], "ai")
        self.assertEqual(result["confidence"], 0.94)
        sent_payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_payload["model"], "test-model")
        prompt = sent_payload["messages"][1]["content"]
        self.assertIn("website_url", prompt)
        self.assertIn("navigation_and_headings", prompt)

    @patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}, clear=False)
    @patch("app.services.category_classifier.httpx.post")
    def test_low_confidence_ai_result_falls_back_to_strong_rules(self, mock_post):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": '{"category":"Other","confidence":0.2}'}}]
        }
        mock_post.return_value = response

        result = classify_website_category(
            url="https://example.test/golf",
            title="Golf Course and Tee Time Booking",
            headings=["Book a tee time", "Golf memberships"],
        )

        self.assertEqual(result["category"], "Golf")
        self.assertEqual(result["method"], "rules")

    @patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}, clear=False)
    @patch("app.services.category_classifier.httpx.post")
    def test_provider_failure_does_not_break_classification(self, mock_post):
        import httpx
        mock_post.side_effect = httpx.TimeoutException("timeout")

        result = classify_website_category(
            url="https://example.test/shop",
            title="Online Store",
            headings=["Shop now", "All products"],
        )

        self.assertEqual(result["category"], "E-commerce")
        self.assertEqual(result["method"], "rules")

    @patch.dict(os.environ, {}, clear=True)
    def test_rules_fallback_works_without_ai_credentials(self):
        result = classify_website_category(
            url="https://example.test/golf",
            title="Golf Club",
            headings=["Book a tee time"],
        )

        self.assertEqual(result["category"], "Golf")
        self.assertEqual(result["method"], "rules")


if __name__ == "__main__":
    unittest.main()
