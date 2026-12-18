import json
import re
from urllib.parse import urldefrag, urljoin, urlparse, urlunparse

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait

from app.services.review_extractor import extract_reviews, has_review_widget


MAX_PRODUCTS_TO_CRAWL = 5
PAGE_LOAD_TIMEOUT = 45


def _normalise_url(url, base_url=None):
    """Resolve a URL and remove fragments such as #tabbed-customerreviews."""
    resolved = urljoin(base_url, url) if base_url else url
    resolved, _fragment = urldefrag(resolved)
    return resolved.strip()


def _is_http_url(url):
    parsed = urlparse(url)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def _same_host(url_a, url_b):
    """Only crawl links on the same hostname as the submitted website."""
    host_a = (urlparse(url_a).hostname or "").lower()
    host_b = (urlparse(url_b).hostname or "").lower()
    return bool(host_a and host_b and host_a == host_b)


def extract_internal_links(soup, page_url):
    """
    Discover unique, crawlable links on the same hostname as page_url.

    This function only discovers links. It does not request them; every
    discovered URL must still pass its own robots.txt and access checks.
    """
    excluded_extensions = {
        ".7z", ".avi", ".css", ".csv", ".doc", ".docx", ".eot",
        ".gif", ".ico", ".jpeg", ".jpg", ".js", ".json", ".m4a",
        ".m4v", ".mov", ".mp3", ".mp4", ".mpeg", ".mpg", ".pdf",
        ".png", ".ppt", ".pptx", ".rar", ".rss", ".svg", ".tar",
        ".tgz", ".ttf", ".txt", ".wav", ".webm", ".webp", ".woff",
        ".woff2", ".xls", ".xlsx", ".xml", ".zip",
    }
    excluded_path_segments = {
        "account", "accounts", "cart", "checkout", "login", "logout",
        "register", "signin", "signout",
    }

    links = []
    seen = set()
    source = urlparse(page_url)
    source_path = source.path.rstrip("/") or "/"
    source_url = urlunparse(source._replace(path=source_path, fragment=""))

    for anchor in soup.find_all("a", href=True):
        href = (anchor.get("href") or "").strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue

        target_url = _normalise_url(href, page_url)
        parsed = urlparse(target_url)

        if not _is_http_url(target_url) or not _same_host(page_url, target_url):
            continue
        if parsed.username or parsed.password:
            continue

        path = parsed.path.rstrip("/") or "/"
        normalised_target = urlunparse(parsed._replace(path=path, fragment=""))

        if normalised_target == source_url or normalised_target in seen:
            continue

        segments = {segment.lower() for segment in path.split("/") if segment}
        if segments.intersection(excluded_path_segments):
            continue

        suffix = path.lower().rsplit("/", 1)[-1]
        if any(suffix.endswith(extension) for extension in excluded_extensions):
            continue

        seen.add(normalised_target)
        links.append(normalised_target)

    return links


def _schema_types(value):
    schema_type = value.get("@type", []) if isinstance(value, dict) else []
    if isinstance(schema_type, str):
        return [schema_type]
    return schema_type if isinstance(schema_type, list) else []


def _walk_json_objects(value):
    """Yield dictionaries nested inside JSON-LD arrays and objects."""
    if isinstance(value, dict):
        yield value
        for child in value.values():
            if isinstance(child, (dict, list)):
                yield from _walk_json_objects(child)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, (dict, list)):
                yield from _walk_json_objects(child)


def extract_json_ld(soup):
    """Read valid JSON-LD blocks while safely ignoring malformed blocks."""
    objects = []

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_json = script.string or script.get_text()
        if not raw_json:
            continue

        try:
            data = json.loads(raw_json)
        except (json.JSONDecodeError, TypeError):
            continue

        objects.extend(_walk_json_objects(data))

    return objects


