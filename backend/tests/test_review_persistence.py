import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.models.website import Website
from app.models.review import Review
from app.models.scraped_page import ScrapedPage
from app.models.website_image import WebsiteImage
from app.services.ingestion import ingest_website


class ReviewPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
        )
        self.db = self.Session()
        self.website = Website(
            url="https://example.test/reviews",
            domain="example.test",
            status="pending",
        )
        self.db.add(self.website)
        self.db.commit()
        self.db.refresh(self.website)

    def tearDown(self):
        self.db.close()
        Base.metadata.drop_all(bind=self.engine)
        self.engine.dispose()

    def test_ingestion_persists_page_reviews(self):
        scrape_result = {
            "url": self.website.url,
            "title": "Example Reviews",
            "description": "Example description",
            "headings": ["Reviews"],
            "content": "Useful review page content " * 5,
            "images": [],
            "products": [],
            "product_details": [],
            "reviews": [
                {
                    "reviewer_name": "A reviewer",
                    "rating": "4.5",
                    "review_text": "The course was well maintained.",
                    "review_date": "2026-11-20",
                    "source_url": self.website.url,
                }
            ],
            "access_method": "httpx",
            "products_scraped": 0,
            "products_failed": 0,
        }

        with patch(
            "app.services.ingestion.access_website",
            return_value=scrape_result,
        ):
            response = ingest_website(self.website.id, self.db)

        saved = self.db.query(Review).filter(
            Review.website_id == self.website.id
        ).all()

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].reviewer_name, "A reviewer")
        self.assertEqual(saved[0].rating, 4.5)
        self.assertEqual(saved[0].review_text, "The course was well maintained.")
        self.assertEqual(response["reviews_found"], 1)
        self.assertEqual(response["page_reviews_found"], 1)
        self.assertEqual(response["product_reviews_found"], 0)
        self.assertEqual(response["reviews_saved"], 1)
        self.assertEqual(saved[0].page_id, self.db.query(Review).first().page_id)

    def test_reingestion_updates_matching_review_without_duplicate(self):
        initial_result = {
            "url": self.website.url,
            "title": "Example Reviews",
            "description": None,
            "headings": [],
            "content": "Some useful content " * 5,
            "images": [],
            "products": [],
            "product_details": [],
            "reviews": [
                {
                    "reviewer_name": "A reviewer",
                    "rating": 4,
                    "review_text": "The course was well maintained.",
                    "review_date": "2026-11-20",
                    "source_url": self.website.url,
                }
            ],
            "access_method": "httpx",
        }
        updated_result = {
            **initial_result,
            "reviews": [
                {
                    "reviewer_name": "A reviewer",
                    "rating": 5,
                    "review_text": "The course was well maintained.",
                    "review_date": "2026-11-21",
                    "source_url": self.website.url,
                },
                {
                    "reviewer_name": "Another reviewer",
                    "rating": 4,
                    "review_text": "Friendly staff.",
                    "review_date": "2026-11-22",
                    "source_url": self.website.url,
                },
            ],
        }

        with patch(
            "app.services.ingestion.access_website",
            side_effect=[initial_result, updated_result],
        ):
            ingest_website(self.website.id, self.db)
            second_response = ingest_website(self.website.id, self.db)

        saved = self.db.query(Review).filter(
            Review.website_id == self.website.id
        ).all()

        self.assertEqual(len(saved), 2)
        first_review = next(
            item for item in saved if item.reviewer_name == "A reviewer"
        )
        self.assertEqual(first_review.rating, 5.0)
        self.assertEqual(second_response["reviews_found"], 2)
        self.assertEqual(second_response["reviews_saved"], 2)

    def test_ingestion_persists_product_detail_reviews(self):
        product_url = "https://example.test/products/item-1"
        scrape_result = {
            "url": self.website.url,
            "title": "Example Store",
            "description": "Example description",
            "headings": ["Products"],
            "content": "Useful product listing content " * 5,
            "images": [],
            "products": [{"name": "Example item", "url": product_url}],
            "product_details": [
                {
                    "url": product_url,
                    "title": "Example item | Example Store",
                    "main_heading": "Example item",
                    "description": "A useful product description.",
                    "headings": ["Example item", "Specifications"],
                    "content": "Example item\\nA useful product description.\\nWeight: 2 kg\\nUseful product detail content.",
                    "internal_links": ["https://example.test/products/item-1/specifications"],
                    "images": [
                        {
                            "image_url": "https://example.test/images/item-1.jpg",
                            "alt_text": "Example item front view",
                            "caption": "Front view",
                        }
                    ],
                    "product_metadata": {
                        "name": "Example item",
                        "product_url": product_url,
                        "description": "A useful product description.",
                        "images": ["https://example.test/images/item-1.jpg"],
                    },
                    "reviews": [
                        {
                            "reviewer_name": "Product reviewer",
                            "rating": 5,
                            "review_text": "This product works very well.",
                            "review_date": "2026-11-24",
                            "source_url": product_url,
                        }
                    ],
                }
            ],
            "reviews": [],
            "access_method": "httpx",
            "products_scraped": 1,
            "products_failed": 0,
        }

        with patch(
            "app.services.ingestion.access_website",
            return_value=scrape_result,
        ):
            response = ingest_website(self.website.id, self.db)

        saved = self.db.query(Review).filter(
            Review.website_id == self.website.id
        ).all()

        self.assertEqual(len(saved), 1)
        self.assertEqual(saved[0].reviewer_name, "Product reviewer")
        self.assertEqual(saved[0].review_text, "This product works very well.")
        self.assertEqual(saved[0].source_url, product_url)
        self.assertIsNone(saved[0].page_id)

        detail_page = self.db.query(ScrapedPage).filter(
            ScrapedPage.website_id == self.website.id,
            ScrapedPage.page_url == product_url,
        ).first()
        self.assertIsNotNone(detail_page)
        self.assertIn("Weight: 2 kg", detail_page.content)
        self.assertIn("Specifications", detail_page.headings)

        saved_images = self.db.query(WebsiteImage).filter(
            WebsiteImage.page_id == detail_page.id
        ).all()
        self.assertEqual(len(saved_images), 1)
        self.assertEqual(saved_images[0].alt_text, "Example item front view")
        self.assertEqual(response["product_detail_pages_saved"], 1)
        self.assertEqual(response["page_reviews_found"], 0)
        self.assertEqual(response["product_reviews_found"], 1)
        self.assertEqual(response["reviews_saved"], 1)

    def test_reviews_without_text_are_ignored(self):
        scrape_result = {
            "url": self.website.url,
            "title": "Example Reviews",
            "description": None,
            "headings": [],
            "content": "Some useful content " * 5,
            "images": [],
            "products": [],
            "product_details": [],
            "reviews": [
                {"reviewer_name": "No text", "rating": 5, "review_text": "  "}
            ],
            "access_method": "httpx",
        }

        with patch(
            "app.services.ingestion.access_website",
            return_value=scrape_result,
        ):
            response = ingest_website(self.website.id, self.db)

        self.assertEqual(response["reviews_found"], 1)
        self.assertEqual(response["reviews_saved"], 0)
        self.assertEqual(self.db.query(Review).count(), 0)


if __name__ == "__main__":
    unittest.main()