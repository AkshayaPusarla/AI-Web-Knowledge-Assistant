import unittest

from app.services.scraper import _click_product_link_from_category


CATEGORY_URL = "https://store.example.test/site/searchpage.jsp?st=laptop"
PRODUCT_URL = "https://store.example.test/product/sample-laptop"


class FakeAnchor:
    def __init__(self, driver, index):
        self.driver = driver
        self.index = index

    def click(self):
        self.driver.clicked_index = self.index
        self.driver.current_url = PRODUCT_URL
        self.driver.page_source = """
        <html><body><main>
          <h1>Sample Laptop</h1>
          <button>Add to cart</button>
          <h2>Customer reviews</h2>
          <p>Product specifications and details.</p>
        </main></body></html>
        """


class FakeDriver:
    def __init__(self, matching_link=True):
        self.current_url = CATEGORY_URL
        self.matching_link = matching_link
        self.page_source = """
        <html><body><main>
          <h1>Search results</h1>
          <a href="https://store.example.test/product/sample-laptop"
             aria-hidden="true" tabindex="-1">
            <img src="/sample.jpg" alt="">
          </a>
          <a href="https://store.example.test/product/sample-laptop"
             data-testid="product-title">Sample Laptop</a>
        </main></body></html>
        """
        self.window_handles = ["main"]
        self.clicked_index = None
        self.anchors = [FakeAnchor(self, 0), FakeAnchor(self, 1)]

    @property
    def title(self):
        return "Sample Laptop" if "product_page" in self.page_source else "Laptop search"

    def execute_script(self, script, product_url):
        # The second browser-side script re-queries the live DOM and clicks
        # the selected anchor without retaining a potentially stale element.
        if "anchor.click()" in script:
            if not self.matching_link:
                return {
                    "clicked": False,
                    "reason": "Matching interactive anchor disappeared before click.",
                }
            self.clicked_index = 1
            self.current_url = PRODUCT_URL
            self.page_source = """
            <html><body><main>
              <h1>Sample Laptop</h1>
              <button>Add to cart</button>
              <h2>Customer reviews</h2>
              <p>Product specifications and details.</p>
            </main></body></html>
            """
            return {
                "clicked": True,
                "href": PRODUCT_URL,
                "text": "Sample Laptop",
            }

        if not self.matching_link:
            return {
                "found": False,
                "requestedUrl": product_url,
                "requestedPath": "/product/sample-laptop",
                "totalAnchors": 2,
                "productCandidates": [],
            }

        return {
            "found": True,
            "matchCount": 2,
            "matches": [
                {
                    "index": 0,
                    "ariaHidden": True,
                    "tabIndex": "-1",
                    "visible": True,
                    "imageOnly": True,
                    "score": -1000,
                },
                {
                    "index": 1,
                    "ariaHidden": False,
                    "tabIndex": None,
                    "visible": True,
                    "imageOnly": False,
                    "hasProductTitle": True,
                    "score": 230,
                },
            ],
            "selectedIndex": 1,
            "selected": {
                "index": 1,
                "href": product_url,
                "text": "Sample Laptop",
                "ariaHidden": False,
                "visible": True,
            },
        }

    def find_elements(self, by, selector):
        self.asserted_selector = (by, selector)
        return self.anchors


class ProductLinkClickFallbackTests(unittest.TestCase):
    def test_click_fallback_selects_accessible_title_link_not_decorative_image(self):
        driver = FakeDriver()

        outcome = _click_product_link_from_category(
            driver,
            PRODUCT_URL,
            timeout=1,
        )

        self.assertTrue(outcome["success"])
        self.assertEqual(outcome["final_url"], PRODUCT_URL)
        self.assertEqual(outcome["page_type"], "product_page")
        self.assertEqual(driver.clicked_index, 1)
        self.assertIn("Sample Laptop", driver.page_source)

    def test_click_fallback_reports_when_no_matching_anchor_exists(self):
        driver = FakeDriver(matching_link=False)

        outcome = _click_product_link_from_category(
            driver,
            PRODUCT_URL,
            timeout=1,
        )

        self.assertFalse(outcome["success"])
        self.assertIn("No rendered anchor matched", outcome["reason"])
        self.assertEqual(
            outcome["diagnostics"]["requestedPath"],
            "/product/sample-laptop",
        )


if __name__ == "__main__":
    unittest.main()