def extract_product_metadata(soup, page_url):
    """
    Extract Product schema fields when available.

    Best Buy's tested product page exposes Product JSON-LD containing
    name, description, image and URL. Other fields are optional.
    """
    product_objects = [
        obj for obj in extract_json_ld(soup)
        if "Product" in _schema_types(obj)
    ]

    if not product_objects:
        # Books to Scrape does not provide Product JSON-LD. Its product pages
        # expose the title, price, availability, rating and UPC in HTML.
        product_main = soup.select_one(".product_main")
        if not product_main:
            # Generic ecommerce fallback for product pages without Product
            # JSON-LD. Keep it gated by page classification so category cards
            # are never mistaken for one product.
            if detect_page_type(soup, page_url) != "product_page":
                return None

            def first_element(selectors):
                for selector in selectors:
                    element = soup.select_one(selector)
                    if element:
                        return element
                return None

            def element_value(element):
                if not element:
                    return None
                return (
                    element.get("content")
                    or element.get("value")
                    or element.get_text(" ", strip=True)
                    or None
                )

            name_element = first_element([
                "h1",
                "[itemprop='name']",
                "[data-testid*='product-title']",
                "[class*='sku-title']",
                "[class*='product-title']",
            ])
            name = element_value(name_element)
            if not name:
                return None

            description_element = first_element([
                "[itemprop='description']",
                "[data-testid*='description']",
                "[class*='product-description']",
                "[class*='productDescription']",
                "#description",
                ".description",
            ])
            description = element_value(description_element)

            price_element = first_element([
                "meta[property='product:price:amount']",
                "meta[itemprop='price']",
                "[itemprop='price']",
                "[data-testid*='price']",
                ".priceView-customer-price",
                "[class*='priceView']",
                "[class*='product-price']",
                ".price",
            ])
            price = element_value(price_element)

            availability_element = first_element([
                "[itemprop='availability']",
                "[data-testid*='availability']",
                "[class*='availability']",
                "[class*='fulfillment']",
            ])
            availability = element_value(availability_element)

            rating_element = first_element([
                "[itemprop='ratingValue']",
                "[aria-label*='out of 5']",
                "[aria-label*='stars']",
                "[class*='rating']",
            ])
            rating_text = (
                rating_element.get("content")
                or rating_element.get("aria-label")
                or rating_element.get_text(" ", strip=True)
                if rating_element else None
            )
            rating_match = re.search(
                r"([0-5](?:\.[0-9]+)?)", rating_text or ""
            )
            rating_value = rating_match.group(1) if rating_match else None

            brand_element = first_element([
                "[itemprop='brand']",
                "[data-testid*='brand']",
                "[class*='product-brand']",
            ])
            sku_element = first_element([
                "[itemprop='sku']",
                "[data-testid*='sku']",
                "[class*='sku']",
            ])

            image_elements = soup.select(
                "[class*='product-image'] img, "
                "[class*='productImage'] img, "
                "[class*='gallery'] img, "
                "[data-testid*='product-image'] img"
            )
            image_urls = []
            for image in image_elements:
                source = image.get("src") or image.get("data-src")
                if source:
                    image_url = _normalise_url(source, page_url)
                    if _is_http_url(image_url) and image_url not in image_urls:
                        image_urls.append(image_url)

            return {
                "name": name,
                "description": description,
                "brand": element_value(brand_element),
                "sku": element_value(sku_element),
                "mpn": None,
                "product_url": page_url,
                "images": image_urls,
                "price": price,
                "price_currency": None,
                "availability": availability,
                "rating_value": rating_value,
                "review_count": None,
            }

        name_element = product_main.find("h1")
        name = name_element.get_text(" ", strip=True) if name_element else None

        price_element = product_main.select_one(".price_color")
        availability_element = product_main.select_one(".availability")

        rating_value = None
        rating_element = product_main.select_one(".star-rating")
        if rating_element:
            rating_classes = rating_element.get("class", [])
            rating_map = {
                "One": 1, "Two": 2, "Three": 3, "Four": 4, "Five": 5
            }
            for class_name in rating_classes:
                if class_name in rating_map:
                    rating_value = rating_map[class_name]
                    break

        table_values = {}
        for row in soup.select("table.table-striped tr"):
            cells = row.find_all(["th", "td"], recursive=False)
            if len(cells) >= 2:
                key = cells[0].get_text(" ", strip=True).lower().replace(" ", "_")
                table_values[key] = cells[1].get_text(" ", strip=True)

        description_heading = soup.find(id="product_description")
        # Books to Scrape places the actual description in the paragraph
        # immediately following the Product Description heading.
        description_element = (
            description_heading.find_next_sibling("p")
            if description_heading else None
        )
        description = (
            description_element.get_text(" ", strip=True)
            if description_element else None
        )

        image_element = soup.select_one(".thumbnail img")
        image_urls = []
        if image_element and image_element.get("src"):
            image_urls.append(_normalise_url(image_element["src"], page_url))

        if not name:
            return None

        return {
            "name": name,
            "description": description,
            "brand": None,
            "sku": table_values.get("upc"),
            "mpn": None,
            "product_url": page_url,
            "images": image_urls,
            "price": (price_element.get_text(" ", strip=True) if price_element else None),
            "price_currency": "GBP",
            "availability": (availability_element.get_text(" ", strip=True) if availability_element else None),
            "rating_value": rating_value,
            "review_count": None,
            "product_type": table_values.get("product_type"),
            "price_including_tax": table_values.get("price_including_tax"),
            "price_excluding_tax": table_values.get("price_excluding_tax"),
            "number_of_reviews": table_values.get("number_of_reviews"),
        }

    product = product_objects[0]

    brand = product.get("brand")
    if isinstance(brand, dict):
        brand = brand.get("name")
    elif isinstance(brand, list):
        brand = ", ".join(
            item.get("name", "") if isinstance(item, dict) else str(item)
            for item in brand
        )

    images = product.get("image", [])
    if isinstance(images, str):
        images = [images]

    image_urls = []
    for image in images:
        if isinstance(image, dict):
            image = image.get("url") or image.get("contentUrl")
        if isinstance(image, str):
            image_url = _normalise_url(image, page_url)
            if _is_http_url(image_url) and image_url not in image_urls:
                image_urls.append(image_url)

    offers = product.get("offers")
    if isinstance(offers, list):
        offers = offers[0] if offers else None
    if not isinstance(offers, dict):
        offers = {}

    aggregate_rating = product.get("aggregateRating")
    if not isinstance(aggregate_rating, dict):
        aggregate_rating = {}

    product_url = product.get("url")
    if isinstance(product_url, dict):
        product_url = product_url.get("@id") or product_url.get("url")

    return {
        "name": product.get("name"),
        "description": product.get("description"),
        "brand": brand,
        "sku": product.get("sku"),
        "mpn": product.get("mpn"),
        "product_url": _normalise_url(product_url, page_url) if product_url else page_url,
        "images": image_urls,
        "price": offers.get("price"),
        "price_currency": offers.get("priceCurrency"),
        "availability": offers.get("availability"),
        "rating_value": aggregate_rating.get("ratingValue"),
        "review_count": (
            aggregate_rating.get("reviewCount")
            or aggregate_rating.get("ratingCount")
        )
    }


def _first_srcset_url(srcset):
    """Return the URL from the first srcset candidate, if present."""
    if not srcset:
        return None
    candidate = str(srcset).split(",")[0].strip()
    return candidate.split()[0] if candidate else None


def extract_images(soup, page_url):
    """
    Extract unique HTTP(S) image URLs, including common lazy-loading formats.

    Some websites put a transparent data URI in src while storing the real
    image in data-src/data-original. Check every candidate instead of
    accepting the first attribute and accidentally discarding the image.
    """
    images = []
    seen_urls = set()
    image_attributes = (
        "src",
        "data-src",
        "data-lazy-src",
        "data-original",
        "data-original-src",
        "data-image",
        "data-lazy",
    )
    srcset_attributes = ("srcset", "data-srcset", "data-lazy-srcset")

    for img in soup.find_all("img"):
        candidates = [img.get(name) for name in image_attributes]
        candidates.extend(
            _first_srcset_url(img.get(name))
            for name in srcset_attributes
        )

        image_url = None
        for candidate in candidates:
            if not candidate:
                continue
            candidate = str(candidate).strip()
            if not candidate or candidate.startswith(("data:", "blob:", "javascript:")):
                continue

            resolved = _normalise_url(candidate, page_url)
            if _is_http_url(resolved) and not resolved.lower().endswith(".svg"):
                image_url = resolved
                break

        if not image_url or image_url in seen_urls:
            continue

        seen_urls.add(image_url)

        caption = None
        figure = img.find_parent("figure")
        if figure:
            figcaption = figure.find("figcaption")
            if figcaption:
                caption = figcaption.get_text(" ", strip=True)

        images.append({
            "image_url": image_url,
            "alt_text": img.get("alt"),
            "caption": caption,
            "image_title": img.get("title")
        })

    return images


