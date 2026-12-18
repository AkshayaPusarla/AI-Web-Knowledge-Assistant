import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.models  # Register all SQLAlchemy models before creating the test schema.
from app.api.ingestion_event_routes import get_ingestion_events
from app.database.database import Base
from app.models.ingestion_job import IngestionJob
from app.models.website import Website
from app.services.ingestion_events import record_ingestion_event


class IngestionEventRouteTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        website = Website(url="https://example.test", domain="example.test", status="processing")
        self.db.add(website)
        self.db.commit()
        self.db.refresh(website)
        self.website = website
        job = IngestionJob(website_id=website.id, status="running")
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)
        self.job = job

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_progress_events_are_returned_in_id_order(self):
        record_ingestion_event(
            self.db, self.job.id, self.website.id,
            "started", "Website ingestion started.", {"url": self.website.url},
        )
        record_ingestion_event(
            self.db, self.job.id, self.website.id,
            "extracted", "Website content extracted.", {"title": "Example"},
        )

        result = get_ingestion_events(self.job.id, after_id=0, limit=100, db=self.db)

        self.assertEqual(result["status"], "running")
        self.assertEqual([event["event_type"] for event in result["events"]], ["started", "extracted"])
        self.assertEqual(result["events"][0]["details"]["url"], self.website.url)
        self.assertEqual(result["next_after_id"], result["events"][-1]["id"])

    def test_after_id_returns_only_newer_events(self):
        first = record_ingestion_event(
            self.db, self.job.id, self.website.id, "started", "Started.", {}
        )
        record_ingestion_event(
            self.db, self.job.id, self.website.id, "saved", "Saved.", {}
        )

        result = get_ingestion_events(self.job.id, after_id=first.id, limit=100, db=self.db)

        self.assertEqual(len(result["events"]), 1)
        self.assertEqual(result["events"][0]["event_type"], "saved")

    def test_unknown_job_is_not_found(self):
        from fastapi import HTTPException

        with self.assertRaises(HTTPException) as error:
            get_ingestion_events(99999, after_id=0, limit=100, db=self.db)
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
