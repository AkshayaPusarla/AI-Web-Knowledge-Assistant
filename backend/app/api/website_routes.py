from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from urllib.parse import urlparse

from app.database.database import get_db
from app.models.website import Website
from app.models.review import Review
from app.schemas.website_schema import WebsiteCreate, WebsiteResponse
from app.schemas.review_schema import ReviewListResponse

from app.services.ingestion import ingest_website
from app.services.access_manager import WebsiteAccessError

from app.models.website_access_log import WebsiteAccessLog
from app.models.scraped_page import ScrapedPage
from app.models.website_image import WebsiteImage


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

    except WebsiteAccessError as e:
        status_by_access_status = {
            "rate_limited": status.HTTP_429_TOO_MANY_REQUESTS,
            "blocked": status.HTTP_403_FORBIDDEN,
            "access_denied": status.HTTP_403_FORBIDDEN,
            "captcha": status.HTTP_403_FORBIDDEN,
            "login_required": status.HTTP_401_UNAUTHORIZED,
            "robots_disallowed": status.HTTP_403_FORBIDDEN,
            "robots_unavailable": status.HTTP_503_SERVICE_UNAVAILABLE,
            "timeout": status.HTTP_503_SERVICE_UNAVAILABLE,
            "connection_error": status.HTTP_503_SERVICE_UNAVAILABLE,
            "incomplete": status.HTTP_422_UNPROCESSABLE_ENTITY,
            "unsupported_content_type": status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
        }
        response_status = e.status_code or status_by_access_status.get(
            e.access_status,
            status.HTTP_502_BAD_GATEWAY,
        )
        raise HTTPException(
            status_code=response_status,
            detail=str(e),
        )

    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=str(e)
        )


@router.get("/", response_model=list[WebsiteResponse])
def get_all_websites(db: Session = Depends(get_db)):
    websites = db.query(Website).order_by(
        Website.id.desc()
    ).all()
    return websites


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

        # 3. Delete access history.
        db.query(WebsiteAccessLog).filter(
            WebsiteAccessLog.website_id == website_id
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