def detect_page_issue(html):
    page_text = BeautifulSoup(
        html, "html.parser"
    ).get_text(" ", strip=True).lower()

    issues = {
        "country_selection": [
            "choose a country",
            "select your country"
        ],
        "captcha": [            "verify you are human",
            "complete the captcha",
            "checking your browser"
        ],
        "browser_error": [
            "this site can't be reached",
            "this webpage is not available",
            "the webpage might be temporarily down",
            "err_http2_protocol_error",
            "err_name_not_resolved",
            "err_connection_timed_out",
            "err_connection_reset",
            "err_connection_refused",
            "dns_probe_finished",
            "err_address_unreachable"
        ],
        "access_denied": [
            "access denied",
            "request blocked"
        ]
    }

    for issue_type, messages in issues.items():
        if any(message in page_text for message in messages):
            return issue_type

    return None


def wait_for_human_intervention(driver, timeout=180):
    issue = detect_page_issue(driver.page_source)

    if not issue:
        return

    if issue in ["browser_error", "access_denied", "captcha"]:
        raise Exception(f"Website access failed or requires security review: {issue}")

    print("\n====================================")
    print(" HUMAN INTERVENTION REQUIRED")
    print("====================================")
    print(f"Detected issue: {issue}")
    print("Please interact with the open Chrome browser.")
    print("Complete the permitted manual action.")
    print("The scraper will continue automatically.")
    print("====================================\n")

    try:
        WebDriverWait(driver, timeout).until(
            lambda d: detect_page_issue(d.page_source) is None
        )
        print("Manual intervention completed!")
        print("Continuing website scraping...\n")
    except TimeoutException:
        raise Exception(
            f"Human intervention timed out after {timeout} seconds."
        )


def _is_category_url(url):
    """Recognise common Best Buy search/category URLs."""
    parsed = urlparse(url)
    path = (parsed.path or "").lower()
    query = (parsed.query or "").lower()

    return (
        "searchpage.jsp" in path
        or ("/site/" in path and ("?st=" in url.lower() or "search" in query))
    )


def _product_anchor_count(soup):
    """Count likely product-detail links across supported catalogue layouts."""
    best_buy_links = soup.select('a[href*="/product/"]')
    books_to_scrape_links = soup.select("article.product_pod h3 a[href]")
    return len(best_buy_links) + len(books_to_scrape_links)


def detect_page_type(soup, url):
    """Classify a page as a product, category, or general page."""
    page_text = soup.get_text(" ", strip=True).lower()

    product_schema = any(
        "Product" in _schema_types(obj)
        for obj in extract_json_ld(soup)
    )

    product_indicators = [
        "add to cart",
        "buy now",
        "product specifications",
        "about this product",
        "write a review",
        "customer reviews"
    ]
    product_score = sum(
        indicator in page_text for indicator in product_indicators
    )

    category_indicators = [
        "search results",
        "filters",
        "sort by",
        "get it fast",
        "products found",
        "shop all"
    ]
    category_score = sum(
        indicator in page_text for indicator in category_indicators
    )

    product_links = _product_anchor_count(soup)
    books_to_scrape_cards = soup.select("article.product_pod")

    # A Books to Scrape detail page has a .product_main block. It can also
    # contain an article.product_pod in the "recently viewed" section, so
    # identify the main product section before checking for catalogue cards.
    if soup.select_one(".product_main"):
        return "product_page"

    # Books to Scrape uses one article.product_pod element per catalogue item.
    # This structural signal is more reliable than generic page-text keywords.
    if len(books_to_scrape_cards) >= 1:
        return "category_page"

    # Product-detail URL paths are a useful supporting signal when a site
    # does not publish Product JSON-LD. Require an H1 and at least one
    # product-specific indicator to avoid classifying arbitrary URLs as products.
    product_path = (urlparse(url).path or "").lower()
    if (
        any(segment in product_path for segment in ("/product/", "/products/"))
        and soup.find("h1")
        and product_score >= 1
    ):
        return "product_page"

    # A product detail page has stronger evidence than a search URL.
    if product_schema or product_score >= 2:
        return "product_page"

    # Best Buy searchpage.jsp remains a category page even when its
    # product cards are rendered late or use changed CSS class names.
    if _is_category_url(url):
        return "category_page"

    if category_score >= 2 or product_links >= 3:
        return "category_page"

    return "general_website"


def _clean_product_name(link):
    """Prefer a product heading or image alt text over noisy card text."""
    heading = link.select_one(
        "h1, h2, h3, h4, [class*='product-title'], [data-testid*='title']"
    )
    if heading:
        name = heading.get("title") or heading.get_text(" ", strip=True)
        if name.strip():
            return name.strip()

    image = link.find("img")
    if image and image.get("alt", "").strip():
        return image["alt"].strip()

    return link.get_text(" ", strip=True)


