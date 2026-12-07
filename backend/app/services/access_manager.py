import time
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.models.website_access_log import WebsiteAccessLog
from app.services.scraper import (
    detect_page_issue,
    extract_page_data,
    extract_product_links,
    scrape_website,
)


HTTPX_TIMEOUT = 20.0
ROBOTS_TIMEOUT = 15.0
ROBOTS_MAX_ATTEMPTS = 3  # One initial request plus at most two retries.
ROBOTS_RETRY_DELAY_SECONDS = 1.0
MIN_MEANINGFUL_CONTENT_CHARS = 80

# One initial request plus at most two retries.
MAX_HTTPX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 1.0
RETRYABLE_HTTP_STATUS_CODES = {500, 502, 503, 504}

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;q=0.9,"
        "image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


class WebsiteAccessError(Exception):
    def __init__(self, message, access_status="failed", status_code=None):
        super().__init__(message)
        self.access_status = access_status
        self.status_code = status_code


def _write_access_log(
    db,
    website_id,
    access_method,
    access_status,
    status_code=None,
    response_url=None,
    error_message=None,
):
    """Persist one access attempt independently of the ingestion transaction."""
    log = WebsiteAccessLog(
        website_id=website_id,
        access_method=access_method,
        access_status=access_status,
        status_code=status_code,
        response_url=response_url,
        error_message=str(error_message)[:4000] if error_message else None,
    )

    db.add(log)
    db.commit()


