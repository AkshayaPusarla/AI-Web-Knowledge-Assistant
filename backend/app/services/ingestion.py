import hashlib
import json
from datetime import date, datetime, timezone
from urllib.parse import urlparse, urlunparse

from sqlalchemy.orm import Session

from app.models.website import Website
from app.models.scraped_page import ScrapedPage
from app.models.website_image import WebsiteImage
from app.models.product import Product
from app.models.review import Review
from app.services.access_manager import access_website, WebsiteAccessError
from app.services.category_classifier import classify_website_category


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


DEFAULT_INDEX_FILENAMES = {
    "index.html",
    "index.htm",
    "index.php",
    "default.html",
    "default.htm",
    "default.aspx",
}


def _canonicalize_page_url(url: str) -> str:
    """
    Normalize common URL aliases so one page is crawled only once.

    Examples:
    - https://example.test and https://example.test/ -> same URL
    - https://example.test/index.html -> https://example.test/
    - https://example.test/docs/index.html -> https://example.test/docs/

    Query strings are preserved because they may identify different content.
    """
    if not isinstance(url, str) or not url.strip():
        return url

    parsed = urlparse(url.strip())
    path = parsed.path or "/"
    filename = path.rsplit("/", 1)[-1].lower()

    if filename in DEFAULT_INDEX_FILENAMES:
        parent_path = path.rsplit("/", 1)[0]
        path = (parent_path.rstrip("/") + "/") if parent_path else "/"

    return urlunparse(
        parsed._replace(
            scheme=parsed.scheme.lower(),
            netloc=parsed.netloc.lower(),
            path=path,
            fragment="",
        )
    )


MAX_CRAWL_PAGES = 25  # Includes the submitted/root page; bounded to avoid unbounded crawls.
MAX_CRAWL_DEPTH = 2  # Root links are depth 1; their links are depth 2.


def _save_scraped_page(
    website_id: int,
    page_url: str,
    page_result: dict,
    db: Session,
):
    """Insert or update one scraped page and replace its previously saved images."""
    content = page_result.get("content") or ""
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

    page = db.query(ScrapedPage).filter(
        ScrapedPage.website_id == website_id,
        ScrapedPage.page_url == page_url,
    ).first()

    # Reuse an older record stored under an equivalent URL alias, such as
    # /index.html, instead of creating another row.
    if page is None:
        existing_pages = db.query(ScrapedPage).filter(
            ScrapedPage.website_id == website_id,
        ).all()
        page = next(
            (
                existing_page
                for existing_page in existing_pages
                if _canonicalize_page_url(existing_page.page_url) == page_url
            ),
            None,
        )
        if page is not None:
            page.page_url = page_url

    if page is None:
        page = ScrapedPage(
            website_id=website_id,
            page_url=page_url,
        )
        db.add(page)
        db.flush()

    page.title = page_result.get("title")
    page.meta_description = page_result.get("description")
    page.headings = json.dumps(page_result.get("headings", []))
    page.content = content
    page.content_hash = content_hash
    page.scraped_at = datetime.now(timezone.utc)

    db.query(WebsiteImage).filter(
        WebsiteImage.page_id == page.id
    ).delete()

    images = page_result.get("images") or []
    for image in images:
        image_url = image.get("image_url")
        if not image_url:
            continue
        db.add(WebsiteImage(
            website_id=website_id,
            page_id=page.id,
            image_url=image_url,
            alt_text=image.get("alt_text"),
            caption=image.get("caption"),
        ))

    return page, len([image for image in images if image.get("image_url")])


