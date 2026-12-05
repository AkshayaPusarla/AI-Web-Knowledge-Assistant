import unittest
from bs4 import BeautifulSoup

from app.services.review_extractor import extract_reviews, has_review_widget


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

    def test_extracts_judgeme_review_widget(self):
        html = """
        <div class="jdgm-rev">
          <span class="jdgm-rev__author">Morgan</span>
          <span class="jdgm-rev__rating" aria-label="Rated 5 out of 5 stars"></span>
          <div class="jdgm-rev__body">Exactly what I expected.</div>
        </div>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://shop.test/item")
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["reviewer_name"], "Morgan")
        self.assertEqual(reviews[0]["rating"], 5.0)
        self.assertEqual(reviews[0]["review_text"], "Exactly what I expected.")

    def test_extracts_yotpo_review_widget(self):
        html = """
        <div class="yotpo-review">
          <span class="yotpo-user-name">Casey</span>
          <span class="yotpo-review-stars" aria-label="4 out of 5 stars"></span>
          <div class="yotpo-review-content">
            <div class="content-review">Comfortable and well made.</div>
          </div>
        </div>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://shop.test/item")
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["reviewer_name"], "Casey")
        self.assertEqual(reviews[0]["rating"], 4.0)
        self.assertEqual(reviews[0]["review_text"], "Comfortable and well made.")

    def test_extracts_bazaarvoice_review_widget(self):
        html = """
        <div class="bv-content-item">
          <span class="bv-author">Jamie</span>
          <span class="bv-rating-stars" aria-label="3 out of 5 stars"></span>
          <div class="bv-content-summary-body-text">Works as described.</div>
        </div>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://shop.test/item")
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["reviewer_name"], "Jamie")
        self.assertEqual(reviews[0]["rating"], 3.0)
        self.assertEqual(reviews[0]["review_text"], "Works as described.")

    def test_extracts_woocommerce_review_widget(self):
        html = """
        <li class="review">
          <div class="comment_container">
            <div class="comment-text">
              <div class="star-rating" title="Rated 5 out of 5">
                <span>Rated <strong>5</strong> out of 5</span>
              </div>
              <p class="meta">
                <strong class="woocommerce-review__author">Alex</strong>
                <time datetime="2026-11-26">November 26, 2026</time>
              </p>
              <div class="description"><p>Good quality and fast delivery.</p></div>
            </div>
          </div>
        </li>
        """
        reviews = extract_reviews(BeautifulSoup(html, "html.parser"), "https://shop.test/item")
        self.assertEqual(len(reviews), 1)
        self.assertEqual(reviews[0]["reviewer_name"], "Alex")
        self.assertEqual(reviews[0]["rating"], 5.0)
        self.assertEqual(reviews[0]["review_text"], "Good quality and fast delivery.")

    def test_detects_common_javascript_review_widgets(self):
        for marker in ("jdgm", "yotpo", "bazaarvoice", "stamped", "loox"):
            with self.subTest(marker=marker):
                self.assertTrue(has_review_widget(f'<script src="https://cdn.test/{marker}.js"></script>'))

    def test_does_not_flag_page_without_review_widget(self):
        self.assertFalse(has_review_widget("<html><body><h1>Product</h1></body></html>"))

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