def extract_product_links(soup, page_url):
    """
    Extract unique same-site Best Buy product URLs.

    Prefer the known product-card selector, then fall back to any anchor
    whose URL points to a Best Buy /product/ page. The fallback handles
    changes to Best Buy's front-end CSS classes.
    """
    products = []
    seen_urls = set()

    # Books to Scrape catalogue cards. Their product links are relative URLs,
    # and the full book title is stored in the anchor's title attribute.
    for card in soup.select("article.product_pod"):
        link = card.select_one("h3 a[href]")
        if not link:
            continue

        href = link.get("href")
        if not href:
            continue

        product_url = _normalise_url(href, page_url)
        if not _is_http_url(product_url) or not _same_host(page_url, product_url):
            continue
        if product_url in seen_urls:
            continue

        product_name = (
            link.get("title")
            or link.get_text(" ", strip=True)
            or ""
        ).strip()
        if not product_name:
            continue

        seen_urls.add(product_url)
        products.append({"name": product_name, "url": product_url})

    # Existing Best Buy product-card extraction remains supported.
    preferred_links = soup.select("a.product-list-item-link")
    fallback_links = soup.select('a[href*="/product/"]')

    # Preserve preferred card order, then include any product links missed
    # by the original class selector.
    candidate_links = preferred_links + [
        link for link in fallback_links if link not in preferred_links
    ]

    for link in candidate_links:
        href = link.get("href")
        if not href:
            continue

        product_url = _normalise_url(href, page_url)
        parsed = urlparse(product_url)

        if not _is_http_url(product_url):
            continue
        if not _same_host(page_url, product_url):
            continue
        if "/product/" not in parsed.path.lower():
            continue
        if product_url in seen_urls:
            continue

        title_element = link.select_one(
            "h3.product-title, h1, h2, h3, h4, "
            "[class*='product-title'], [data-testid*='title']"
        )

        if title_element:
            product_name = (
                title_element.get("title")
                or title_element.get_text(" ", strip=True)
            )
        else:
            product_name = _clean_product_name(link)

        # Avoid retaining generic navigation labels as product names.
        if not product_name or len(product_name.strip()) < 5:
            image = link.find("img")
            product_name = image.get("alt", "").strip() if image else ""

        if not product_name or len(product_name.strip()) < 5:
            continue

        seen_urls.add(product_url)
        products.append({
            "name": product_name.strip(),
            "url": product_url
        })

    return products


def wait_for_category_content(driver, timeout=30):
    """
    Wait for dynamically rendered category product links after the user
    completes Best Buy's country-selection prompt.
    """
    try:
        WebDriverWait(driver, timeout).until(
            lambda d: _product_anchor_count(
                BeautifulSoup(d.page_source, "html.parser")
            ) > 0
        )
        print("Category product links are now present in the page.")
    except TimeoutException:
        print(
            "Timed out waiting for product links. "
            "Continuing with the HTML currently available."
        )

    return driver.page_source


def validate_page(html, current_url):
    issue = detect_page_issue(html)
    if issue:
        raise Exception(
            f"Website could not be scraped. Detected: {issue}. URL: {current_url}"
        )



REVIEW_CARD_WAIT_SELECTORS = (
    ".jdgm-rev, .yotpo-review, .bv-content-item, li.review, "
    ".woocommerce-review, [data-hook='review'], "
    "[data-testid*='review-card'], [data-review-id], "
    ".review-card, .customer-review"
)


def wait_for_review_widget(driver, html, timeout=12):
    """
    Wait for a detected third-party review widget to populate its review cards.

    HTTP document readiness does not guarantee that widgets loaded by a
    separate JavaScript request have finished rendering.
    """
    if not has_review_widget(html):
        return html

    try:
        WebDriverWait(driver, timeout).until(
            lambda current_driver: current_driver.execute_script(
                """
                const selectors = arguments[0];
                const hasCards = document.querySelector(selectors) !== null;
                const bodyText = (document.body?.innerText || '').toLowerCase();
                const explicitlyEmpty =
                    bodyText.includes('no reviews') ||
                    bodyText.includes('be the first to review');
                return hasCards || explicitlyEmpty;
                """,
                REVIEW_CARD_WAIT_SELECTORS,
            )
        )
    except (TimeoutException, WebDriverException):
        print(
            "Review widget was detected, but no review cards appeared "
            f"within {timeout} seconds. Continuing with available HTML."
        )

    return driver.page_source

def extract_page_data(html, page_url):
    """Extract common page content plus structured product metadata."""
    soup = BeautifulSoup(html, "html.parser")

    page_type = detect_page_type(soup, page_url)
    product_metadata = extract_product_metadata(soup, page_url)
    images = extract_images(soup, page_url)
    reviews = extract_reviews(soup, page_url)
    review_widget_detected = has_review_widget(html)
    internal_links = extract_internal_links(soup, page_url)

    # Keep structured metadata and images already extracted before cleanup.
    title = soup.title.get_text(strip=True) if soup.title else None

    meta = soup.find("meta", attrs={"name": "description"})
    description = meta.get("content") if meta else None

    h1 = soup.find("h1")
    main_heading = h1.get_text(" ", strip=True) if h1 else None

    headings = list(dict.fromkeys(
        heading.get_text(" ", strip=True)
        for heading in soup.find_all(["h1", "h2", "h3"])
        if heading.get_text(strip=True)
    ))

    # Prefer a real content container. Books to Scrape does not use a <main>
    # element: its catalogue content is inside the Bootstrap content column,
    # while the category menu lives in a separate sidebar.
    content_root = None
    for selector in (
        "main",
        '[role="main"]',
        "#main-content",
        ".main-content",
        "#content_inner",
        "#content",
        ".page-content",
        ".col-sm-8.col-md-9",
    ):
        content_root = soup.select_one(selector)
        if content_root:
            break

    if content_root is None:
        content_root = soup.body or soup

    # Remove interface and navigation elements from the selected content area.
    # Keep product cards and their descriptive text intact.
    unwanted_content_selectors = (
        "script",
        "style",
        "noscript",
        "template",
        "nav",
        "header",
        "footer",
        "aside",
        "form",
        '[role="navigation"]',
        '[aria-label*="navigation" i]',
        ".side_categories",
        ".breadcrumb",
        ".navbar",
        ".site-navigation",
        ".main-navigation",
        ".sidebar",
        '[class*="sidebar"]',
        '[id*="sidebar"]',
        ".pager",
        ".pagination",
        "button",
        '[role="button"]',
        "input",
        "select",
        "textarea",
    )
    for element in content_root.select(", ".join(unwanted_content_selectors)):
        element.decompose()

    content_lines = []
    raw_content = content_root.get_text("\n", strip=True)
    for raw_line in raw_content.splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue

        # Remove only consecutive duplicates. Repeated values elsewhere
        # may be meaningful (for example, identical prices on different cards).
        if not content_lines or line != content_lines[-1]:
            content_lines.append(line)

    content = "\n".join(content_lines)

    if product_metadata:
        if not description:
            description = product_metadata.get("description")
        if not main_heading:
            main_heading = product_metadata.get("name")

        structured_description = product_metadata.get("description")
        if structured_description and structured_description not in content:
            content = (
                structured_description + ("\n" + content if content else "")
            )

    return {
        "title": title,
        "main_heading": main_heading,
        "description": description,
        "headings": headings,
        "content": content,
        "images": images,
        "reviews": reviews,
        "review_widget_detected": review_widget_detected,
        "internal_links": internal_links,
        "page_type": page_type,
        "product_metadata": product_metadata
    }

