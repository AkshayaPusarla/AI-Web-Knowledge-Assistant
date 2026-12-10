import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi import BackgroundTasks

from app.services.access_manager import WebsiteAccessError, access_website
from app.api.website_routes import ingest_website_endpoint
from app.models.website import Website
from app.models.ingestion_job import IngestionJob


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

    def test_ingestion_endpoint_queues_background_job(self):
        website = SimpleNamespace(id=10, status="pending")
        query_results = {
            Website: website,
            IngestionJob: None,
        }
        db = MagicMock()
        db.query.side_effect = lambda model: _FakeQuery(query_results[model])
        created_jobs = []

        def add_job(job):
            job.id = 42
            created_jobs.append(job)

        db.add.side_effect = add_job
        background_tasks = BackgroundTasks()

        response = ingest_website_endpoint(
            website_id=10,
            background_tasks=background_tasks,
            db=db,
        )

        self.assertEqual(response["website_id"], 10)
        self.assertEqual(response["job_id"], 42)
        self.assertEqual(response["status"], "pending")
        self.assertEqual(website.status, "pending")
        self.assertEqual(len(created_jobs), 1)
        self.assertIsInstance(created_jobs[0], IngestionJob)
        self.assertEqual(len(background_tasks.tasks), 1)
        self.assertEqual(background_tasks.tasks[0].args, (42, 10))


class _FakeQuery:
    def __init__(self, result):
        self.result = result

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def first(self):
        return self.result


if __name__ == "__main__":
    unittest.main()
