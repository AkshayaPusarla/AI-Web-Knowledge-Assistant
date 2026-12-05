import json
import re


def _type_names(value):
    """Normalise schema.org @type values to their final type names."""
    values = value if isinstance(value, list) else [value]
    names = set()
    for item in values:
        if isinstance(item, str):
            names.add(item.rsplit("/", 1)[-1].rsplit("#", 1)[-1])
    return names


def _text(element):
    if element is None:
        return None
    # Review widgets often store values in attributes instead of visible text.
    value = (
        element.get("content")
        or element.get("datetime")
        or element.get("data-content")
        or element.get("data-rating")
        or element.get("data-score")
        or element.get("aria-label")
        or element.get("title")
    )
    if value is None:
        value = element.get_text(" ", strip=True)
    value = str(value).strip()
    return value or None


def _first_text(container, selectors):
    for selector in selectors:
        element = container.select_one(selector)
        value = _text(element)
        if value:
            return value
    return None


def _rating_from_container(container):
    rating = (
        container.get("data-rating")
        or container.get("data-score")
        or container.get("data-rating-value")
    )
    if rating is None:
        rating = _first_text(container, [
            '[itemprop="ratingValue"]',
            '[data-testid*="rating"]',
            '[data-hook="review-star-rating"]',
            '[aria-label*="out of"]',
            '[class*="rating-value"]',
            '[class*="ratingValue"]',
            '[class*="review-rating"]',
            '[class*="review__rating"]',
            '[class*="review-stars"]',
            '[class*="rating-stars"]',
            '.bv-rating-stars',
            '.star-rating',
        ])
    if rating is None:
        return None

    # Avoid accidentally interpreting years or unrelated numbers as ratings.
    match = re.search(r"(?<!\d)([0-5](?:\.\d+)?)(?:\s*/\s*5|\s+out of\s+5)?", rating, re.I)
    if not match:
        return None
    try:
        value = float(match.group(1))
    except ValueError:
        return None
    return value if 0 <= value <= 5 else None


def _normalise_author(author):
    if isinstance(author, dict):
        return author.get("name")
    if isinstance(author, list):
        names = [_normalise_author(item) for item in author]
        names = [name for name in names if name]
        return ", ".join(str(name) for name in names) or None
    if author is None:
        return None
    return str(author).strip() or None



REVIEW_WIDGET_MARKERS = (
    "jdgm", "judgeme", "yotpo", "bazaarvoice", "bv-content",
    "stamped", "loox", "okendo", "reviews.io",
    "shopify-product-reviews", "review-widget", "reviews-widget",
)


def has_review_widget(html):
    """Detect common third-party review widgets that may render after page load."""
    lowered = (html or "").lower()
    return any(marker in lowered for marker in REVIEW_WIDGET_MARKERS)

