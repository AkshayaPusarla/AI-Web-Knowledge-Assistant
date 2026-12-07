"""
Create local-only demo data for testing review isolation between products.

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
]

BETA_REVIEWS = [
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
]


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


def add_beta_reviews(db):
    added = 0

    for review_data in BETA_REVIEWS:
        existing = (
            db.query(Review)
            .filter(
                Review.website_id == WEBSITE_ID,
                Review.source_url == PRODUCTS[1]["url"],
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
                source_url=PRODUCTS[1]["url"],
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

        alpha, alpha_created = get_or_create_product(db, PRODUCTS[0])
        beta, beta_created = get_or_create_product(db, PRODUCTS[1])
        beta_reviews_added = add_beta_reviews(db)

        db.commit()

        print("\nReview-isolation test data is ready.")
        print(f"Website: {website.url} (ID: {WEBSITE_ID})")
        print(
            f"Product Alpha: {alpha.title} "
            f"(ID: {alpha.id}, created: {alpha_created})"
        )
        print(
            f"Product Beta: {beta.title} "
            f"(ID: {beta.id}, created: {beta_created})"
        )
        print(f"New Beta reviews added: {beta_reviews_added}")

        for product in (alpha, beta):
            review_count = (
                db.query(Review)
                .filter(
                    Review.website_id == WEBSITE_ID,
                    Review.source_url == product.product_url,
                )
                .count()
            )
            print(f"{product.title}: {review_count} review(s)")

        print("\nThe script is safe to rerun; existing demo records are reused.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