def _is_meaningful_product_page(page_data, current_url):
    """Prevent Chrome error pages or empty pages from being marked successful."""
    title = (page_data.get("title") or "").strip()
    heading = (page_data.get("main_heading") or "").strip()
    metadata = page_data.get("product_metadata")
    content = (page_data.get("content") or "").strip()

    host = (urlparse(current_url).hostname or "").lower()
    title_is_only_host = title.lower() in {
        host,
        host.removeprefix("www.")
    }

    has_product_identity = bool(
        (metadata and metadata.get("name"))
        or heading
    )

    return (
        page_data.get("page_type") == "product_page"
        and has_product_identity
        and not title_is_only_host
        and bool(content or (metadata and metadata.get("description")))
    )


def _navigate_with_timeout(driver, target_url, label="page"):
    """
    Start navigation without blocking on every image/analytics request.

    Chrome's normal page-load wait can leave the WebDriver renderer command
    blocked for a long time on JavaScript-heavy commerce sites. The driver is
    configured with page_load_strategy="none"; this function then performs a
    bounded explicit wait for an interactive document and returns the HTML
    currently available. It deliberately does not call window.stop(), because
    that command can itself hang when the renderer is unresponsive.
    """
    driver.set_page_load_timeout(20)

    try:
        driver.get(target_url)
    except TimeoutException:
        print(
            f"Navigation command timed out for {label}. "
            "Checking whether the page has usable content..."
        )
    except WebDriverException as navigation_error:
        print(f"Navigation warning for {label}: {navigation_error}")

    target_parts = urlparse(target_url)
    target_path = (target_parts.path or "/").rstrip("/") or "/"

    def target_document_is_ready(current_driver):
        current_parts = urlparse(current_driver.current_url)
        current_path = (current_parts.path or "/").rstrip("/") or "/"
        same_target = (
            (current_parts.hostname or "").lower()
            == (target_parts.hostname or "").lower()
            and current_path == target_path
        )
        ready_state = current_driver.execute_script(
            "return document.readyState"
        )
        return same_target and ready_state in ("interactive", "complete")

    try:
        WebDriverWait(driver, 12).until(target_document_is_ready)
    except Exception:
        print(
            f"Warning: {label} did not reach an interactive document at the "
            "requested URL within 12 seconds."
        )

    try:
        html = driver.page_source
    except Exception as page_error:
        print(f"Could not read HTML for {label}: {page_error}")
        return ""

    print(
        f"Navigation inspection for {label}: "
        f"URL={driver.current_url}, HTML characters={len(html)}"
    )
    return html


def _print_product_page_diagnostics(driver, html):
    """Print safe, concise diagnostics when product extraction fails."""
    try:
        current_url = driver.current_url
        title = driver.title
    except Exception:
        current_url = "<unavailable>"
        title = "<unavailable>"

    soup = BeautifulSoup(html or "", "html.parser")
    h1 = soup.find("h1")
    h1_text = h1.get_text(" ", strip=True) if h1 else "<no h1 found>"
    product_schema_count = sum(
        1 for obj in extract_json_ld(soup)
        if "Product" in _schema_types(obj)
    )
    issue = detect_page_issue(html or "")

    print("--- Product page diagnostics ---")
    print(f"Current URL: {current_url}")
    print(f"Browser title: {title}")
    print(f"HTML characters: {len(html or '')}")
    print(f"H1: {h1_text[:250]}")
    print(f"Product JSON-LD objects: {product_schema_count}")
    print(f"Detected page issue: {issue or 'none'}")
    print("-------------------------------")


