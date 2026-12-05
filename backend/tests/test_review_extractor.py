import unittest
from bs4 import BeautifulSoup

from app.services.review_extractor import extract_reviews


class ReviewExtractorTests(unittest.TestCase):
    def test_extracts_json_ld_review(self):
        html = """
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@type": "Product",
          "review": {
            "@type": "Review",
            "author": {"@type": "Person", "name": "Jordan"},
            "reviewRating": {"@type": "Rating", "ratingValue": "4"},
            "reviewBody": "Excellent service.",
            "datePublished": "2026-11-20"
          }
        }
        </script>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://shop.test/item")

        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["reviewer_name"], "Jordan")
        self.assertEqual(reviews[0]["rating"], 4.0)
        self.assertEqual(reviews[0]["review_text"], "Excellent service.")
        self.assertEqual(reviews[0]["source_url"], "https://shop.test/item")

    def test_extracts_microdata_review(self):
        html = """
        <div itemscope itemtype="https://schema.org/Review">
          <span itemprop="author">Sam</span>
          <span itemprop="reviewBody">Arrived in good condition.</span>
          <meta itemprop="datePublished" content="2026-11-21">
          <div itemprop="reviewRating" itemscope itemtype="https://schema.org/Rating">
            <meta itemprop="ratingValue" content="5">
          </div>
        </div>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://shop.test/item")

        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["reviewer_name"], "Sam")
        self.assertEqual(reviews[0]["rating"], 5.0)
        self.assertEqual(reviews[0]["review_text"], "Arrived in good condition.")

    def test_extracts_visible_review_card(self):
        html = """
        <article class="customer-review review-card">
          <span class="review-author">Taylor</span>
          <span class="review-rating" aria-label="4 out of 5 stars">4</span>
          <time datetime="2026-11-22">November 22, 2026</time>
          <p class="review-text">The item matched the description.</p>
        </article>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://shop.test/item")

        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["reviewer_name"], "Taylor")
        self.assertEqual(reviews[0]["rating"], 4.0)
        self.assertEqual(reviews[0]["review_text"], "The item matched the description.")
        self.assertEqual(reviews[0]["review_date"], "2026-11-22")

    def test_does_not_turn_aggregate_rating_into_a_review(self):
        html = """
        <div class="aggregate-rating">
          <span itemprop="ratingValue">4.7</span>
          <span itemprop="reviewCount">125</span>
        </div>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://shop.test/item")
        self.assertEqual(reviews, [])

    def test_returns_empty_when_page_has_no_individual_reviews(self):
        html = """
        <div class="product_main">
          <h1>Example book</h1>
          <p>Number of reviews: 0</p>
        </div>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://books.test/item")
        self.assertEqual(reviews, [])


if __name__ == "__main__":
    unittest.main()
