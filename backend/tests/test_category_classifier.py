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
    def test_returns_none_without_groq_api_key(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(classify_website_category(url="https://example.com"))

    @patch("app.services.category_classifier.httpx.post")
    def test_classifies_golf_website_and_clamps_confidence(self, mock_post):
        mock_post.return_value = FakeResponse("Golf", 1.4)
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}, clear=True):
            result = classify_website_category(
                url="https://golf.example",
                title="Golf course tee times",
                headings=["Book a tee time"],
                content="Golf course booking and memberships",
            )
        self.assertEqual(result["category"], "Golf")
        self.assertEqual(result["confidence"], 1.0)
        mock_post.assert_called_once()

    @patch("app.services.category_classifier.httpx.post")
    def test_rejects_category_outside_supported_taxonomy(self, mock_post):
        mock_post.return_value = FakeResponse("Sports", 0.8)
        with patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}, clear=True):
            result = classify_website_category(url="https://example.com")
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
