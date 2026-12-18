from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from urllib.parse import urlparse

import httpx

from app.database.database import get_db, SessionLocal
from app.models.website import Website
from app.models.conversation import Conversation
from app.models.ingestion_job import IngestionJob
from app.models.review import Review
from app.schemas.website_schema import WebsiteCreate, WebsiteResponse
from app.schemas.review_schema import ReviewListResponse

from app.services.ingestion import ingest_website
from app.services.access_manager import WebsiteAccessError
from app.services.ingestion_events import make_progress_callback, record_ingestion_event

from app.models.website_access_log import WebsiteAccessLog
from app.models.scraped_page import ScrapedPage
from app.services.category_classifier import classify_website_category
import json
from app.models.website_image import WebsiteImage
from app.models.product import Product


router = APIRouter(
    prefix="/websites",
    tags=["Website Management"]
)



def _normalised_website_host(value: str | None) -> str:
    parsed = urlparse(value or "")
    host = (parsed.hostname or "").lower().removeprefix("www.")

    # Each locally hosted golf demo is an independent knowledge source even
    # though the demo sites share the same FastAPI host and port.
    path_parts = [part for part in parsed.path.split("/") if part]
    if len(path_parts) >= 2 and path_parts[0] == "demo-golf":
        return f"{host}/demo-golf/{path_parts[1]}"

    return host


@router.get("/duplicates")
def list_duplicate_websites(db: Session = Depends(get_db)):
    """Preview website records sharing the same normalized hostname."""
    websites = db.query(Website).order_by(Website.id.asc()).all()
    groups = {}
    for website in websites:
        host = _normalised_website_host(website.url) or _normalised_website_host(website.domain)
        if host:
            groups.setdefault(host, []).append(website)
    return [
        {
            "domain": host,
            "records": [
                {
                    "id": item.id,
                    "url": item.url,
                    "status": item.status,
                    "created_at": item.created_at,
                }
                for item in records
            ],
            "keep_website_id": records[0].id,
            "duplicate_ids": [item.id for item in records[1:]],
        }
        for host, records in groups.items()
        if len(records) > 1
    ]


@router.post("/deduplicate")
def deduplicate_websites(db: Session = Depends(get_db)):
    """
    Merge website records that belong to the same hostname.
    The oldest website row is retained and all dependent data is preserved.
    """
    websites = db.query(Website).order_by(Website.id.asc()).all()
    groups = {}
    for website in websites:
        host = _normalised_website_host(website.url) or _normalised_website_host(website.domain)
        if host:
            groups.setdefault(host, []).append(website)

    merged = []
    website_id_map = {}
    try:
        for host, records in groups.items():
            if len(records) < 2:
                continue

            keeper = records[0]
            duplicate_ids = [item.id for item in records[1:]]
            for duplicate in records[1:]:
                website_id_map[duplicate.id] = keeper.id
                # Keep the best available ingestion state and latest scrape timestamp.
                if duplicate.status == "completed" and keeper.status != "completed":
                    keeper.status = "completed"
                if duplicate.last_scraped_at and (
                    not keeper.last_scraped_at or duplicate.last_scraped_at > keeper.last_scraped_at
                ):
                    keeper.last_scraped_at = duplicate.last_scraped_at
                if not keeper.title and duplicate.title:
                    keeper.title = duplicate.title
                if not keeper.category and duplicate.category:
                    keeper.category = duplicate.category
                # Merge pages first so image/review page references can be retained.
                duplicate_pages = db.query(ScrapedPage).filter(
                    ScrapedPage.website_id == duplicate.id
                ).all()
                for old_page in duplicate_pages:
                    kept_page = db.query(ScrapedPage).filter(
                        ScrapedPage.website_id == keeper.id,
                        ScrapedPage.page_url == old_page.page_url,
                    ).first()
                    if kept_page:
                        db.query(WebsiteImage).filter(
                            WebsiteImage.page_id == old_page.id
                        ).update({"page_id": kept_page.id, "website_id": keeper.id}, synchronize_session=False)
                        db.query(Review).filter(
                            Review.page_id == old_page.id
                        ).update({"page_id": kept_page.id, "website_id": keeper.id}, synchronize_session=False)
                        db.delete(old_page)
                    else:
                        old_page.website_id = keeper.id

                # Preserve product records while respecting the website/product URL unique key.
                for product in db.query(Product).filter(Product.website_id == duplicate.id).all():
                    existing_product = db.query(Product).filter(
                        Product.website_id == keeper.id,
                        Product.product_url == product.product_url,
                    ).first()
                    if existing_product:
                        for field in ("title", "price", "availability", "rating", "description", "upc", "image_url"):
                            if not getattr(existing_product, field) and getattr(product, field):
                                setattr(existing_product, field, getattr(product, field))
                        db.delete(product)
                    else:
                        product.website_id = keeper.id

                db.query(Review).filter(Review.website_id == duplicate.id).update(
                    {"website_id": keeper.id}, synchronize_session=False
                )
                db.query(WebsiteImage).filter(WebsiteImage.website_id == duplicate.id).update(
                    {"website_id": keeper.id}, synchronize_session=False
                )
                db.query(IngestionJob).filter(IngestionJob.website_id == duplicate.id).update(
                    {"website_id": keeper.id}, synchronize_session=False
                )
                db.query(WebsiteAccessLog).filter(WebsiteAccessLog.website_id == duplicate.id).update(
                    {"website_id": keeper.id}, synchronize_session=False
                )
                db.delete(duplicate)

            merged.append({
                "domain": host,
                "kept_website_id": keeper.id,
                "removed_website_ids": duplicate_ids,
            })

        # Keep saved chat history attached to the surviving website record.
        if website_id_map:
            for conversation in db.query(Conversation).all():
                original_ids = conversation.website_ids or []
                updated_ids = list(dict.fromkeys(
                    website_id_map.get(int(item), int(item))
                    for item in original_ids
                ))
                if updated_ids != original_ids:
                    conversation.website_ids = updated_ids

        db.commit()
        return {
            "message": "Duplicate website records merged. Associated pages, products, reviews, images, ingestion history and chat references were preserved.",
            "merged_groups": merged,
            "groups_merged": len(merged),
        }
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Website deduplication failed. No changes were committed.",
        )


