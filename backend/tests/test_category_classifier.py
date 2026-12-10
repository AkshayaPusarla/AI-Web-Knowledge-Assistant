import json
import os
import unittest
from unittest.mock import Mock, patch

from app.services.category_classifier import classify_website_category


class WebsiteCategoryClassifierTests(unittest.TestCase):
    @patch.dict(os.environ, {}, clear=True)
    def test_returns_none_when_groq_key_is_not_configured(self):
        self.assertIsNone(classify_website_category(title="Example"))

    @patch("app.services.category_classifier.httpx.post")
    @patch.dict(os.environ, {"GROQ_API_KEY": "test-key", "GROQ_MODEL": "test-model"})
    def test_returns_valid_category_and_confidence(self, post):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": json.dumps({
                "category": "E-commerce", "confidence": 0.94
            })}}]
        }
        post.return_value = response

        result = classify_website_category(
            title="Online Store",
            description="Shop electronics and accessories",
            headings=["Products", "Deals"],
            content="Browse and buy products online.",
        )

        self.assertEqual(result, {"category": "E-commerce", "confidence": 0.94})
        response.raise_for_status.assert_called_once()
        self.assertEqual(post.call_args.kwargs["json"]["model"], "test-model")

    @patch("app.services.category_classifier.httpx.post")
    @patch.dict(os.environ, {"GROQ_API_KEY": "test-key"})
    def test_rejects_category_outside_allowed_list(self, post):
        response = Mock()
        response.json.return_value = {
            "choices": [{"message": {"content": '{"category":"Personal Data","confidence":0.9}'}}]
        }
        post.return_value = response

        self.assertIsNone(classify_website_category(title="Example"))


if __name__ == "__main__":
    unittest.main()
