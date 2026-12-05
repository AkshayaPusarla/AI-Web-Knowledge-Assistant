import hashlib
import json
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app.models.website import Website
from app.models.scraped_page import ScrapedPage
from app.models.website_image import WebsiteImage
from app.models.product import Product
from app.models.review import Review
from app.services.access_manager import access_website, WebsiteAccessError


def _parse_review_date(value):
    """Convert supported ISO date strings into datetimes without failing ingestion."""
    if not value:
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    if not isinstance(value, str):
        return None

    normalised = value.strip()
    if not normalised:
        return None
    if normalised.endswith("Z"):
        normalised = normalised[:-1] + "+00:00"

    try:
        return datetime.fromisoformat(normalised)
    except ValueError:
        try:
            return datetime.combine(date.fromisoformat(normalised), datetime.min.time())
        except ValueError:
            return None


def _parse_review_rating(value):
    """Return a numeric rating when possible; preserve missing/invalid values as None."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _save_reviews(
    website_id: int,
    page_id: int,
    reviews: list,
    default_source_url: str,
    db: Session,
) -> int:
    """
    Insert new reviews and update matching reviews during re-ingestion.

    A review is matched using its website, source URL, reviewer and exact text.
    The model currently has no database-level unique constraint for this key,
    so this query-based upsert prevents duplicates during normal sequential
    ingestion runs without requiring a destructive SQLite schema migration.
    """
    processed_count = 0

    for item in reviews:
        if not isinstance(item, dict):
            continue

        review_text = item.get("review_text")
        if not isinstance(review_text, str) or not review_text.strip():
            continue

        source_url = (
            item.get("source_url")
            or item.get("url")
            or default_source_url
        )
        reviewer_name = item.get("reviewer_name")
        reviewer_name = str(reviewer_name).strip() if reviewer_name is not None else None
        if reviewer_name == "":
            reviewer_name = None

        # Product-detail reviews retain their exact source URL. The current
        # Review model has no product_id column, so do not incorrectly attach
        # those records to the category page that initiated the crawl.
        review_page_id = page_id if source_url == default_source_url else None

        review = db.query(Review).filter(
            Review.website_id == website_id,
            Review.source_url == source_url,
            Review.reviewer_name == reviewer_name,
            Review.review_text == review_text.strip(),
        ).first()

        if review is None:
            review = Review(
                website_id=website_id,
                page_id=review_page_id,
                source_url=source_url,
                reviewer_name=reviewer_name,
                review_text=review_text.strip(),
            )
            db.add(review)

        review.page_id = review_page_id
        review.rating = _parse_review_rating(item.get("rating"))
        review.review_date = _parse_review_date(item.get("review_date"))
        processed_count += 1

    return processed_count


def _save_products(website_id: int, product_details: list, db: Session) -> int:
    """
    Insert or update successfully scraped product details.

    Products that contain a scrape_error are skipped. The unique combination
    of website_id and product_url prevents duplicate records on re-ingestion.
    """
    saved_count = 0

    for item in product_details:
        if not isinstance(item, dict) or item.get("scrape_error"):
            continue

        metadata = item.get("product_metadata") or {}

        product_url = (
            item.get("url")
            or metadata.get("product_url")
            or item.get("product_url")
        )
        title = (
            metadata.get("name")
            or item.get("main_heading")
            or item.get("name")
        )

        if not product_url or not title:
            continue

        image_urls = metadata.get("images") or []
        image_url = image_urls[0] if image_urls else None

        price = metadata.get("price")
        availability = metadata.get("availability")
        rating = metadata.get("rating_value")

        product = db.query(Product).filter(
            Product.website_id == website_id,
            Product.product_url == product_url
        ).first()

        if product is None:
            product = Product(
                website_id=website_id,
                product_url=product_url
            )
            db.add(product)

        product.title = str(title)
        product.price = str(price) if price is not None else None
        product.availability = (
            str(availability) if availability is not None else None
        )
        product.rating = str(rating) if rating is not None else None
        product.description = (
            metadata.get("description")
            or item.get("description")
        )
        product.upc = (
            str(metadata.get("sku")) if metadata.get("sku") is not None else None
        )
        product.image_url = image_url
        product.scraped_at = datetime.now(timezone.utc)

        saved_count += 1

    return saved_count


def ingest_website(website_id: int, db: Session):
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise ValueError("Website not found")

    try:
        # 1. Retrieve the website through HTTPX first, with Selenium fallback.
        result = access_website(
            url=website.url,
            website_id=website_id,
            db=db
        )

        # 2. Generate a hash of the extracted content.
        content = result.get("content") or ""
        content_hash = hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

        # 3. Check whether this page already exists.
        page = db.query(ScrapedPage).filter(
            ScrapedPage.website_id == website_id,
            ScrapedPage.page_url == website.url
        ).first()

        if page:
            page.title = result.get("title")
            page.meta_description = result.get("description")
            page.headings = json.dumps(result.get("headings", []))
            page.content = content
            page.content_hash = content_hash
            page.scraped_at = datetime.now(timezone.utc)

            # Remove old images before saving the latest ones.
            db.query(WebsiteImage).filter(
                WebsiteImage.page_id == page.id
            ).delete()

        else:
            page = ScrapedPage(
                website_id=website_id,
                page_url=website.url,
                title=result.get("title"),
                meta_description=result.get("description"),
                headings=json.dumps(result.get("headings", [])),
                content=content,
                content_hash=content_hash
            )

            db.add(page)
            db.flush()

        # 4. Save extracted images.
        images = result.get("images", [])
        for image in images:
            db.add(
                WebsiteImage(
                    website_id=website_id,
                    page_id=page.id,
                    image_url=image["image_url"],
                    alt_text=image.get("alt_text"),
                    caption=image.get("caption")
                )
            )

        # 5. Save successfully extracted product details.
        product_details = result.get("product_details", [])
        products_saved = _save_products(
            website_id=website_id,
            product_details=product_details,
            db=db
        )

        # 6. Save reviews found on the ingested page and successful product pages.
        page_reviews = list(result.get("reviews") or [])
        product_reviews = []
        for product_detail in product_details:
            if (
                isinstance(product_detail, dict)
                and not product_detail.get("scrape_error")
            ):
                product_reviews.extend(product_detail.get("reviews") or [])

        reviews_to_save = page_reviews + product_reviews
        reviews_saved = _save_reviews(
            website_id=website_id,
            page_id=page.id,
            reviews=reviews_to_save,
            default_source_url=website.url,
            db=db,
        )

        # 7. Update website status and metadata.
        website.title = result.get("title")
        website.content_hash = content_hash
        website.status = "completed"
        website.last_scraped_at = datetime.now(timezone.utc)

        db.commit()

        return {
            "message": "Website ingestion completed successfully",
            "website_id": website_id,
            "title": result.get("title"),
            "images_saved": len(images),
            "products_saved": products_saved,
            "reviews_found": len(reviews_to_save),
            "page_reviews_found": len(page_reviews),
            "product_reviews_found": len(product_reviews),
            "reviews_saved": reviews_saved,
            "access_method": result.get("access_method"),
            "products_found": len(result.get("products", [])),
            "internal_links_discovered": len(result.get("internal_links", [])),
            "products_scraped": result.get("products_scraped", 0),
            "products_failed": result.get("products_failed", 0)
        }

    except Exception as error:
        db.rollback()

        # Re-fetch the website after rollback so its status can be updated.
        website = db.query(Website).filter(
            Website.id == website_id
        ).first()

        if website:
            website.status = "failed"
            db.commit()

        # Preserve expected access failures so the API can return the
        # appropriate HTTP status (for example, 429 instead of 500).
        if isinstance(error, WebsiteAccessError):
            raise

        raise Exception(f"Ingestion failed: {str(error)}") from error