@router.post("/validate-url")
def validate_website_url(url: str = Query(..., min_length=8, max_length=2048)):
    """
    Check that a submitted homepage responds with an HTML page before it is
    registered. This is a lightweight availability check, not a scrape.
    """
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(status_code=400, detail="Enter a complete website URL beginning with https:// or http://.")

    try:
        with httpx.Client(
            timeout=httpx.Timeout(12.0),
            follow_redirects=True,
            max_redirects=5,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; VenueInsightAI/1.0)",
                "Accept": "text/html,application/xhtml+xml",
            },
        ) as client:
            response = client.get(url)

        if response.status_code in (401, 403, 429):
            raise HTTPException(
                status_code=422,
                detail=f"The website responded with HTTP {response.status_code} and restricts automated access. It was not added.",
            )
        if response.status_code == 404:
            raise HTTPException(status_code=422, detail="This webpage was not found (HTTP 404). Check the URL.")
        if response.status_code >= 400:
            raise HTTPException(
                status_code=422,
                detail=f"The website could not be validated (HTTP {response.status_code}).",
            )

        content_type = response.headers.get("content-type", "").lower()
        if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
            raise HTTPException(
                status_code=422,
                detail="The URL responded, but it did not return an HTML webpage.",
            )

        title = None
        try:
            from bs4 import BeautifulSoup
            title = BeautifulSoup(response.text[:200000], "html.parser").title
            title = title.get_text(" ", strip=True) if title else None
        except Exception:
            title = None

        return {
            "valid": True,
            "url": str(response.url),
            "status_code": response.status_code,
            "title": title,
            "message": "Website is reachable and returned an HTML page.",
        }
    except HTTPException:
        raise
    except httpx.TimeoutException:
        raise HTTPException(status_code=422, detail="The website took too long to respond. Check the URL and try again.")
    except httpx.RequestError:
        raise HTTPException(status_code=422, detail="The website could not be reached. Check the domain or your internet connection.")


@router.post(
    "/",
    response_model=WebsiteResponse,
    status_code=status.HTTP_201_CREATED
)
def add_website(
    website_data: WebsiteCreate,
    db: Session = Depends(get_db)
):
    url = str(website_data.url).rstrip("/")

    # A knowledge source represents one website hostname, not each subpage.
    # Normalize www and trailing slashes so Flipkart.com and its subpages
    # cannot be registered as separate website records.
    domain = urlparse(url).netloc.lower()
    normalised_host = _normalised_website_host(url)
    existing_website = next(
        (
            item for item in db.query(Website).all()
            if _normalised_website_host(item.url) == normalised_host
        ),
        None,
    )

    if existing_website:
        raise HTTPException(
            status_code=409,
            detail=(
                f"This website is already registered as {existing_website.url}. "
                "Add the website homepage once; its accessible subpages are collected during ingestion."
            )
        )

    # Create a new website record
    new_website = Website(
        url=url,
        domain=domain,
        status="pending"
    )

    try:
        db.add(new_website)
        db.commit()
        db.refresh(new_website)
        return new_website

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to register website."
        )


