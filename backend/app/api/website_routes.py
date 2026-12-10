
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from urllib.parse import urlparse

from app.database.database import get_db
from app.models.website import Website
from app.schemas.website_schema import WebsiteCreate, WebsiteResponse

from app.services.ingestion import ingest_website
from app.api.access_log_routes import build_diagnostic

from app.models.website_access_log import WebsiteAccessLog
from app.models.scraped_page import ScrapedPage
from app.models.website_image import WebsiteImage
from app.models.ingestion_job import IngestionJob
from app.models.ingestion_event import IngestionEvent


router = APIRouter(
    prefix="/websites",
    tags=["Website Management"]
)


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

    # Check whether the URL already exists
    existing_website = db.query(Website).filter(
        Website.url == url
    ).first()

    if existing_website:
        raise HTTPException(
            status_code=409,
            detail="This website has already been registered."
        )

    # Extract domain from URL
    domain = urlparse(url).netloc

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



@router.post("/{website_id}/refresh")
def refresh_website(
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

    website.status = "pending"

    db.commit()
    db.refresh(website)

    return {
        "message": "Website marked for refresh successfully",
        "website_id": website.id,
        "status": website.status
    }


@router.post("/{website_id}/ingest")
def ingest_website_endpoint(
    website_id: int,
    db: Session = Depends(get_db)
):
    try:
        result = ingest_website(website_id, db)
        return result

    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail=str(e)
        )

    except HTTPException:
        raise

    except Exception as e:
        latest_log = db.query(WebsiteAccessLog).filter(
            WebsiteAccessLog.website_id == website_id
        ).order_by(
            WebsiteAccessLog.attempted_at.desc(),
            WebsiteAccessLog.id.desc()
        ).first()
        diagnostic = (
            build_diagnostic(latest_log.access_status, latest_log.status_code)
            if latest_log else None
        )
        response_status = 500
        if latest_log:
            if latest_log.status_code == 429:
                response_status = 429
            elif latest_log.status_code == 403 or latest_log.access_status in (
                "disallowed", "captcha", "access_denied"
            ):
                response_status = 403
            elif latest_log.access_status == "login_required":
                response_status = 401
            elif latest_log.access_status in (
                "check_restricted", "check_failed", "check_timeout"
            ):
                response_status = 503
        raise HTTPException(
            status_code=response_status,
            detail={
                "message": "Website ingestion could not be completed.",
                "reason": str(e),
                "diagnostic": diagnostic,
            }
        )



# Get all registered websites

@router.get("/", response_model=list[WebsiteResponse])
def get_all_websites(db: Session = Depends(get_db)):

    websites = db.query(Website).order_by(
        Website.id.desc()
    ).all()

    return websites


# Get a specific website by ID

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
        # 1. Delete images associated with this website.
        db.query(WebsiteImage).filter(
            WebsiteImage.website_id == website_id
        ).delete(synchronize_session=False)

        # 2. Delete scraped pages.
        db.query(ScrapedPage).filter(
            ScrapedPage.website_id == website_id
        ).delete(synchronize_session=False)

        # 3. Delete access history.
        db.query(WebsiteAccessLog).filter(
            WebsiteAccessLog.website_id == website_id
        ).delete(synchronize_session=False)

        # 4. Delete progress events and jobs linked to this website.
        job_ids = [
            row[0] for row in db.query(IngestionJob.id).filter(
                IngestionJob.website_id == website_id
            ).all()
        ]
        if job_ids:
            db.query(IngestionEvent).filter(
                IngestionEvent.job_id.in_(job_ids)
            ).delete(synchronize_session=False)
            db.query(IngestionJob).filter(
                IngestionJob.id.in_(job_ids)
            ).delete(synchronize_session=False)

        # 5. Delete the website itself.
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

    pages = db.query(ScrapedPage).filter(
        ScrapedPage.website_id == website_id
    ).all()

    return pages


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

    images = db.query(WebsiteImage).filter(
        WebsiteImage.website_id == website_id
    ).all()

    return images