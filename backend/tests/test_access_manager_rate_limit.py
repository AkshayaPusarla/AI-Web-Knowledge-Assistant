import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.services.access_manager import WebsiteAccessError, access_website
from app.api.website_routes import ingest_website_endpoint


class FakeDatabase:
    def __init__(self):
        self.logs = []

    def add(self, item):
        self.logs.append(item)

    def commit(self):
        pass


class RateLimitHandlingTests(unittest.TestCase):
    def test_http_429_is_logged_and_not_sent_to_selenium(self):
        db = FakeDatabase()
        response = SimpleNamespace(
            status_code=429,
            url="https://shop.example.test/products/item",
        )

        with patch(
            "app.services.access_manager._check_robots_permission"
        ), patch(
            "app.services.access_manager._get_httpx_response_with_retries",
            return_value=response,
        ), patch(
            "app.services.access_manager.scrape_website"
        ) as selenium_scraper:
            with self.assertRaises(WebsiteAccessError) as context:
                access_website(
                    "https://shop.example.test/products/item",
                    website_id=10,
                    db=db,
                )

        error = context.exception
        self.assertEqual(error.access_status, "rate_limited")
        self.assertEqual(error.status_code, 429)
        self.assertEqual(len(db.logs), 1)
        self.assertEqual(db.logs[0].access_status, "blocked")
        self.assertEqual(db.logs[0].status_code, 429)
        selenium_scraper.assert_not_called()

    def test_ingestion_endpoint_returns_http_429_not_500(self):
        error = WebsiteAccessError(
            "HTTP 429: access denied or rate limited.",
            "rate_limited",
            status_code=429,
        )

        with patch(
            "app.api.website_routes.ingest_website",
            side_effect=error,
        ):
            with self.assertRaises(HTTPException) as context:
                ingest_website_endpoint(website_id=10, db=None)

        self.assertEqual(context.exception.status_code, 429)
        self.assertIn("HTTP 429", context.exception.detail)


if __name__ == "__main__":
    unittest.main()
