import unittest

from app.services.scraper import _click_product_link_from_category


class FakeDriver:
    def __init__(self):
        self.current_url = "https://store.example.test/site/searchpage.jsp?st=laptop"
        self.page_source = """
        <html><body><main>
          <h1>Search results</h1>
          <a href="https://store.example.test/product/sample-laptop">
            Sample Laptop
          </a>
        </main></body></html>
        """
        self.window_handles = ["main"]

    def execute_script(self, script, product_url):
        self.current_url = product_url
        self.page_source = """
        <html><body><main>
          <h1>Sample Laptop</h1>
          <button>Add to cart</button>
          <h2>Customer reviews</h2>
          <p>Product specifications and details.</p>
        </main></body></html>
        """
        return True


class ProductLinkClickFallbackTests(unittest.TestCase):
    def test_click_fallback_opens_product_page_after_direct_redirect(self):
        driver = FakeDriver()
        product_url = "https://store.example.test/product/sample-laptop"

        opened = _click_product_link_from_category(
            driver,
            product_url,
            timeout=1,
        )

        self.assertTrue(opened)
        self.assertEqual(driver.current_url, product_url)
        self.assertIn("Sample Laptop", driver.page_source)


if __name__ == "__main__":
    unittest.main()
