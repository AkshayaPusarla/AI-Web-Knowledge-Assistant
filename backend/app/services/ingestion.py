import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.website import Website
from app.models.scraped_page import ScrapedPage
from app.models.website_image import WebsiteImage
from app.models.product import Product
from app.services.access_manager import access_website
from app.services.category_classifier import classify_website_category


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


def ingest_website(website_id: int, db: Session, progress_callback=None):
    def emit(event_type, message, details=None):
        if progress_callback:
            try:
                progress_callback(event_type, message, details or {})
            except Exception:
                # Progress reporting must never break a valid ingestion.
                pass

    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise ValueError("Website not found")

    try:
        emit("access_check", "Checking robots.txt and website accessibility.")
        # 1. Retrieve the website through HTTPX first, with Selenium fallback.
        result = access_website(
            url=website.url,
            website_id=website_id,
            db=db,
            progress_callback=progress_callback
        )
        emit("extracted", "Website content extracted.", {
            "title": result.get("title"),
            "headings": (result.get("headings") or [])[:20],
            "images_found": len(result.get("images") or []),
            "products_found": len(result.get("products") or []),
            "reviews_found": len(result.get("reviews") or []),
            "access_method": result.get("access_method"),
        })

        # 2. Generate a hash of the extracted content.
        content = result.get("content") or ""
        content_hash = hashlib.sha256(
            content.encode("utf-8")
        ).hexdigest()

        category_result = classify_website_category(
            title=result.get("title"),
            description=result.get("description"),
            headings=result.get("headings"),
            content=content,
        )
        if category_result:
            website.category = category_result["category"]
            website.category_confidence = category_result["confidence"]
            emit("category_detected", "AI identified the website category.", category_result)
        else:
            emit(
                "category_unavailable",
                "AI category detection was unavailable; ingestion will continue.",
                {"hint": "Configure GROQ_API_KEY and GROQ_MODEL to enable classification."},
            )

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

        emit("persisting", "Saving extracted pages, images and product details.", {
            "images": len(images), "products_saved": products_saved
        })

        # 6. Update website status and metadata.
        website.title = result.get("title")
        website.content_hash = content_hash
        website.status = "completed"
        website.last_scraped_at = datetime.now(timezone.utc)

        db.commit()
        emit("saved", "Extracted website data was saved successfully.", {
            "images_saved": len(images),
            "products_saved": products_saved,
            "category": website.category,
        })

        return {
            "message": "Website ingestion completed successfully",
            "website_id": website_id,
            "title": result.get("title"),
            "category": website.category,
            "category_confidence": website.category_confidence,
            "images_saved": len(images),
            "products_saved": products_saved,
            "access_method": result.get("access_method"),
            "products_found": len(result.get("products", [])),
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

        raise Exception(f"Ingestion failed: {str(error)}") from error