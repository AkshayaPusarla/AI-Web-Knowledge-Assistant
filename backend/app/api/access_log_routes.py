from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.database import get_db
from app.models.website import Website
from app.models.website_access_log import WebsiteAccessLog


router = APIRouter(
    prefix="/websites",
    tags=["Website Access History"]
)


# These statuses describe normal progress or successful policy checks.
# They should not be displayed as scraping failures.
NEUTRAL_STATUSES = {
    "success",
    "allowed",
    "not_found_allow",
    "retrying",
}


DIAGNOSTIC_MAP = {
    "timeout": {
        "code": "NETWORK_TIMEOUT",
        "category": "network",
        "retryable": True,
        "recommended_action": "Check the website/network connection and try again later."
    },
    "connection_error": {
        "code": "NETWORK_CONNECTION_ERROR",
        "category": "network",
        "retryable": True,
        "recommended_action": "Check the network connection and website availability."
    },
    "blocked": {
        "code": "ACCESS_BLOCKED",
        "category": "access_restriction",
        "retryable": False,
        "recommended_action": "Do not retry automatically. Review the website's access rules."
    },
    "captcha": {
        "code": "CAPTCHA_DETECTED",
        "category": "access_restriction",
        "retryable": False,
        "recommended_action": "Stop automated access. Complete permitted human verification manually."
    },
    "access_denied": {
        "code": "ACCESS_DENIED",
        "category": "access_restriction",
        "retryable": False,
        "recommended_action": "Do not attempt to bypass the website's access restriction."
    },
    "login_required": {
        "code": "LOGIN_REQUIRED",
        "category": "authentication",
        "retryable": False,
        "recommended_action": "The page requires authentication. Do not attempt to bypass login."
    },
    "unsupported_content_type": {
        "code": "UNSUPPORTED_CONTENT_TYPE",
        "category": "content",
        "retryable": False,
        "recommended_action": "This workflow accepts HTML pages only."
    },
    "robots_disallowed": {
        "code": "ROBOTS_DISALLOWED",
        "category": "policy",
        "retryable": False,
        "recommended_action": "Do not scrape this URL while robots.txt disallows it."
    },
    "robots_unavailable": {
        "code": "ROBOTS_UNAVAILABLE",
        "category": "policy",
        "retryable": True,
        "recommended_action": "Try again only after robots.txt can be retrieved and checked."
    },
    "disallowed": {
        "code": "ROBOTS_DISALLOWED",
        "category": "policy",
        "retryable": False,
        "recommended_action": "Do not scrape this URL while robots.txt disallows it."
    },
    "check_restricted": {
        "code": "ROBOTS_CHECK_FAILED",
        "category": "policy",
        "retryable": True,
        "recommended_action": "Retry only after robots.txt can be checked successfully."
    },
    "check_failed": {
        "code": "ROBOTS_CHECK_FAILED",
        "category": "policy",
        "retryable": True,
        "recommended_action": "Retry only after robots.txt can be checked successfully."
    },
    "check_timeout": {
        "code": "ROBOTS_CHECK_TIMEOUT",
        "category": "policy",
        "retryable": True,
        "recommended_action": "Retry after the robots.txt endpoint becomes reachable."
    },
    "human_intervention_required": {
        "code": "HUMAN_INTERVENTION_REQUIRED",
        "category": "manual_action",
        "retryable": False,
        "recommended_action": "Complete the permitted manual browser interaction, then retry."
    },
    "incomplete": {
        "code": "INSUFFICIENT_PAGE_CONTENT",
        "category": "content",
        "retryable": True,
        "recommended_action": "Check whether JavaScript rendering is required or the page layout changed."
    },
    "http_error": {
        "code": "HTTP_RESPONSE_ERROR",
        "category": "http",
        "retryable": True,
        "recommended_action": "Review the HTTP status and retry only if the response is transient."
    },
    "failed": {
        "code": "SCRAPE_FAILED",
        "category": "scraping",
        "retryable": True,
        "recommended_action": "Review the access log and underlying browser or network error."
    }
}


