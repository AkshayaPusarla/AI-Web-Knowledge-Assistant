"""
Create local-only demo data for testing review isolation across five products.

Run from the backend directory:
    python add_review_isolation_test_data.py

This script only writes to the local SQLite database. It does not scrape
websites, make network requests, or modify existing reviews.
"""

from app.database.database import SessionLocal
from app.models.website import Website
from app.models.product import Product
from app.models.review import Review


WEBSITE_ID = 11

PRODUCTS = [
    {
        "title": "Demo Product Alpha",
        "url": "https://testingurl.dev/scraping/ecommerce/product/1",
        "description": "Demo product Alpha for review-isolation testing.",
    },
    {
        "title": "Demo Product Beta",
        "url": "https://testingurl.dev/scraping/ecommerce/product/2",
        "description": "Demo product Beta for review-isolation testing.",
    },
    {
        "title": "Demo Product Gamma",
        "url": "https://testingurl.dev/scraping/ecommerce/product/3",
        "description": "Wireless headphones used for multi-product review testing.",
    },
    {
        "title": "Demo Product Delta",
        "url": "https://testingurl.dev/scraping/ecommerce/product/4",
        "description": "Smart watch used for multi-product review testing.",
    },
    {
        "title": "Demo Product Epsilon",
        "url": "https://testingurl.dev/scraping/ecommerce/product/5",
        "description": "Portable Bluetooth speaker used for multi-product review testing.",
    },
]

REVIEWS_BY_PRODUCT = {
    "Demo Product Beta": [
        {
            "reviewer_name": "Test Reviewer A",
            "rating": 5.0,
            "review_text": "Excellent performance and very easy to use.",
        },
        {
            "reviewer_name": "Test Reviewer B",
            "rating": 4.0,
            "review_text": "Good quality, but the battery drains quickly.",
        },
        {
            "reviewer_name": "Test Reviewer C",
            "rating": 2.0,
            "review_text": "The product stopped working after two days.",
        },
    ],
    "Demo Product Gamma": [
        {
            "reviewer_name": "Gamma Reviewer A",
            "rating": 5.0,
            "review_text": "Clear sound, comfortable ear cups, and reliable Bluetooth connection.",
        },
        {
            "reviewer_name": "Gamma Reviewer B",
            "rating": 4.0,
            "review_text": "The sound is excellent, although the carrying case feels flimsy.",
        },
        {
            "reviewer_name": "Gamma Reviewer C",
            "rating": 2.0,
            "review_text": "The left earbud stopped charging after one week.",
        },
    ],
    "Demo Product Delta": [
        {
            "reviewer_name": "Delta Reviewer A",
            "rating": 4.0,
            "review_text": "The step tracking is accurate and the display is easy to read.",
        },
        {
            "reviewer_name": "Delta Reviewer B",
            "rating": 3.0,
            "review_text": "Useful health and activity features, but syncing with the phone is slow.",
        },
        {
            "reviewer_name": "Delta Reviewer C",
            "rating": 1.0,
            "review_text": "The watch freezes frequently and the battery barely lasts a day.",
        },
    ],
    "Demo Product Epsilon": [
        {
            "reviewer_name": "Epsilon Reviewer A",
            "rating": 5.0,
            "review_text": "Powerful sound, compact design, and surprisingly long battery life.",
        },
        {
            "reviewer_name": "Epsilon Reviewer B",
            "rating": 4.0,
            "review_text": "Easy to pair and great for outdoor use, but the buttons are stiff.",
        },
        {
            "reviewer_name": "Epsilon Reviewer C",
            "rating": 3.0,
            "review_text": "The speaker works well, though the maximum volume is lower than expected.",
        },
    ],
}


def get_or_create_product(db, product_data):
    product = (
        db.query(Product)
        .filter(
            Product.website_id == WEBSITE_ID,
            Product.product_url == product_data["url"],
        )
        .first()
    )

    if product:
        if product.title != product_data["title"]:
            raise ValueError(
                f"Product URL {product_data['url']} already belongs to "
                f"'{product.title}', not '{product_data['title']}'. "
                "No existing product was changed."
            )
        return product, False

    product = Product(
        website_id=WEBSITE_ID,
        title=product_data["title"],
        product_url=product_data["url"],
        description=product_data["description"],
    )
    db.add(product)
    db.flush()
    return product, True


def add_product_reviews(db, product):
    added = 0

    for review_data in REVIEWS_BY_PRODUCT.get(product.title, []):
        existing = (
            db.query(Review)
            .filter(
                Review.website_id == WEBSITE_ID,
                Review.source_url == product.product_url,
                Review.reviewer_name == review_data["reviewer_name"],
                Review.review_text == review_data["review_text"],
            )
            .first()
        )

        if existing:
            continue

        db.add(
            Review(
                website_id=WEBSITE_ID,
                source_url=product.product_url,
                reviewer_name=review_data["reviewer_name"],
                rating=review_data["rating"],
                review_text=review_data["review_text"],
            )
        )
        added += 1

    return added


def main():
    db = SessionLocal()

    try:
        website = (
            db.query(Website)
            .filter(Website.id == WEBSITE_ID)
            .first()
        )
        if website is None:
            raise ValueError(
                f"Website ID {WEBSITE_ID} was not found. "
                "Ingest TestingURL.dev first."
            )

        created_count = 0
        added_review_count = 0
        products = []

        for product_data in PRODUCTS:
            product, created = get_or_create_product(db, product_data)
            products.append(product)
            created_count += int(created)
            added_review_count += add_product_reviews(db, product)

        db.commit()

        print("\nMulti-product review test data is ready.")
        print(f"Website: {website.url} (ID: {WEBSITE_ID})")
        print(f"Products available: {len(products)}")
        print(f"New products created: {created_count}")
        print(f"New reviews added: {added_review_count}")
        print("\nReview counts by product:")

        total_reviews = 0
        for product in products:
            review_count = (
                db.query(Review)
                .filter(
                    Review.website_id == WEBSITE_ID,
                    Review.source_url == product.product_url,
                )
                .count()
            )
            total_reviews += review_count
            print(
                f"- {product.title} "
                f"(ID: {product.id}): {review_count} review(s)"
            )

        print(f"Total reviews linked to these products: {total_reviews}")
        print("\nThe script is safe to rerun; existing demo records are reused.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