def _merge_duplicate_page_url_records(
    website_id: int,
    db: Session,
) -> int:
    """
    Consolidate legacy page rows that now resolve to the same canonical URL.

    Existing images and page-linked reviews are reassigned to the retained
    page before duplicate ScrapedPage rows are deleted.
    """
    pages = (
        db.query(ScrapedPage)
        .filter(ScrapedPage.website_id == website_id)
        .order_by(ScrapedPage.id.asc())
        .all()
    )

    pages_by_url = {}
    for page in pages:
        canonical_url = _canonicalize_page_url(page.page_url)
        pages_by_url.setdefault(canonical_url, []).append(page)

    removed_count = 0

    for canonical_url, matching_pages in pages_by_url.items():
        if len(matching_pages) < 2:
            if matching_pages[0].page_url != canonical_url:
                matching_pages[0].page_url = canonical_url
            continue

        keeper = next(
            (
                page for page in matching_pages
                if page.page_url == canonical_url
            ),
            matching_pages[0],
        )
        keeper.page_url = canonical_url

        for duplicate in matching_pages:
            if duplicate.id == keeper.id:
                continue

            db.query(WebsiteImage).filter(
                WebsiteImage.page_id == duplicate.id
            ).update(
                {WebsiteImage.page_id: keeper.id},
                synchronize_session=False,
            )
            db.query(Review).filter(
                Review.page_id == duplicate.id
            ).update(
                {Review.page_id: keeper.id},
                synchronize_session=False,
            )
            db.delete(duplicate)
            removed_count += 1

    return removed_count


def _crawl_internal_pages(
    root_result: dict,
    website_id: int,
    db: Session,
    progress_callback=None,
):
    """
    Breadth-first crawl of same-host internal links.

    Every child URL goes through access_website(), which checks robots.txt
    before making a page request. Child failures are isolated: they are
    counted and the crawler continues with other queued URLs.
    """
    from urllib.parse import urlparse

    root_url = _canonicalize_page_url(root_result.get("url") or "")
    root_host = (urlparse(root_url).hostname or "").lower()
    queue = []
    queued = set()

    for url in root_result.get("internal_links") or []:
        canonical_url = _canonicalize_page_url(url)
        link_host = (urlparse(canonical_url).hostname or "").lower()

        if (
            link_host == root_host
            and canonical_url != root_url
            and canonical_url not in queued
        ):
            queue.append((canonical_url, 1))
            queued.add(canonical_url)

    visited = {root_url}
    discovered = set(queued)
    successful_pages = []
    failed_pages = 0

    while queue and (len(successful_pages) + 1) < MAX_CRAWL_PAGES:
        page_url, depth = queue.pop(0)
        queued.discard(page_url)

        if page_url in visited:
            continue
        visited.add(page_url)

        try:
            if progress_callback:
                progress_callback("internal_page_started", "Scraping an internal page.", {"url": page_url, "depth": depth})
            page_result = access_website(
                url=page_url,
                website_id=website_id,
                db=db,
                crawl_products=False,
                progress_callback=progress_callback,
            )
            final_url = _canonicalize_page_url(
                page_result.get("url") or page_url
            )
            final_host = (urlparse(final_url).hostname or "").lower()

            # Do not persist or follow redirects that leave the submitted host.
            if final_host != root_host or final_url in visited and final_url != page_url:
                failed_pages += 1
                continue

            visited.add(final_url)
            successful_pages.append((final_url, page_result))
            if progress_callback:
                progress_callback("internal_page_extracted", "An internal page was extracted.", {
                    "url": final_url,
                    "title": page_result.get("title"),
                    "images_found": len(page_result.get("images") or []),
                    "products_found": len(page_result.get("products") or []),
                })

            if depth < MAX_CRAWL_DEPTH:
                for child_url in page_result.get("internal_links") or []:
                    canonical_child_url = _canonicalize_page_url(child_url)
                    child_host = (
                        urlparse(canonical_child_url).hostname or ""
                    ).lower()
                    if (
                        child_host == root_host
                        and canonical_child_url not in visited
                        and canonical_child_url not in queued
                    ):
                        queue.append((canonical_child_url, depth + 1))
                        queued.add(canonical_child_url)
                        discovered.add(canonical_child_url)

        except Exception:
            # access_website records access/robots failures. A child page must
            # not make an otherwise successful root ingestion fail.
            failed_pages += 1
            continue

    return successful_pages, failed_pages, len(discovered)