def _click_product_link_from_category(
    driver,
    product_url,
    category_url=None,
    timeout=25,
):
    """
    Open a product from its rendered category card.

    Prefer the visible, accessible product-title link over decorative image
    links. Use Selenium's native click so normal pointer events and the site's
    click handlers run. This does not bypass site restrictions.
    """
    current_page_type = detect_page_type(
        BeautifulSoup(driver.page_source, "html.parser"),
        driver.current_url,
    )

    if current_page_type != "category_page":
        if not category_url:
            return {
                "success": False,
                "reason": "Browser is not on a category page and no category URL was supplied.",
                "current_url": driver.current_url,
                "page_type": current_page_type,
            }

        print("Reloading the original category page before product-link fallback...")
        _navigate_with_timeout(
            driver,
            category_url,
            label="category page before product-link fallback",
        )
        wait_for_human_intervention(driver, timeout=180)
        wait_for_category_content(driver, timeout=30)

        current_page_type = detect_page_type(
            BeautifulSoup(driver.page_source, "html.parser"),
            driver.current_url,
        )
        if current_page_type != "category_page":
            return {
                "success": False,
                "reason": "The original category page did not return after reload.",
                "current_url": driver.current_url,
                "page_type": current_page_type,
            }

    original_handles = list(driver.window_handles)

    # Return the index of the best matching anchor in document order.
    # Best Buy can render multiple anchors for one product: a decorative
    # image-only anchor (aria-hidden/tabindex=-1), plus an accessible title
    # link. The old implementation always clicked matches[0].
    click_result = driver.execute_script(
        """
        const requested = new URL(arguments[0], window.location.href);
        const normalisePath = (value) => value.replace(/\\/$/, "");
        const anchors = Array.from(document.querySelectorAll("a[href]"));
        const matches = [];

        anchors.forEach((anchor, index) => {
            try {
                const candidate = new URL(anchor.href, window.location.href);
                if (
                    candidate.hostname === requested.hostname &&
                    normalisePath(candidate.pathname) ===
                        normalisePath(requested.pathname)
                ) {
                    const text = (anchor.innerText || "").trim();
                    const ariaLabel = (anchor.getAttribute("aria-label") || "").trim();
                    const ariaHidden =
                        (anchor.getAttribute("aria-hidden") || "").toLowerCase() === "true";
                    const tabIndex = anchor.getAttribute("tabindex");
                    const visible = anchor.getClientRects().length > 0;
                    const hasProductTitle =
                        /product.?title|title/i.test(
                            anchor.getAttribute("data-testid") || ""
                        ) ||
                        Boolean(anchor.querySelector(
                            '[data-testid*="product-title"], [class*="product-title"]'
                        ));
                    const imageOnly =
                        !text && !ariaLabel &&
                        Boolean(anchor.querySelector("img")) &&
                        !anchor.querySelector(
                            '[data-testid*="product-title"], [class*="product-title"]'
                        );

                    let score = 0;
                    if (visible) score += 20;
                    if (!ariaHidden) score += 40;
                    if (tabIndex !== "-1") score += 20;
                    if (text) score += 50;
                    if (ariaLabel) score += 25;
                    if (hasProductTitle) score += 100;
                    if (imageOnly) score -= 100;
                    if (ariaHidden || tabIndex === "-1") score -= 1000;

                    matches.push({
                        index,
                        href: anchor.href,
                        text: text.slice(0, 160),
                        ariaLabel: ariaLabel.slice(0, 160),
                        ariaHidden,
                        tabIndex,
                        visible,
                        imageOnly,
                        hasProductTitle,
                        score,
                        target: anchor.getAttribute("target"),
                        className: String(anchor.className || "").slice(0, 160),
                        html: anchor.outerHTML.slice(0, 900)
                    });
                }
            } catch (_) {
                // Ignore malformed anchors and continue inspecting the page.
            }
        });

        const productCandidates = anchors
            .filter((anchor) => {
                try {
                    const candidate = new URL(anchor.href, window.location.href);
                    return candidate.hostname === requested.hostname &&
                           candidate.pathname.toLowerCase().includes("/product/");
                } catch (_) {
                    return false;
                }
            })
            .slice(0, 8)
            .map((anchor) => ({
                href: anchor.href,
                text: (anchor.innerText || anchor.getAttribute("aria-label") || "")
                    .trim().slice(0, 160),
                target: anchor.getAttribute("target"),
                className: String(anchor.className || "").slice(0, 160)
            }));

        if (!matches.length) {
            return {
                found: false,
                requestedUrl: requested.href,
                requestedPath: requested.pathname,
                totalAnchors: anchors.length,
                productCandidates
            };
        }

        const eligible = matches
            .filter((item) => item.visible && !item.ariaHidden && item.tabIndex !== "-1")
            .sort((left, right) => right.score - left.score);
        const selected = eligible[0] || null;

        return {
            found: true,
            matchCount: matches.length,
            matches: matches.map(({ html, ...item }) => item),
            selectedIndex: selected ? selected.index : null,
            selected: selected ? {
                ...selected,
                parentHtml: anchors[selected.index].parentElement
                    ? anchors[selected.index].parentElement.outerHTML.slice(0, 1400)
                    : null
            } : null,
            productCandidates
        };
        """,
        product_url,
    )

    print("--- Product link match diagnostics ---")
    print(f"Requested product URL: {product_url}")
    print(f"Browser URL before click: {driver.current_url}")
    print(f"Anchor found: {click_result.get('found', False)}")

    if not click_result.get("found"):
        print(f"Anchors inspected: {click_result.get('totalAnchors', 0)}")
        print(f"Similar product-link candidates: {click_result.get('productCandidates', [])}")
        print("--------------------------------------")
        return {
            "success": False,
            "reason": "No rendered anchor matched the requested product hostname and path.",
            "diagnostics": click_result,
            "current_url": driver.current_url,
        }

    selected = click_result.get("selected")
    selected_index = click_result.get("selectedIndex")
    print(f"Matching anchors: {click_result.get('matchCount')}")
    print(f"All matching anchor diagnostics: {click_result.get('matches', [])}")
    print(f"Selected interactive anchor: {selected}")
    if selected_index is None:
        return {
            "success": False,
            "reason": "Matching product anchors were found, but none was visible and interactive.",
            "diagnostics": click_result,
            "current_url": driver.current_url,
        }

    try:
        # Re-query and click the matching anchor inside one browser-side
        # JavaScript operation. This avoids Selenium's stale-element race:
        # Best Buy can re-render its product cards between DOM inspection and
        # find_elements()/click().
        click_action = driver.execute_script(
            """
            const requested = new URL(arguments[0], window.location.href);
            const normalisePath = (value) => value.replace(/\\/$/, "");
            const anchors = Array.from(document.querySelectorAll("a[href]"));
            const eligible = anchors.filter((anchor) => {
                try {
                    const candidate = new URL(anchor.href, window.location.href);
                    return candidate.hostname === requested.hostname &&
                        normalisePath(candidate.pathname) === normalisePath(requested.pathname) &&
                        anchor.getClientRects().length > 0 &&
                        anchor.getAttribute("aria-hidden") !== "true" &&
                        anchor.getAttribute("tabindex") !== "-1";
                } catch (_) {
                    return false;
                }
            });
            eligible.sort((a, b) => {
                const score = (anchor) => {
                    const text = (anchor.innerText || "").trim();
                    const title = anchor.querySelector(
                        '[class*="product-title"], [data-testid*="product-title"]'
                    );
                    return (text ? 50 : 0) + (title ? 100 : 0);
                };
                return score(b) - score(a);
            });
            if (!eligible.length) {
                return {clicked: false, reason: "Matching interactive anchor disappeared before click."};
            }
            const anchor = eligible[0];
            anchor.scrollIntoView({block: "center"});
            anchor.click();
            return {
                clicked: true,
                href: anchor.href,
                text: (anchor.innerText || "").trim().slice(0, 160)
            };
            """,
            product_url,
        )
        click_result["clickAction"] = click_action
        click_result["clickTriggered"] = bool(
            isinstance(click_action, dict) and click_action.get("clicked")
        )
        if not click_result["clickTriggered"]:
            raise WebDriverException(
                (click_action or {}).get("reason", "Browser-side product link click failed.")
            )
        print("Clicked the freshly located product anchor in the browser.")
    except TimeoutException:
        # A navigation wait timeout can occur after the click has been accepted.
        click_result["clickTriggered"] = True
        click_result["clickWaitTimedOut"] = True
        print("Product-link click wait timed out; checking the resulting page.")
    except WebDriverException as click_error:
        click_result["clickTriggered"] = False
        click_result["clickError"] = str(click_error)
        return {
            "success": False,
            "reason": "Browser-side product link click failed: " + str(click_error),
            "diagnostics": click_result,
            "current_url": driver.current_url,
        }

    try:
        WebDriverWait(driver, timeout).until(
            lambda current_driver: (
                len(current_driver.window_handles) > len(original_handles)
                or detect_page_type(
                    BeautifulSoup(current_driver.page_source, "html.parser"),
                    current_driver.current_url,
                ) == "product_page"
            )
        )
    except TimeoutException:
        pass

    new_handles = [
        handle for handle in driver.window_handles
        if handle not in original_handles
    ]
    if new_handles:
        driver.switch_to.window(new_handles[-1])

    final_url = driver.current_url
    final_page_type = detect_page_type(
        BeautifulSoup(driver.page_source, "html.parser"),
        final_url,
    )

    if final_page_type == "product_page":
        print(f"Product link click succeeded. Final URL: {final_url}")
        return {
            "success": True,
            "final_url": final_url,
            "page_type": final_page_type,
            "new_tab_opened": bool(new_handles),
            "diagnostics": click_result,
        }

    try:
        final_title = driver.title
    except WebDriverException:
        final_title = "<unavailable>"

    failure = {
        "success": False,
        "reason": "The selected product link was clicked, but the browser did not reach a product page before the timeout.",
        "requested_url": product_url,
        "final_url": final_url,
        "final_title": final_title,
        "final_page_type": final_page_type,
        "window_handles_before": original_handles,
        "window_handles_after": list(driver.window_handles),
        "new_tab_opened": bool(new_handles),
        "anchor": click_result,
    }

    print("--- Product link click outcome ---")
    print(f"Final browser URL: {final_url}")
    print(f"Final browser title: {final_title}")
    print(f"Final page type: {final_page_type}")
    print(f"Window handles before click: {original_handles}")
    print(f"Window handles after click: {list(driver.window_handles)}")
    print("----------------------------------")
    return failure

