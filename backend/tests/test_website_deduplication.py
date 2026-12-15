import unittest

import app.models
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.website_routes import router
from app.database.database import Base, get_db
from app.models.conversation import Conversation
from app.models.scraped_page import ScrapedPage
from app.models.website import Website


class WebsiteDeduplicationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.SessionLocal = sessionmaker(
            autocommit=False,
            autoflush=False,
            bind=self.engine,
        )
        Base.metadata.create_all(bind=self.engine)

        def override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        self.app = FastAPI()
        self.app.include_router(router)
        self.app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(self.app)

    def tearDown(self):
        self.client.close()
        self.app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_merges_www_duplicate_and_preserves_pages_and_chat_references(self):
        db = self.SessionLocal()
        keeper = Website(
            url="https://www.bestbuy.com/",
            domain="www.bestbuy.com",
            status="failed",
        )
        duplicate = Website(
            url="https://bestbuy.com/",
            domain="bestbuy.com",
            status="completed",
        )
        db.add_all([keeper, duplicate])
        db.commit()
        db.refresh(keeper)
        db.refresh(duplicate)

        page = ScrapedPage(
            website_id=duplicate.id,
            page_url="https://bestbuy.com/about",
            title="About Best Buy",
            content="Company information and customer services.",
        )
        conversation = Conversation(
            id="test-conversation",
            chat_type="comparison",
            website_ids=[keeper.id, duplicate.id],
        )
        db.add_all([page, conversation])
        db.commit()
        keeper_id = keeper.id
        duplicate_id = duplicate.id
        db.close()

        response = self.client.post("/websites/deduplicate")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["groups_merged"], 1)

        db = self.SessionLocal()
        try:
            websites = db.query(Website).all()
            saved_pages = db.query(ScrapedPage).filter(
                ScrapedPage.website_id == keeper_id
            ).all()
            saved_conversation = db.query(Conversation).filter(
                Conversation.id == "test-conversation"
            ).one()

            self.assertEqual(len(websites), 1)
            self.assertEqual(websites[0].id, keeper_id)
            self.assertEqual(websites[0].status, "completed")
            self.assertEqual(len(saved_pages), 1)
            self.assertEqual(saved_pages[0].title, "About Best Buy")
            self.assertEqual(saved_conversation.website_ids, [keeper_id])
            self.assertIn(duplicate_id, response.json()["merged_groups"][0]["removed_website_ids"])
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