def _run_ingestion_job(job_id: int, website_id: int):
    """Run ingestion outside the request and persist its outcome."""
    db = SessionLocal()
    try:
        job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
        website = db.query(Website).filter(Website.id == website_id).first()
        if not job or not website:
            return

        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        job.error_message = None
        website.status = "processing"
        db.commit()

        try:
            progress_callback = make_progress_callback(job_id, website_id)
            progress_callback("started", "Website ingestion started.", {"website_id": website_id})
            ingest_website(website_id, db, progress_callback=progress_callback)
            job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
            if job:
                job.status = "completed"
                job.completed_at = datetime.now(timezone.utc)
                job.error_message = None
                db.commit()
                progress_callback("completed", "Website ingestion completed successfully.")
        except Exception as error:
            db.rollback()
            job = db.query(IngestionJob).filter(IngestionJob.id == job_id).first()
            website = db.query(Website).filter(Website.id == website_id).first()
            if job:
                job.status = "failed"
                job.error_message = str(error)[:4000]
                job.completed_at = datetime.now(timezone.utc)
            if website:
                website.status = "failed"
            db.commit()
            try:
                record_ingestion_event(
                    db, job_id, website_id, "failed",
                    "Website ingestion could not be completed.",
                    {"reason": str(error)[:1000]},
                )
            except Exception:
                db.rollback()
    finally:
        db.close()


def _queue_ingestion(website: Website, db: Session, background_tasks: BackgroundTasks):
    active_job = db.query(IngestionJob).filter(
        IngestionJob.website_id == website.id,
        IngestionJob.status.in_(["pending", "running"]),
    ).order_by(IngestionJob.id.desc()).first()

    if active_job:
        return active_job

    job = IngestionJob(website_id=website.id, status="pending")
    website.status = "pending"
    db.add(job)
    db.commit()
    db.refresh(job)
    background_tasks.add_task(_run_ingestion_job, job.id, website.id)
    return job