def _robots_url_for(page_url):
    """Build the robots.txt URL at the website's origin."""
    parsed = urlparse(page_url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise WebsiteAccessError(
            "The submitted URL must use HTTP or HTTPS.",
            "invalid_url",
        )

    return f"{parsed.scheme}://{parsed.netloc}/robots.txt"


def _check_robots_permission(url, website_id, db):
    """
    Check robots.txt before requesting the page or opening Selenium.

    A missing robots.txt (HTTP 404/410) means there are no published
    crawler rules at that location. Explicitly denied paths are not scraped.
    If robots.txt cannot be checked after bounded transient retries, fail
    closed rather than attempting another access method.
    """
    robots_url = _robots_url_for(url)
    last_error = None

    for attempt in range(1, ROBOTS_MAX_ATTEMPTS + 1):
        try:
            with httpx.Client(
                timeout=httpx.Timeout(ROBOTS_TIMEOUT),
                follow_redirects=True,
                headers=HTTP_HEADERS,
            ) as client:
                response = client.get(robots_url)

            status_code = response.status_code
            final_robots_url = str(response.url)

            if status_code in (404, 410):
                _write_access_log(
                    db, website_id, "robots", "not_found_allow",
                    status_code, final_robots_url,
                    "No robots.txt file was found; continuing with the page request.",
                )
                return

            if status_code in (401, 403, 429):
                message = (
                    f"Could not access robots.txt (HTTP {status_code}). "
                    "The page will not be scraped."
                )
                _write_access_log(
                    db, website_id, "robots", "check_restricted",
                    status_code, final_robots_url, message
                )
                raise WebsiteAccessError(message, "robots_unavailable")

            if status_code >= 500:
                message = (
                    f"robots.txt returned HTTP {status_code}. "
                    "The page will not be scraped until the rules can be checked."
                )
                if status_code in (500, 502, 503, 504) and attempt < ROBOTS_MAX_ATTEMPTS:
                    _write_access_log(
                        db, website_id, "robots", "retrying",
                        status_code, final_robots_url,
                        f"Temporary server response; retrying ({attempt}/{ROBOTS_MAX_ATTEMPTS}).",
                    )
                    time.sleep(ROBOTS_RETRY_DELAY_SECONDS * attempt)
                    continue
                _write_access_log(
                    db, website_id, "robots", "check_failed",
                    status_code, final_robots_url, message
                )
                raise WebsiteAccessError(message, "robots_unavailable")

            if status_code >= 400:
                message = (
                    f"robots.txt returned HTTP {status_code}; permission "
                    "could not be verified, so scraping was stopped."
                )
                _write_access_log(
                    db, website_id, "robots", "check_failed",
                    status_code, final_robots_url, message
                )
                raise WebsiteAccessError(message, "robots_unavailable")

            parser = RobotFileParser()
            parser.set_url(final_robots_url)
            parser.parse(response.text.splitlines())

            if not parser.can_fetch("*", url):
                message = (
                    "robots.txt disallows this URL for the general crawler user-agent. "
                    "The page was not requested."
                )
                _write_access_log(
                    db, website_id, "robots", "disallowed",
                    status_code, final_robots_url, message
                )
                raise WebsiteAccessError(message, "robots_disallowed")

            _write_access_log(
                db, website_id, "robots", "allowed",
                status_code, final_robots_url,
                "robots.txt permits this URL for the general crawler user-agent.",
            )
            return

        except WebsiteAccessError:
            raise
        except httpx.TimeoutException as error:
            last_error = error
            if attempt < ROBOTS_MAX_ATTEMPTS:
                _write_access_log(
                    db, website_id, "robots", "retrying",
                    None, robots_url,
                    f"robots.txt request timed out; retrying ({attempt}/{ROBOTS_MAX_ATTEMPTS}).",
                )
                time.sleep(ROBOTS_RETRY_DELAY_SECONDS * attempt)
                continue

            message = (
                f"Timed out while checking robots.txt after {ROBOTS_MAX_ATTEMPTS} attempts: {error}"
            )
            _write_access_log(
                db, website_id, "robots", "check_timeout",
                None, robots_url, message
            )
            raise WebsiteAccessError(message, "robots_unavailable") from error
        except httpx.RequestError as error:
            last_error = error
            if attempt < ROBOTS_MAX_ATTEMPTS and isinstance(error, httpx.NetworkError):
                _write_access_log(
                    db, website_id, "robots", "retrying",
                    None, robots_url,
                    f"Transient robots.txt network error; retrying ({attempt}/{ROBOTS_MAX_ATTEMPTS}).",
                )
                time.sleep(ROBOTS_RETRY_DELAY_SECONDS * attempt)
                continue

            message = f"Could not retrieve robots.txt: {error}"
            _write_access_log(
                db, website_id, "robots", "check_failed",
                None, robots_url, message
            )
            raise WebsiteAccessError(message, "robots_unavailable") from error

    # Defensive fallback; normally the final attempt raises above.
    message = f"Could not verify robots.txt: {last_error}"
    _write_access_log(
        db, website_id, "robots", "check_failed",
        None, robots_url, message
    )
    raise WebsiteAccessError(message, "robots_unavailable")


def _classify_html_issue(html):
    """Classify access screens that should not be treated as page content."""
    issue = detect_page_issue(html or "")
    if issue:
        return issue

    text = BeautifulSoup(
        html or "", "html.parser"
    ).get_text(" ", strip=True).lower()

    login_phrases = (
        "sign in to continue",
        "log in to continue",
        "please log in",
        "please sign in",
        "login required",
        "authentication required",
    )

    if any(phrase in text for phrase in login_phrases):
        return "login_required"

    return None


def _is_html_response(response):
    """
    Return True only when the HTTPX response appears to contain HTML.

    Explicitly accepts HTML and XHTML. If the server omits Content-Type,
    inspect the body structure before deciding whether it is HTML.
    """
    content_type = (
        response.headers.get("content-type", "")
        .split(";", 1)[0]
        .strip()
        .lower()
    )

    if content_type in ("text/html", "application/xhtml+xml"):
        return True

    if content_type:
        return False

    # Some servers omit Content-Type. In that case, use a small structural
    # check rather than assuming every successful response is HTML.
    body_start = (response.text or "").lstrip()[:2000].lower()
    if body_start.startswith(("<!doctype html", "<html")):
        return True

    soup = BeautifulSoup(response.text or "", "html.parser")
    return soup.find("html") is not None or soup.find("body") is not None


def _build_result(html, final_url):
    """Convert HTTPX HTML into the same result shape as scraper.py."""
    page_data = extract_page_data(html, final_url)
    soup = BeautifulSoup(html, "html.parser")

    products = []
    if page_data.get("page_type") == "category_page":
        products = extract_product_links(soup, final_url)

    return {
        "url": final_url,
        **page_data,
        "products": products,
        "product_details": [],
        "products_scraped": 0,
        "products_failed": 0,
    }


def _scrape_product_details_httpx(result, website_id, db, limit=2):
    """Fetch a small, bounded number of same-site product pages with HTTPX.

    Each product URL is checked against robots.txt before it is requested.
    Restricted, blocked, non-HTML, CAPTCHA and login pages are not bypassed.
    """
    products = result.get("products") or []
    category_url = result.get("url") or ""
    details = []

    for product in products[:limit]:
        product_url = product.get("url")
        product_name = product.get("name")

        if not product_url or urlparse(product_url).hostname != urlparse(category_url).hostname:
            details.append({**product, "scrape_error": "Skipped: product URL is not on the original website host."})
            continue

        try:
            _check_robots_permission(product_url, website_id, db)
            response = _get_httpx_response_with_retries(product_url, website_id, db)
            final_url = str(response.url)

            if response.status_code in (401, 407):
                raise WebsiteAccessError("Product page requires authentication.", "login_required")
            if response.status_code in (403, 429):
                raise WebsiteAccessError(f"Product page returned HTTP {response.status_code}; access was not bypassed.", "blocked")
            if response.status_code >= 400:
                raise WebsiteAccessError(f"Product page returned HTTP {response.status_code}.", "http_error")
            if not _is_html_response(response):
                raise WebsiteAccessError("Product page response was not HTML.", "unsupported_content_type")

            issue = _classify_html_issue(response.text)
            if issue:
                raise WebsiteAccessError(f"Product page access issue detected: {issue}.", issue)

            page_data = extract_page_data(response.text, final_url)
            metadata = page_data.get("product_metadata") or {}
            if (
                page_data.get("page_type") != "product_page"
                or not (metadata.get("name") or page_data.get("main_heading"))
                or not (page_data.get("content") or metadata.get("description"))
            ):
                raise WebsiteAccessError("The page loaded, but meaningful product details were not found.", "incomplete")

            details.append({**product, "url": final_url, **page_data})
            _write_access_log(db, website_id, "httpx", "success", response.status_code, final_url, "Product detail page extracted.")

        except Exception as error:
            details.append({**product, "scrape_error": str(error)})
            status = getattr(error, "access_status", "product_scrape_failed")
            _write_access_log(db, website_id, "httpx", status, None, product_url, str(error))

    successful = sum(1 for item in details if "scrape_error" not in item)
    result["product_details"] = details
    result["products_scraped"] = successful
    result["products_failed"] = len(details) - successful
    return result



def _needs_javascript_review_rendering(result):
    """
    Decide whether HTTPX likely missed reviews rendered by a third-party widget.
    Only product pages are considered; a category page may load review scripts
    globally without actually containing product reviews.
    """
    if (
        result.get("page_type") == "product_page"
        and result.get("review_widget_detected")
        and not result.get("reviews")
    ):
        return True

    for detail in result.get("product_details") or []:
        if (
            isinstance(detail, dict)
            and not detail.get("scrape_error")
            and detail.get("review_widget_detected")
            and not detail.get("reviews")
        ):
            return True

    return False

def _is_useful_result(result):
    """Require meaningful body content or useful structured information."""
    content = (result.get("content") or "").strip()
    reviews = result.get("reviews") or []
    products = result.get("products") or []
    product_details = result.get("product_details") or []
    product_metadata = result.get("product_metadata") or {}

    has_substantial_content = len(content) >= MIN_MEANINGFUL_CONTENT_CHARS

    has_structured_product_content = bool(
        product_metadata.get("name")
        and (
            product_metadata.get("description")
            or product_metadata.get("sku")
            or product_metadata.get("mpn")
        )
    )

    has_successful_product_details = any(
        isinstance(item, dict) and not item.get("scrape_error")
        for item in product_details
    )

    return any((
        has_substantial_content,
        bool(reviews),
        bool(products),
        has_structured_product_content,
        has_successful_product_details,
    ))


def _get_httpx_response_with_retries(url, website_id, db):
    """
    Make a bounded number of HTTPX attempts.

    Retries only transient network errors and selected 5xx server responses.
    Does not retry HTTP 403, 429, CAPTCHA, login, or other access restrictions.
    """
    last_error = None

    with httpx.Client(
        timeout=HTTPX_TIMEOUT,
        follow_redirects=True,
        headers=HTTP_HEADERS,
    ) as client:
        for attempt in range(1, MAX_HTTPX_ATTEMPTS + 1):
            try:
                response = client.get(url)

                if (
                    response.status_code in RETRYABLE_HTTP_STATUS_CODES
                    and attempt < MAX_HTTPX_ATTEMPTS
                ):
                    message = (
                        f"HTTP {response.status_code}; retrying "
                        f"({attempt}/{MAX_HTTPX_ATTEMPTS})."
                    )
                    _write_access_log(
                        db, website_id, "httpx", "retrying",
                        response.status_code, str(response.url), message
                    )
                    time.sleep(RETRY_DELAY_SECONDS * attempt)
                    continue

                return response

            except (httpx.TimeoutException, httpx.NetworkError) as error:
                last_error = error

                if attempt >= MAX_HTTPX_ATTEMPTS:
                    break

                message = (
                    f"{type(error).__name__}: {error}; retrying "
                    f"({attempt}/{MAX_HTTPX_ATTEMPTS})."
                )
                _write_access_log(
                    db, website_id, "httpx", "retrying",
                    None, url, message
                )
                time.sleep(RETRY_DELAY_SECONDS * attempt)

            except httpx.RequestError:
                # Do not retry non-transient request errors automatically.
                raise

    if last_error:
        raise last_error

    raise httpx.RequestError("HTTPX request failed without a response.")


def access_website(url: str, website_id: int, db, crawl_products: bool = True):
    """
    Check robots.txt, try HTTPX with limited transient retries, then use
    Selenium if browser rendering is required.

    Security responses such as CAPTCHA, login requirements, HTTP 403, and
    HTTP 429 are recorded and are not bypassed or retried.
    """
    _check_robots_permission(url, website_id, db)

    httpx_error = None

    try:
        response = _get_httpx_response_with_retries(url, website_id, db)

        final_url = str(response.url)
        status_code = response.status_code

        if status_code in (401, 407):
            message = f"HTTP {status_code}: authentication or proxy login required."
            _write_access_log(
                db, website_id, "httpx", "login_required",
                status_code, final_url, message
            )
            raise WebsiteAccessError(
                message, "login_required", status_code=status_code
            )

        if status_code in (403, 429):
            message = f"HTTP {status_code}: access denied or rate limited."
            _write_access_log(
                db, website_id, "httpx", "blocked",
                status_code, final_url, message
            )
            raise WebsiteAccessError(
                message,
                "rate_limited" if status_code == 429 else "blocked",
                status_code=status_code,
            )

        if status_code >= 400:
            httpx_error = f"HTTP {status_code} returned by the website."
            _write_access_log(
                db, website_id, "httpx", "http_error",
                status_code, final_url, httpx_error
            )
        else:
            content_type = response.headers.get("content-type", "not provided")

            if not _is_html_response(response):
                message = (
                    "The server returned a successful response, but its "
                    f"Content-Type is not HTML ({content_type}). "
                    "The response will not be passed to the HTML scraper."
                )
                _write_access_log(
                    db, website_id, "httpx", "unsupported_content_type",
                    status_code, final_url, message
                )
                raise WebsiteAccessError(
                    message,
                    "unsupported_content_type",
                )

            issue = _classify_html_issue(response.text)

            if issue in ("captcha", "access_denied"):
                message = f"Security/access screen detected: {issue}."
                _write_access_log(
                    db, website_id, "httpx", issue,
                    status_code, final_url, message
                )
                raise WebsiteAccessError(message, issue)

            if issue == "login_required":
                message = "The website requires login."
                _write_access_log(
                    db, website_id, "httpx", issue,
                    status_code, final_url, message
                )
                raise WebsiteAccessError(message, issue)

            if issue == "country_selection":
                httpx_error = (
                    "The website requires a country selection that needs "
                    "a browser interaction."
                )
                _write_access_log(
                    db, website_id, "httpx", "human_intervention_required",
                    status_code, final_url, httpx_error
                )
            else:
                result = _build_result(response.text, final_url)

                if crawl_products and result.get("products"):
                    _scrape_product_details_httpx(result, website_id, db, limit=2)

                    # A category page can be useful even when HTTPX cannot
                    # extract its JavaScript-rendered product detail pages.
                    # In that case, try Selenium only for the failed product
                    # URLs, and only after checking robots.txt for each URL.
                    failed_details = [
                        item for item in result.get("product_details", [])
                        if isinstance(item, dict) and item.get("scrape_error")
                    ]
                    permitted_fallback_urls = []
                    for item in failed_details:
                        product_url = item.get("url") or item.get("product_url")
                        if not product_url:
                            continue
                        try:
                            _check_robots_permission(product_url, website_id, db)
                            permitted_fallback_urls.append(product_url)
                        except WebsiteAccessError as robots_error:
                            _write_access_log(
                                db, website_id, "selenium", robots_error.access_status,
                                robots_error.status_code, product_url,
                                "Product fallback was skipped because robots.txt "
                                f"did not permit access: {robots_error}",
                            )

                    if permitted_fallback_urls:
                        try:
                            browser_result = scrape_website(
                                final_url,
                                crawl_products=True,
                                product_urls=permitted_fallback_urls,
                            )
                            browser_details = browser_result.get("product_details") or []
                            browser_by_url = {
                                item.get("url") or item.get("product_url"): item
                                for item in browser_details
                                if isinstance(item, dict)
                                and not item.get("scrape_error")
                            }

                            merged_details = []
                            for item in result.get("product_details", []):
                                item_url = item.get("url") or item.get("product_url")
                                merged_details.append(
                                    browser_by_url.get(item_url, item)
                                )

                            result["product_details"] = merged_details
                            result["products_scraped"] = sum(
                                1 for item in merged_details
                                if not item.get("scrape_error")
                            )
                            result["products_failed"] = sum(
                                1 for item in merged_details
                                if item.get("scrape_error")
                            )
                            _write_access_log(
                                db, website_id, "selenium",
                                "product_fallback_success"
                                if browser_by_url else "product_fallback_incomplete",
                                None, final_url,
                                f"Browser fallback extracted {len(browser_by_url)} "
                                f"of {len(permitted_fallback_urls)} failed product pages.",
                            )
                        except Exception as browser_error:
                            _write_access_log(
                                db, website_id, "selenium",
                                "product_fallback_failed", None, final_url,
                                str(browser_error),
                            )

                needs_review_rendering = _needs_javascript_review_rendering(result)

                if _is_useful_result(result) and not needs_review_rendering:
                    _write_access_log(
                        db, website_id, "httpx", "success",
                        status_code, final_url, None
                    )
                    result["access_method"] = "httpx"
                    return result

                if needs_review_rendering:
                    httpx_error = (
                        "A third-party review widget was detected, but HTTPX "
                        "did not receive individual review cards. Selenium "
                        "fallback is required to render the widget."
                    )
                    access_status = "review_widget_js_fallback"
                else:
                    httpx_error = (
                        "HTTPX retrieved HTML, but it did not contain enough "
                        "meaningful page content. Selenium fallback is required."
                    )
                    access_status = "incomplete"

                _write_access_log(
                    db, website_id, "httpx", access_status,
                    status_code, final_url, httpx_error
                )

    except WebsiteAccessError:
        raise
    except httpx.TimeoutException as error:
        httpx_error = (
            f"HTTPX timeout after {MAX_HTTPX_ATTEMPTS} attempts: {error}"
        )
        _write_access_log(
            db, website_id, "httpx", "timeout",
            None, None, httpx_error
        )
    except httpx.NetworkError as error:
        httpx_error = (
            f"HTTPX network error after {MAX_HTTPX_ATTEMPTS} attempts: {error}"
        )
        _write_access_log(
            db, website_id, "httpx", "connection_error",
            None, None, httpx_error
        )
    except httpx.RequestError as error:
        httpx_error = f"HTTPX request error: {error}"
        _write_access_log(
            db, website_id, "httpx", "connection_error",
            None, None, httpx_error
        )
    except Exception as error:
        httpx_error = f"HTTPX processing error: {error}"
        _write_access_log(
            db, website_id, "httpx", "processing_error",
            None, None, httpx_error
        )

    # HTTPX did not produce usable HTML. Try the existing Selenium workflow.
    try:
        result = scrape_website(url, crawl_products=crawl_products)

        if not _is_useful_result(result):
            raise WebsiteAccessError(
                "Selenium opened the page but extracted no useful content.",
                "incomplete",
            )

        _write_access_log(
            db, website_id, "selenium", "success", None,
            result.get("url") or url,
            f"HTTPX attempt: {httpx_error}" if httpx_error else None,
        )

        result["access_method"] = "selenium"
        return result

    except Exception as error:
        message = str(error)
        lowered = message.lower()

        if "captcha" in lowered:
            status = "captcha"
        elif "login" in lowered or "sign in" in lowered:
            status = "login_required"
        elif "country_selection" in lowered or "human intervention" in lowered:
            status = "human_intervention_required"
        elif "timeout" in lowered or "timed out" in lowered:
            status = "timeout"
        elif "access_denied" in lowered or "access denied" in lowered or "403" in lowered:
            status = "blocked"
        else:
            status = "failed"

        _write_access_log(
            db, website_id, "selenium", status, None, url,
            f"{message}; HTTPX attempt: {httpx_error}" if httpx_error else message,
        )

        raise WebsiteAccessError(
            f"HTTPX and Selenium attempts failed. Selenium: {message}",
            status,
        ) from error