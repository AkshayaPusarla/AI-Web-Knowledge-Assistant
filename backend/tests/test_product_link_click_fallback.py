import unittest

from app.services.scraper import _click_product_link_from_category


class FakeDriver:
    def __init__(self, matching_link=True):
        self.current_url = "https://store.example.test/site/searchpage.jsp?st=laptop"
        self.matching_link = matching_link
        self.page_source = """
        <html><body><main>
          <h1>Search results</h1>
          <a href="https://store.example.test/product/sample-laptop">
            Sample Laptop
          </a>
        </main></body></html>
        """
        self.window_handles = ["main"]

    @property
    def title(self):
        return "Sample Laptop" if "product_page" in self.page_source else "Laptop search"

    def execute_script(self, script, product_url):
        if not self.matching_link:
            return {
                "found": False,
                "requestedUrl": product_url,
                "requestedPath": "/product/sample-laptop",
                "totalAnchors": 1,
                "productCandidates": [],
            }

        self.current_url = product_url
        self.page_source = """
        <html><body><main>
          <h1>Sample Laptop</h1>
          <button>Add to cart</button>
          <h2>Customer reviews</h2>
          <p>Product specifications and details.</p>
        </main></body></html>
        """
        return {
            "found": True,
            "matchCount": 1,
            "hrefAttribute": product_url,
            "resolvedHref": product_url,
            "target": None,
            "ariaLabel": None,
            "className": "product-link",
            "linkText": "Sample Laptop",
            "anchorHtml": '<a href="https://store.example.test/product/sample-laptop">Sample Laptop</a>',
            "parentHtml": "<div>Sample Laptop product card</div>",
            "clickTriggered": True,
        }


class ProductLinkClickFallbackTests(unittest.TestCase):
    def test_click_fallback_opens_product_page_after_direct_redirect(self):
        driver = FakeDriver()
        product_url = "https://store.example.test/product/sample-laptop"

        outcome = _click_product_link_from_category(
            driver,
            product_url,
            timeout=1,
        )

        self.assertTrue(outcome["success"])
        self.assertEqual(outcome["final_url"], product_url)
        self.assertEqual(outcome["page_type"], "product_page")
        self.assertIn("Sample Laptop", driver.page_source)

    def test_click_fallback_reports_when_no_matching_anchor_exists(self):
        driver = FakeDriver(matching_link=False)
        product_url = "https://store.example.test/product/sample-laptop"

        outcome = _click_product_link_from_category(
            driver,
            product_url,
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