def build_diagnostic(access_status, status_code=None):
    # A neutral event is not an error and therefore has no diagnostic.
    if access_status in NEUTRAL_STATUSES:
        return None

    if status_code == 403:
        return {
            **DIAGNOSTIC_MAP["blocked"],
            "code": "HTTP_403_BLOCKED",
            "user_message": "The website refused this request (HTTP 403). The page was not scraped, and the system will not work around the restriction."
        }

    if status_code == 429:
        return {
            **DIAGNOSTIC_MAP["blocked"],
            "code": "HTTP_429_RATE_LIMITED",
            "retryable": True,
            "recommended_action": "Respect the site's rate limits and retry only after an appropriate delay.",
            "user_message": "The website is rate-limiting requests (HTTP 429). Scraping stopped; wait and follow the website's published rate limits before trying again."
        }

    diagnostic = dict(DIAGNOSTIC_MAP.get(
        access_status,
        DIAGNOSTIC_MAP["failed"]
    ))
    if status_code == 403:
        diagnostic["user_message"] = (
            "The website refused this request (HTTP 403). The page was not scraped, "
            "and the system will not try to work around the restriction."
        )
    elif status_code == 429:
        diagnostic["user_message"] = (
            "The website is rate-limiting requests (HTTP 429). Scraping stopped; "
            "wait and follow the website's published rate limits before trying again."
        )
    elif access_status in ("robots_disallowed", "disallowed"):
        diagnostic["user_message"] = (
            "The website's robots.txt rules disallow this page. No page request was made."
        )
    elif access_status in ("robots_unavailable", "check_restricted", "check_failed", "check_timeout"):
        diagnostic["user_message"] = (
            "The crawler could not verify robots.txt permission, so it stopped safely "
            "without requesting the page."
        )
    elif access_status == "captcha":
        diagnostic["user_message"] = (
            "A CAPTCHA or human-verification screen was detected. Automated scraping stopped."
        )
    elif access_status == "login_required":
        diagnostic["user_message"] = (
            "This page requires sign-in. The scraper does not use credentials or bypass login."
        )
    elif access_status == "human_intervention_required":
        diagnostic["user_message"] = (
            "The page needs a permitted manual selection (such as a country/region choice). "
            "A visible browser may be opened for that interaction only."
        )
    elif access_status == "access_denied":
        diagnostic["user_message"] = (
            "The website displayed an access-denied page. Scraping stopped without bypassing it."
        )
    else:
        diagnostic["user_message"] = diagnostic["recommended_action"]
    return diagnostic


@router.get("/{website_id}/access-logs")
def get_website_access_logs(
    website_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db)
):
    """Return recent access attempts with standardized diagnostic details."""
    website = db.query(Website).filter(
        Website.id == website_id
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail=f"Website with ID {website_id} was not found."
        )

    query = db.query(WebsiteAccessLog).filter(
        WebsiteAccessLog.website_id == website_id
    )

    total_records = query.count()

    logs = (
        query
        .order_by(
            WebsiteAccessLog.attempted_at.desc(),
            WebsiteAccessLog.id.desc()
        )
        .offset(offset)
        .limit(limit)
        .all()
    )

    access_logs = []
    for log in logs:
        diagnostic = build_diagnostic(
            log.access_status,
            log.status_code
        )
        access_logs.append({
            "id": log.id,
            "access_method": log.access_method,
            "access_status": log.access_status,
            "diagnostic": diagnostic,
            "status_code": log.status_code,
            "response_url": log.response_url,
            "error_message": log.error_message,
            "attempted_at": (
                log.attempted_at.isoformat()
                if log.attempted_at else None
            )
        })

    # Inspect the latest completed access outcome, including the robots.txt
    # permission check. Ignore intermediate retry events.
    latest_access_attempt = next(
        (
            item for item in access_logs
            if item["access_method"] in ("robots", "httpx", "selenium")
            and item["access_status"] != "retrying"
        ),
        None
    )

    latest_failure = (
        latest_access_attempt
        if latest_access_attempt
        and latest_access_attempt["access_status"] not in NEUTRAL_STATUSES
        else None
    )

    return {
        "website_id": website_id,
        "website_url": website.url,
        "total_records": total_records,
        "limit": limit,
        "offset": offset,
        "latest_failure_diagnostic": (
            latest_failure["diagnostic"] if latest_failure else None
        ),
        "access_logs": access_logs
    }