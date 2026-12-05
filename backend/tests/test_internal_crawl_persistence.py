import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.models.website import Website
from app.models.scraped_page import ScrapedPage
from app.models.website_image import WebsiteImage
from app.services.access_manager import WebsiteAccessError
from app.services.ingestion import ingest_website


class InternalCrawlPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        self.website = Website(
            url="https://example.test/",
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

    def page_result(self, url, title, links=None, images=None):
        return {
            "url": url,
            "title": title,
            "description": f"{title} description",
            "headings": [title],
            "content": f"{title} useful page content " * 8,
            "images": images or [],
            "reviews": [],
            "internal_links": links or [],
            "products": [],
            "product_details": [],
            "access_method": "httpx",
            "products_scraped": 0,
            "products_failed": 0,
        }

    def test_crawls_child_and_grandchild_and_persists_each_page(self):
        root_url = self.website.url
        child_url = "https://example.test/about"
        grandchild_url = "https://example.test/about/team"

        root = self.page_result(root_url, "Home", [child_url])
        child = self.page_result(
            child_url,
            "About",
            [grandchild_url],
            [{"image_url": "https://example.test/about.jpg", "alt_text": "About"}],
        )
        grandchild = self.page_result(grandchild_url, "Team")

        with patch(
            "app.services.ingestion.access_website",
            side_effect=[root, child, grandchild],
        ) as access_mock:
            response = ingest_website(self.website.id, self.db)

        saved_pages = self.db.query(ScrapedPage).order_by(ScrapedPage.page_url).all()
        saved_images = self.db.query(WebsiteImage).all()

        self.assertEqual(response["pages_crawled"], 3)
        self.assertEqual(response["pages_failed"], 0)
        self.assertEqual(len(saved_pages), 3)
        self.assertEqual(
            {page.page_url for page in saved_pages},
            {root_url, child_url, grandchild_url},
        )
        self.assertEqual(len(saved_images), 1)
        self.assertEqual(saved_images[0].page_id, next(
            page.id for page in saved_pages if page.page_url == child_url
        ))
        self.assertEqual(access_mock.call_count, 3)
        self.assertTrue(
            all(call.kwargs.get("crawl_products") is False for call in access_mock.call_args_list[1:])
        )

    def test_blocked_child_does_not_stop_other_internal_links(self):
        child_a = "https://example.test/private"
        child_b = "https://example.test/contact"
        root = self.page_result(self.website.url, "Home", [child_a, child_b])
        contact = self.page_result(child_b, "Contact")

        with patch(
            "app.services.ingestion.access_website",
            side_effect=[
                root,
                WebsiteAccessError("HTTP 403 blocked", "blocked", status_code=403),
                contact,
            ],
        ):
            response = ingest_website(self.website.id, self.db)

        saved_urls = {
            page.page_url
            for page in self.db.query(ScrapedPage).all()
        }

        self.assertEqual(response["pages_crawled"], 2)
        self.assertEqual(response["pages_failed"], 1)
        self.assertIn(self.website.url, saved_urls)
        self.assertIn(child_b, saved_urls)
        self.assertNotIn(child_a, saved_urls)

    def test_crawl_respects_maximum_page_count(self):
        child_urls = [
            "https://example.test/a",
            "https://example.test/b",
            "https://example.test/c",
        ]
        root = self.page_result(self.website.url, "Home", child_urls)
        first_child = self.page_result(child_urls[0], "A")

        with patch("app.services.ingestion.MAX_CRAWL_PAGES", 2):
            with patch(
                "app.services.ingestion.access_website",
                side_effect=[root, first_child],
            ) as access_mock:
                response = ingest_website(self.website.id, self.db)

        self.assertEqual(response["pages_crawled"], 2)
        self.assertEqual(access_mock.call_count, 2)
        self.assertEqual(self.db.query(ScrapedPage).count(), 2)


    def test_product_detail_links_are_added_to_bounded_internal_crawl(self):
        product_url = "https://example.test/products/item-1"
        specs_url = "https://example.test/products/item-1/specifications"
        root = self.page_result(self.website.url, "Home")
        root["products"] = [{"name": "Example item", "url": product_url}]
        root["product_details"] = [
            {
                "name": "Example item",
                "url": product_url,
                "title": "Example item",
                "main_heading": "Example item",
                "description": "A useful product.",
                "content": "Example item specifications and product information " * 5,
                "headings": ["Example item", "Specifications"],
                "images": [],
                "reviews": [],
                "internal_links": [specs_url],
                "product_metadata": {
                    "name": "Example item",
                    "product_url": product_url,
                    "description": "A useful product.",
                },
            }
        ]
        specifications = self.page_result(specs_url, "Product specifications")

        with patch(
            "app.services.ingestion.access_website",
            side_effect=[root, specifications],
        ) as access_mock:
            response = ingest_website(self.website.id, self.db)

        saved_urls = {
            page.page_url for page in self.db.query(ScrapedPage).all()
        }
        self.assertIn(self.website.url, saved_urls)
        self.assertIn(specs_url, saved_urls)
        self.assertEqual(access_mock.call_count, 2)
        self.assertEqual(response["internal_links_discovered"], 1)

if __name__ == "__main__":
    unittest.main()