def extract_reviews(soup, page_url):
    """
    Extract individual reviews from structured data and review elements
    already present in the downloaded/rendered HTML.

    Aggregate product ratings are intentionally not converted into reviews.
    The function does not invent review text or bypass login/CAPTCHA controls.
    """
    reviews = []
    seen_reviews = set()

    def add_review(reviewer_name=None, rating=None, review_text=None, review_date=None):
        if not isinstance(review_text, str):
            return
        review_text = review_text.strip()
        if not review_text:
            return

        reviewer_name = _normalise_author(reviewer_name)
        key = (reviewer_name or "", review_text)
        if key in seen_reviews:
            return
        seen_reviews.add(key)

        if isinstance(rating, dict):
            rating = rating.get("ratingValue")
        try:
            rating = float(rating) if rating not in (None, "") else None
        except (TypeError, ValueError):
            rating = None

        reviews.append({
            "reviewer_name": reviewer_name,
            "rating": rating,
            "review_text": review_text,
            "review_date": review_date,
            "source_url": page_url,
        })

    def process_jsonld(data):
        if isinstance(data, list):
            for item in data:
                process_jsonld(item)
            return

        if not isinstance(data, dict):
            return

        if "Review" in _type_names(data.get("@type")):
            review_rating = data.get("reviewRating")
            if isinstance(review_rating, dict):
                review_rating = review_rating.get("ratingValue")
            add_review(
                reviewer_name=data.get("author"),
                rating=review_rating,
                review_text=data.get("reviewBody"),
                review_date=data.get("datePublished"),
            )

        # Traverse @graph and nested Product/Review structures.
        for value in data.values():
            if isinstance(value, (dict, list)):
                process_jsonld(value)

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        raw_json = script.string or script.get_text()
        if not raw_json:
            continue
        try:
            process_jsonld(json.loads(raw_json))
        except (json.JSONDecodeError, TypeError):
            continue

    # Schema.org microdata: one element per individual Review.
    microdata_nodes = soup.select(
        '[itemtype*="schema.org/Review"], [itemprop="review"]'
    )
    for node in microdata_nodes:
        body = _first_text(node, ['[itemprop="reviewBody"]'])
        if not body:
            continue

        author_element = node.select_one('[itemprop="author"]')
        author = (
            _first_text(author_element, ["[itemprop='name']"])
            if author_element else None
        ) or _text(author_element)

        rating_element = node.select_one('[itemprop="reviewRating"]')
        rating = (
            _first_text(rating_element, ['[itemprop="ratingValue"]'])
            if rating_element else None
        )
        date_element = node.select_one('[itemprop="datePublished"]')
        review_date = (
            date_element.get("content") or date_element.get("datetime")
            if date_element else None
        ) or _text(date_element)

        add_review(author, rating, body, review_date)

    # Common visible review-card patterns used by commerce websites.
    # Selectors are deliberately scoped to individual cards, not aggregate
    # rating summaries or generic page sections.
    card_selectors = [
        # Amazon-style and generic data hooks
        '[data-hook="review"]',
        '[data-hook="review-collapsed"]',
        '[data-testid*="review-card"]',
        '[data-testid="review"]',
        '[data-testid*="review-item"]',
        '[data-automation*="review"]',
        '[data-review-id]',
        '[data-reviewid]',

        # Common review providers
        '.jdgm-rev',                         # Judge.me
        '.yotpo-review',                     # Yotpo
        '.bv-content-item',                  # Bazaarvoice
        'li.review',                         # WooCommerce
        '.woocommerce-review',
        'li.comment',
        '.comment_container',

        # Generic patterns
        '.review-item',
        '.review-card',
        '.customer-review',
        '.customerReview',
        '.user-review',
        '.userReview',
        'article[class*="review"]',
        'li[class*="review"]',
        'div[class*="review-item"]',
        'div[class*="review-card"]',
        'div[class*="reviewItem"]',
    ]

    candidates = []
    candidate_ids = set()
    for selector in card_selectors:
        for node in soup.select(selector):
            marker = id(node)
            if marker not in candidate_ids:
                candidate_ids.add(marker)
                candidates.append(node)

    body_selectors = [
        '[itemprop="reviewBody"]',
        '[data-testid*="review-text"]',
        '[data-hook="review-body"]',
        # Judge.me
        '.jdgm-rev__body',
        # Yotpo
        '.content-review',
        '.yotpo-review-content',
        # Bazaarvoice
        '.bv-content-summary-body-text',
        '.bv-content-reviewText',
        # Generic/provider fallbacks
        '[class*="reviewText"]',
        '[class*="review-text"]',
        '[class*="review-body"]',
        '.review-content',
        '.review-description',
        '.description',
    ]
    author_selectors = [
        '[itemprop="author"]',
        '[data-testid*="review-author"]',
        '[data-hook="review-author"]',
        # Judge.me
        '.jdgm-rev__author',
        # Yotpo
        '.yotpo-user-name',
        '.yotpo-reviewer-name',
        # Bazaarvoice
        '.bv-author',
        # WooCommerce
        '.woocommerce-review__author',
        # Generic/provider fallbacks
        '[class*="reviewer"]',
        '[class*="review-author"]',
        '.author',
        '.user-name',
    ]
    date_selectors = [
        '[itemprop="datePublished"]',
        'time',
        # Judge.me
        '.jdgm-rev__timestamp',
        # Yotpo
        '.yotpo-review-date',
        # Bazaarvoice
        '.bv-content-datetime',
        # Generic/provider fallbacks
        '[class*="review-date"]',
        '[class*="date"]',
    ]

    for node in candidates:
        body = _first_text(node, body_selectors)
        if not body:
            paragraphs = [
                paragraph.get_text(" ", strip=True)
                for paragraph in node.select("p")
                if paragraph.get_text(strip=True)
            ]
            body = " ".join(paragraphs) if paragraphs else None
        if not body:
            continue

        author = _first_text(node, author_selectors)
        date_element = None
        for selector in date_selectors:
            date_element = node.select_one(selector)
            if date_element:
                break
        review_date = (
            date_element.get("datetime") or date_element.get("content")
            if date_element else None
        ) or _text(date_element)

        add_review(
            reviewer_name=author,
            rating=_rating_from_container(node),
            review_text=body,
            review_date=review_date,
        )

    return reviews
