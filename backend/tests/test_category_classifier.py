import os
import unittest
from unittest.mock import patch

from app.services.category_classifier import classify_website_category


class FakeResponse:
    def __init__(self, category="Golf", confidence=0.93):
        self.category = category
        self.confidence = confidence

    def raise_for_status(self):
        return None

    def json(self):
        import json
        return {
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "category": self.category,
                        "confidence": self.confidence,
                    })
                }
            }]
        }


class CategoryClassifierTests(unittest.TestCase):
    def test_returns_none_without_ai_credentials_for_ambiguous_site(self):
        with patch.dict(os.environ, {}, clear=True):
            result = classify_website_category(
                url="https://example.com",
                title="Welcome",
                headings=["About us"],
                content="Welcome to our website.",
            )
        self.assertIsNone(result)

    def test_classifies_golf_website_using_specific_site_evidence(self):
        result = classify_website_category(
            url="https://example.com/golf",
            title="Golf course tee times",
            headings=["Book a tee time", "Golf memberships"],
            content="Golf course booking and memberships",
        )
        self.assertEqual(result["category"], "Golf")
        self.assertGreaterEqual(result["confidence"], 0.7)
        self.assertEqual(result["method"], "rules")

    @patch("app.services.category_classifier.httpx.post")
    def test_uses_ai_fallback_and_clamps_confidence(self, mock_post):
        mock_post.return_value = FakeResponse("Technology", 1.4)
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}, clear=True):
            result = classify_website_category(
                url="https://example.com",
                title="Welcome",
                headings=["About our company"],
                content="Welcome to our company website.",
            )
        self.assertEqual(result["category"], "Technology")
        self.assertEqual(result["confidence"], 1.0)
        self.assertEqual(result["method"], "ai")
        mock_post.assert_called_once()

    @patch("app.services.category_classifier.httpx.post")
    def test_rejects_category_outside_supported_taxonomy(self, mock_post):
        mock_post.return_value = FakeResponse("Sports", 0.8)
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}, clear=True):
            result = classify_website_category(
                url="https://example.com",
                title="Welcome",
                headings=["About us"],
                content="Welcome to our website.",
            )
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