def ingest_website(website_id: int, db: Session, progress_callback=None):
    def emit(event_type, message, details=None):
        if progress_callback:
            try:
                progress_callback(event_type, message, details or {})
            except Exception:
                # Progress reporting must never interrupt a successful ingestion.
                pass
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise ValueError("Website not found")

    try:
        emit("access_check", "Checking robots.txt and website accessibility.", {"url": website.url})
        # The submitted URL is mandatory. If it is blocked, ingestion fails
        # clearly and no child links are attempted.
        root_result = access_website(
            url=website.url,
            website_id=website_id,
            db=db,
            progress_callback=emit,
        )
        emit("root_extracted", "The main website page was extracted.", {
            "title": root_result.get("title"),
            "headings": (root_result.get("headings") or [])[:20],
            "images_found": len(root_result.get("images") or []),
            "products_found": len(root_result.get("products") or []),
            "reviews_found": len(root_result.get("reviews") or []),
            "access_method": root_result.get("access_method"),
        })

        # Product detail pages can expose useful same-site links (specifications,
        # sizing guides, shipping/returns pages, etc.). Add those links to the
        # existing bounded crawler queue without bypassing its robots/access checks.
        crawl_seed_result = dict(root_result)
        crawl_links = list(root_result.get("internal_links") or [])
        for detail in root_result.get("product_details") or []:
            if isinstance(detail, dict) and not detail.get("scrape_error"):
                crawl_links.extend(detail.get("internal_links") or [])
        crawl_seed_result["internal_links"] = list(dict.fromkeys(crawl_links))

        emit("internal_crawl_started", "Crawling permitted same-site links.")
        child_pages, child_pages_failed, links_discovered = _crawl_internal_pages(
            root_result=crawl_seed_result,
            website_id=website_id,
            db=db,
            progress_callback=emit,
        )

        emit("internal_crawl_completed", "Internal page crawl completed.", {
            "pages_found": len(child_pages) + 1,
            "pages_failed": child_pages_failed,
            "links_discovered": links_discovered,
        })

        # The root page plus every successfully fetched child page is saved.
        root_page_url = _canonicalize_page_url(
            root_result.get("url") or website.url
        )
        pages_to_save = [(root_page_url, root_result)] + child_pages
        images_saved = 0
        page_reviews = []
        product_reviews = []
        all_product_details = []

        emit("persisting", "Saving extracted pages, images, products and reviews.", {
            "pages": len(pages_to_save),
        })
        for page_url, page_result in pages_to_save:
            emit("page_persisting", "Saving an extracted page.", {"url": page_url})
            page, page_image_count = _save_scraped_page(
                website_id=website_id,
                page_url=page_url,
                page_result=page_result,
                db=db,
            )
            images_saved += page_image_count

            # Attach page-level reviews to the ScrapedPage that produced them.
            page_review_items = list(page_result.get("reviews") or [])
            page_reviews.extend(page_review_items)
            _save_reviews(
                website_id=website_id,
                page_id=page.id,
                reviews=page_review_items,
                default_source_url=page_result.get("url") or page_url,
                db=db,
            )

            # Persist product cards discovered on category/listing pages even
            # when opening every product detail page is not possible. Detail
            # page metadata later enriches the same product URL during upsert.
            listing_products = page_result.get("products") or []
            all_product_details.extend(listing_products)

            product_details = page_result.get("product_details") or []
            all_product_details.extend(product_details)

            for product_detail in product_details:
                if (
                    isinstance(product_detail, dict)
                    and not product_detail.get("scrape_error")
                ):
                    product_reviews.extend(product_detail.get("reviews") or [])

        # Clean up equivalent URL aliases left by earlier ingestion runs.
        duplicate_pages_removed = _merge_duplicate_page_url_records(
            website_id=website_id,
            db=db,
        )

        # Persist each successfully scraped product detail page as a normal
        # ScrapedPage as well as a Product record. This makes its full text,
        # headings, metadata, and images available to website Q&A retrieval.
        product_detail_pages_saved = 0
        saved_page_urls = {page_url for page_url, _ in pages_to_save}
        for detail in all_product_details:
            if not isinstance(detail, dict) or detail.get("scrape_error"):
                continue
            detail_url = _canonicalize_page_url(
                detail.get("url") or detail.get("product_url") or ""
            )
            if not detail_url:
                continue
            _saved_page, detail_image_count = _save_scraped_page(
                website_id=website_id,
                page_url=detail_url,
                page_result=detail,
                db=db,
            )
            images_saved += detail_image_count
            if detail_url not in saved_page_urls:
                product_detail_pages_saved += 1
                saved_page_urls.add(detail_url)

        products_saved = _save_products(
            website_id=website_id,
            product_details=all_product_details,
            db=db,
        )

        # Product reviews keep their product source URL and are not attached
        # to a category/root ScrapedPage.
        product_reviews_saved = _save_reviews(
            website_id=website_id,
            page_id=None,
            reviews=product_reviews,
            default_source_url=website.url,
            db=db,
        )
        # Count page-level and product-level review upserts separately.
        page_reviews_saved = 0
        for page_url, page_result in pages_to_save:
            page = db.query(ScrapedPage).filter(
                ScrapedPage.website_id == website_id,
                ScrapedPage.page_url == page_url,
            ).first()
            if page:
                # _save_reviews above already performed the upsert; this count
                # reflects valid review records rather than raw widget entries.
                page_reviews_saved += sum(
                    1 for item in (page_result.get("reviews") or [])
                    if isinstance(item, dict)
                    and isinstance(item.get("review_text"), str)
                    and item.get("review_text", "").strip()
                )
        reviews_saved = page_reviews_saved + product_reviews_saved

        root_content = root_result.get("content") or ""
        website.title = root_result.get("title")

        # Classification is optional: if Groq is unavailable, keep the last
        # known category and never fail an otherwise successful ingestion.
        classification = classify_website_category(
            url=website.url,
            title=root_result.get("title"),
            description=root_result.get("description"),
            headings=root_result.get("headings") or [],
            content=root_content,
        )
        if classification:
            website.category = classification["category"]
            website.category_confidence = classification["confidence"]

        website.content_hash = hashlib.sha256(            root_content.encode("utf-8")
        ).hexdigest()
        website.status = "completed"
        website.last_scraped_at = datetime.now(timezone.utc)

        db.commit()
        emit("saved", "Website content and extracted records were saved.", {
            "pages": len(pages_to_save) + product_detail_pages_saved,
            "images_saved": images_saved,
            "products_saved": products_saved,
            "reviews_saved": reviews_saved,
            "category": website.category,
        })

        products_found = sum(
            len(page_result.get("products") or [])
            for _page_url, page_result in pages_to_save
        )
        products_scraped = sum(
            page_result.get("products_scraped", 0)
            for _page_url, page_result in pages_to_save
        )
        products_failed = sum(
            page_result.get("products_failed", 0)
            for _page_url, page_result in pages_to_save
        )

        return {
            "message": "Website ingestion completed successfully",
            "website_id": website_id,
            "title": root_result.get("title"),
            "pages_crawled": len(pages_to_save) + product_detail_pages_saved,
            "product_detail_pages_saved": product_detail_pages_saved,
            "pages_failed": child_pages_failed,
            "duplicate_pages_removed": duplicate_pages_removed,
            "images_saved": images_saved,
            "products_saved": products_saved,
            "reviews_found": len(page_reviews) + len(product_reviews),
            "page_reviews_found": len(page_reviews),
            "product_reviews_found": len(product_reviews),
            "reviews_saved": reviews_saved,
            "access_method": root_result.get("access_method"),
            "products_found": products_found,
            "internal_links_discovered": links_discovered,
            "products_scraped": products_scraped,
            "products_failed": products_failed,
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
        emit("failed", "Website ingestion failed.", {"reason": str(error)[:1000]})

        # Preserve expected access failures so the API can return the
        # appropriate HTTP status (for example, 429 instead of 500).
        if isinstance(error, WebsiteAccessError):
            raise

        raise Exception(f"Ingestion failed: {str(error)}") from error