def scrape_product_pages(
    driver,
    products,
    category_url,
    limit=MAX_PRODUCTS_TO_CRAWL
):
    """
    Visit a bounded number of product pages.

    First use the visible product link from the rendered category page to
    preserve the site's browser session and client-side navigation behavior.
    Use direct navigation only if the normal product-link click fails.
    """
    product_details = []
    selected_products = products[:limit]

    print("\n========== AUTOMATIC PRODUCT PAGE CRAWLING ==========")
    print(f"Products found: {len(products)}")
    print(f"Products selected for crawling: {len(selected_products)}")

    for index, product in enumerate(selected_products, start=1):
        product_url = product["url"]
        product_name = product["name"]

        print(f"\n[{index}/{len(selected_products)}] Opening: {product_name}")
        print(f"Product URL: {product_url}")

        if not _same_host(category_url, product_url):
            message = "Skipped: product link is not on the original website host."
            print(message)
            product_details.append({**product, "scrape_error": message})
            continue

        try:
            # The browser is already on the category page. Open the visible,
            # accessible product-card link first so the site's session and
            # client-side navigation handlers are preserved. Direct navigation
            # is only a fallback if the normal link click does not work.
            click_outcome = _click_product_link_from_category(
                driver,
                product_url,
                category_url=category_url,
                timeout=25,
            )

            if not click_outcome.get("success"):
                print(
                    "Product-card navigation did not reach the detail page. "
                    "Trying direct navigation as a fallback..."
                )
                html = _navigate_with_timeout(
                    driver, product_url, label=f"product {index} direct fallback"
                )
                wait_for_human_intervention(driver, timeout=180)
                html = wait_for_dynamic_content(driver, timeout=20)

                current_url = _normalise_url(driver.current_url)
                page_data = extract_page_data(html, current_url)

                if page_data.get("page_type") != "product_page":
                    raise Exception(
                        "Product navigation failed through both the rendered "
                        "category link and direct navigation. Link-click details: "
                        + click_outcome.get("reason", "Unknown link-click failure.")
                        + " Diagnostics: "
                        + json.dumps(click_outcome, ensure_ascii=False, default=str)
                    )

            wait_for_human_intervention(driver, timeout=180)
            html = wait_for_product_content(driver, timeout=25)
            html = wait_for_review_widget(driver, html)
            current_url = _normalise_url(driver.current_url)

            if not _same_host(category_url, current_url):
                raise Exception(
                    "The product page redirected to a different website host."
                )

            html = driver.page_source
            validate_page(html, current_url)
            page_data = extract_page_data(html, current_url)

            if not _is_meaningful_product_page(page_data, current_url):
                raise Exception(
                    "The page loaded, but meaningful product details were not found. "
                    "It will not be counted as a successful product scrape."
                )

            product_details.append({
                **product,
                "url": current_url,
                **page_data
            })

            print("Product page scraped successfully.")
            print(f"Title: {page_data['title']}")
            print(f"Product name: {page_data['main_heading']}")
            print(f"Internal links: {len(page_data['internal_links'])}")
            print(f"Images: {len(page_data['images'])}")
            print(f"Reviews extracted: {len(page_data['reviews'])}")

        except Exception as error:
            error_message = str(error)
            print(f"Could not scrape this product: {error_message}")
            try:
                diagnostic_html = driver.page_source
            except Exception:
                diagnostic_html = ""
            _print_product_page_diagnostics(driver, diagnostic_html)
            product_details.append({
                **product,
                "scrape_error": error_message
            })

            if (
                "HTTPConnectionPool" in error_message
                or "Read timed out" in error_message
                or "MaxRetryError" in error_message
            ):
                print(
                    "ChromeDriver communication appears stalled. "
                    "Stopping further product attempts in this session."
                )
                break

    successful = sum(
        1 for item in product_details if "scrape_error" not in item
    )
    failed = len(product_details) - successful

    print("\n========== PRODUCT CRAWLING SUMMARY ==========")
    print(f"Successfully scraped: {successful}")
    print(f"Failed or skipped: {failed}")

    return product_details