@router.post("/{website_id}/refresh", status_code=status.HTTP_202_ACCEPTED)
def refresh_website(
    website_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    website = db.query(Website).filter(Website.id == website_id).first()
    if not website:
        raise HTTPException(status_code=404, detail="Website not found.")
    job = _queue_ingestion(website, db, background_tasks)
    return {
        "message": "Website refresh queued.",
        "website_id": website.id,
        "job_id": job.id,
        "status": job.status,
    }


@router.post("/{website_id}/ingest", status_code=status.HTTP_202_ACCEPTED)
def ingest_website_endpoint(
    website_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    website = db.query(Website).filter(Website.id == website_id).first()
    if not website:
        raise HTTPException(status_code=404, detail="Website not found.")
    job = _queue_ingestion(website, db, background_tasks)
    return {
        "message": "Website ingestion queued.",
        "website_id": website.id,
        "job_id": job.id,
        "status": job.status,
    }


@router.get("/{website_id}/ingestion-jobs/latest")
def get_latest_ingestion_job(website_id: int, db: Session = Depends(get_db)):
    website = db.query(Website).filter(Website.id == website_id).first()
    if not website:
        raise HTTPException(status_code=404, detail="Website not found.")
    job = db.query(IngestionJob).filter(
        IngestionJob.website_id == website_id
    ).order_by(IngestionJob.id.desc()).first()
    if not job:
        return None
    return {
        "id": job.id,
        "website_id": job.website_id,
        "status": job.status,
        "error_message": job.error_message,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "completed_at": job.completed_at,
    }


@router.get("/ingestion-jobs/")
def get_ingestion_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    jobs = db.query(IngestionJob).order_by(
        IngestionJob.id.desc()
    ).limit(limit).all()
    return [
        {
            "id": job.id,
            "website_id": job.website_id,
            "status": job.status,
            "error_message": job.error_message,
            "created_at": job.created_at,
            "started_at": job.started_at,
            "completed_at": job.completed_at,
        }
        for job in jobs
    ]


@router.get("/", response_model=list[WebsiteResponse])
def get_all_websites(db: Session = Depends(get_db)):
    websites = db.query(Website).order_by(
        Website.id.desc()
    ).all()
    return websites


@router.post("/classify-existing")
def classify_existing_websites(db: Session = Depends(get_db)):
    """Classify already-ingested websites using their saved page content."""
    websites = db.query(Website).order_by(Website.id.asc()).all()
    if not websites:
        return {"message": "No websites are registered.", "classified": 0, "skipped": 0}

    classified = 0
    skipped = 0
    results = []
    for website in websites:
        pages = db.query(ScrapedPage).filter(
            ScrapedPage.website_id == website.id
        ).order_by(ScrapedPage.id.asc()).all()
        headings = []
        content_parts = []
        description = None
        for page in pages:
            if not description and page.meta_description:
                description = page.meta_description
            if page.headings:
                try:
                    parsed_headings = json.loads(page.headings)
                    if isinstance(parsed_headings, list):
                        headings.extend(str(item) for item in parsed_headings)
                except (TypeError, ValueError):
                    headings.append(str(page.headings))
            if page.content:
                content_parts.append(page.content)
        classification = classify_website_category(
            url=website.url,
            title=website.title or (pages[0].title if pages else None),
            description=description,
            headings=headings,
            content="\n".join(content_parts)[:5000],
        )
        if not classification:
            # Do not overwrite a previous category with a guess when the saved
            # content is insufficient or the classifier is temporarily unavailable.
            skipped += 1
            results.append({
                "website_id": website.id,
                "url": website.url,
                "category": website.category,
                "confidence": website.category_confidence,
                "status": "needs_more_content",
            })
            continue

        website.category = classification["category"]
        website.category_confidence = classification["confidence"]
        classified += 1
        results.append({
            "website_id": website.id,
            "url": website.url,
            "category": website.category,
            "confidence": website.category_confidence,
            "status": "classified",
        })
        db.commit()
    return {
        "message": "Website categorization finished.",
        "classified": classified,
        "skipped": skipped,
        "results": results,
    }


@router.get("/{website_id}", response_model=WebsiteResponse)
def get_website(
    website_id: int,
    db: Session = Depends(get_db)
):
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail="Website not found."
        )
    return website


@router.delete("/{website_id}")
def delete_website(
    website_id: int,
    db: Session = Depends(get_db)
):
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail="Website not found."
        )

    try:
        # Delete dependent reviews before their parent pages and website.
        db.query(Review).filter(
            Review.website_id == website_id
        ).delete(synchronize_session=False)

        # 1. Delete images associated with this website.
        db.query(WebsiteImage).filter(
            WebsiteImage.website_id == website_id
        ).delete(synchronize_session=False)

        # 2. Delete scraped pages.
        db.query(ScrapedPage).filter(
            ScrapedPage.website_id == website_id
        ).delete(synchronize_session=False)

        # 3. Delete access history and ingestion jobs.
        db.query(WebsiteAccessLog).filter(
            WebsiteAccessLog.website_id == website_id
        ).delete(synchronize_session=False)
        db.query(IngestionJob).filter(
            IngestionJob.website_id == website_id
        ).delete(synchronize_session=False)

        # 4. Delete the website itself.
        db.delete(website)
        db.commit()

        return {
            "message": "Website and associated records deleted successfully",
            "website_id": website_id
        }

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to delete website and associated records."
        )


@router.get("/{website_id}/pages")
def get_website_pages(
    website_id: int,
    db: Session = Depends(get_db)
):
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail="Website not found"
        )

    return db.query(ScrapedPage).filter(
        ScrapedPage.website_id == website_id
    ).all()


@router.get("/{website_id}/images")
def get_website_images(
    website_id: int,
    db: Session = Depends(get_db)
):
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail="Website not found"
        )

    return db.query(WebsiteImage).filter(
        WebsiteImage.website_id == website_id
    ).all()


@router.get(
    "/{website_id}/reviews",
    response_model=ReviewListResponse,
    tags=["Review Management"],
)
def get_website_reviews(
    website_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    """Return stored reviews for a website, newest first, with pagination."""
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Website with ID {website_id} was not found.",
        )

    query = db.query(Review).filter(
        Review.website_id == website_id
    )
    total_records = query.count()

    reviews = (
        query
        .order_by(Review.scraped_at.desc(), Review.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )

    return {
        "website_id": website_id,
        "total_records": total_records,
        "limit": limit,
        "offset": offset,
        "reviews": reviews,
    }
