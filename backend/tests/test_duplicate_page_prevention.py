import unittest
from unittest.mock import patch

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database.database import Base
from app.models.website import Website
from app.models.scraped_page import ScrapedPage
from app.models.website_image import WebsiteImage
from app.models.review import Review
from app.services.ingestion import (
    _canonicalize_page_url,
    ingest_website,
)


class DuplicatePagePreventionTests(unittest.TestCase):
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

    def page_result(self, url, title, links=None):
        return {
            "url": url,
            "title": title,
            "description": None,
            "headings": [title],
            "content": f"{title} useful page content " * 8,
            "images": [],
            "reviews": [],
            "internal_links": links or [],
            "products": [],
            "product_details": [],
            "access_method": "httpx",
            "products_scraped": 0,
            "products_failed": 0,
        }

    def test_canonicalizes_common_default_document_aliases(self):
        cases = [
            (
                "https://EXAMPLE.test",
                "https://example.test/",
            ),
            (
                "https://example.test/index.html",
                "https://example.test/",
            ),
            (
                "https://example.test/index.htm",
                "https://example.test/",
            ),
            (
                "https://example.test/docs/index.html",
                "https://example.test/docs",
            ),
            (
                "https://example.test/docs/",
                "https://example.test/docs",
            ),
            (
                "https://example.test/index.php?view=full",
                "https://example.test/?view=full",
            ),
        ]

        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(_canonicalize_page_url(source), expected)

    def test_ingestion_removes_legacy_index_alias_and_preserves_related_records(self):
        canonical_page = ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/",
            title="Home",
            content="Old homepage content",
            content_hash="old-home-hash",
        )
        alias_page = ScrapedPage(
            website_id=self.website.id,
            page_url="https://example.test/index.html",
            title="Home",
            content="Old homepage content",
            content_hash="old-home-hash",
        )
        self.db.add_all([canonical_page, alias_page])
        self.db.commit()
        self.db.refresh(canonical_page)
        self.db.refresh(alias_page)

        image = WebsiteImage(
            website_id=self.website.id,
            page_id=alias_page.id,
            image_url="https://example.test/home.jpg",
            alt_text="Homepage",
        )
        review = Review(
            website_id=self.website.id,
            page_id=alias_page.id,
            reviewer_name="A reviewer",
            review_text="The homepage was useful.",
            source_url="https://example.test/index.html",
        )
        self.db.add_all([image, review])
        self.db.commit()

        root = self.page_result(self.website.url, "Home")

        with patch(
            "app.services.ingestion.access_website",
            return_value=root,
        ):
            response = ingest_website(self.website.id, self.db)

        saved_pages = self.db.query(ScrapedPage).filter(
            ScrapedPage.website_id == self.website.id
        ).all()
        saved_image = self.db.query(WebsiteImage).one()
        saved_review = self.db.query(Review).one()

        self.assertEqual(len(saved_pages), 1)
        self.assertEqual(saved_pages[0].page_url, "https://example.test/")
        self.assertEqual(response["duplicate_pages_removed"], 1)
        self.assertEqual(saved_image.page_id, saved_pages[0].id)
        self.assertEqual(saved_review.page_id, saved_pages[0].id)

    def test_crawler_does_not_fetch_root_index_alias_or_duplicate_slash_urls(self):
        root_url = self.website.url
        about_url = "https://example.test/about"
        root = self.page_result(
            root_url,
            "Home",
            [
                "https://example.test/index.html",
                "https://example.test/about/",
                "https://example.test/about",
            ],
        )
        about = self.page_result(about_url, "About")

        with patch(
            "app.services.ingestion.access_website",
            side_effect=[root, about],
        ) as access_mock:
            response = ingest_website(self.website.id, self.db)

        saved_pages = self.db.query(ScrapedPage).all()
        saved_urls = {page.page_url for page in saved_pages}

        self.assertEqual(access_mock.call_count, 2)
        self.assertEqual(response["pages_crawled"], 2)
        self.assertEqual(response["internal_links_discovered"], 1)
        self.assertEqual(len(saved_pages), 2)
        self.assertEqual(
            saved_urls,
            {
                "https://example.test/",
                "https://example.test/about",
            },
        )
        self.assertNotIn("https://example.test/index.html", saved_urls)


if __name__ == "__main__":
    unittest.main()