def wait_for_product_content(driver, timeout=25):
    """
    Wait for a real product-detail DOM, not merely a non-empty page shell.

    Category pages and skeleton loaders can contain plenty of body text while
    the product detail itself is still unavailable. Require the product URL,
    an H1, and product-specific page signals before extraction continues.
    """
    try:
        WebDriverWait(driver, timeout).until(
            lambda current_driver: detect_page_type(
                BeautifulSoup(current_driver.page_source, "html.parser"),
                current_driver.current_url,
            ) == "product_page"
            and BeautifulSoup(
                current_driver.page_source, "html.parser"
            ).find("h1") is not None
        )
        print("Product detail content is present.")
    except TimeoutException:
        print(
            "Timed out waiting for product-specific content. "
            "The currently rendered HTML will be inspected, but an empty "
            "skeleton page will not be counted as a successful scrape."
        )

    return driver.page_source


def wait_for_dynamic_content(driver, timeout=25):
    """Wait briefly for JavaScript-rendered body text or common content cards."""
    try:
        WebDriverWait(driver, timeout).until(
            lambda d: d.execute_script(
                """
                const bodyText = document.body ? document.body.innerText.trim() : '';
                const quoteCards = document.querySelectorAll('.quote .text').length;
                return quoteCards > 0 || bodyText.length >= 80;
                """
            )
        )
        print("Dynamic page content is present.")
    except TimeoutException:
        print(
            "Timed out waiting for dynamic content. "
            "Continuing with the page HTML currently available."
        )

    return driver.page_source


def scrape_website(
    url: str,
    crawl_products: bool = True,
    product_urls=None,
    progress_callback=None,
):
    options = Options()

    # Return from driver.get() promptly. Explicit waits below decide when
    # category/product content is actually usable instead of waiting for every
    # image, analytics call, or third-party resource.
    options.page_load_strategy = "none"

    # Visible browser allows permitted manual interaction when required.
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    # Best Buy product pages failed in standard Selenium Chrome with
    # ERR_HTTP2_PROTOCOL_ERROR in the tested environment. Disabling HTTP/2
    # allowed the same product URL to load successfully in our comparison.
    options.add_argument("--disable-http2")

    driver = None

    def emit(event_type, message, details=None):
        if progress_callback:
            try:
                progress_callback(event_type, message, details or {})
            except Exception:
                pass

    try:
        emit("browser_starting", "Starting Selenium browser extraction.", {"headless": False})
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
        driver.set_script_timeout(20)

        emit("browser_navigating", "Opening the website in Selenium.", {"url": url})
        print(f"\nOpening website: {url}")
        _navigate_with_timeout(driver, url, label="category page")

        wait_for_human_intervention(driver, timeout=180)

        # The document can be ready before client-side JavaScript inserts
        # the actual page content. Wait for meaningful rendered content, then
        # check again for country-selection prompts that appeared after the
        # first navigation response.
        wait_for_dynamic_content(driver, timeout=25)
        wait_for_human_intervention(driver, timeout=180)

        # Country selection can reload Best Buy's page asynchronously.
        # Wait for its search-result product anchors before classifying it.
        if _is_category_url(driver.current_url):
            html = wait_for_category_content(driver, timeout=30)
        else:
            html = driver.page_source

        current_url = _normalise_url(driver.current_url)
        validate_page(html, current_url)
        soup = BeautifulSoup(html, "html.parser")

        page_type = detect_page_type(soup, current_url)
        print(f"\nDetected Page Type: {page_type}")
        print(
            "Product-link candidates in HTML: "
            f"{_product_anchor_count(soup)}"
        )

        products = (
            extract_product_links(soup, current_url)
            if page_type == "category_page"
            else []
        )

        print(f"Product links extracted: {len(products)}")

        if page_type == 'product_page':
            html = wait_for_review_widget(driver, html)
            soup = BeautifulSoup(html, 'html.parser')

        page_data = extract_page_data(html, current_url)
        emit("browser_extracted", "Rendered page content extracted.", {
            "url": current_url,
            "title": page_data.get("title"),
            "headings": (page_data.get("headings") or [])[:20],
            "images_found": len(page_data.get("images") or []),
            "products_found": len(products),
            "reviews_found": len(page_data.get("reviews") or []),
        })

        product_details = []
        if crawl_products and page_type == "category_page" and products:
            products_to_crawl = products
            if product_urls is not None:
                allowed_product_urls = set(product_urls)
                products_to_crawl = [
                    product for product in products
                    if product.get("url") in allowed_product_urls
                ]

            product_details = scrape_product_pages(
                driver=driver,
                products=products_to_crawl,
                category_url=current_url,
                limit=MAX_PRODUCTS_TO_CRAWL
            )

        successful_products = sum(
            1 for item in product_details if "scrape_error" not in item
        )

        return {
            "url": current_url,
            **page_data,
            "products": products,
            "product_details": product_details,
            "products_scraped": successful_products,
            "products_failed": len(product_details) - successful_products
        }

    except Exception as error:
        raise Exception(f"Scraping failed: {str(error)}")

    finally:
        if driver:
            try:
                driver.quit()
            except Exception as quit_error:
                # A timed-out renderer can leave ChromeDriver unresponsive.
                # Do not hide the original scraping result/error during cleanup.
                print(f"Warning: ChromeDriver did not shut down cleanly: {quit_error}")
                try:
                    driver.service.stop()
                except Exception as stop_error:
                    print(f"Warning: could not stop ChromeDriver service: {stop_error}")