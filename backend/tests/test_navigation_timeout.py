import unittest

from selenium.common.exceptions import TimeoutException

from app.services.scraper import (
    _navigate_with_timeout,
    wait_for_product_content,
)


class FakeDriver:
    def __init__(self, fail_navigation=False):
        self.fail_navigation = fail_navigation
        self.current_url = "https://example.test/"
        self.title = "Example"
        self.html = "<html><body><h1>Example content</h1></body></html>"
        self.timeout_values = []
        self.scripts = []

    def set_page_load_timeout(self, seconds):
        self.timeout_values.append(seconds)

    def get(self, url):
        self.current_url = url
        if self.fail_navigation:
            raise TimeoutException("simulated navigation timeout")

    def execute_script(self, script):
        self.scripts.append(script)
        if script == "return document.readyState":
            return "interactive"
        return None

    @property
    def page_source(self):
        return self.html


class NavigationTimeoutTests(unittest.TestCase):
    def test_navigation_returns_html_without_calling_window_stop(self):
        driver = FakeDriver()

        html = _navigate_with_timeout(
            driver,
            "https://example.test/product/one",
            label="test product",
        )

        self.assertIn("Example content", html)
        self.assertEqual(driver.current_url, "https://example.test/product/one")
        self.assertEqual(driver.timeout_values, [20])
        self.assertNotIn("window.stop();", driver.scripts)

    def test_product_wait_requires_product_detail_content(self):
        driver = FakeDriver()
        driver.current_url = "https://example.test/product/sample-laptop"
        driver.html = """
        <html><head><title>Sample Laptop</title></head>
        <body><main><h1>Sample Laptop</h1>
        <button>Add to cart</button>
        <p>Product specifications and details.</p>
        </main></body></html>
        """

        html = wait_for_product_content(driver, timeout=1)

        self.assertIn("Sample Laptop", html)

    def test_navigation_timeout_still_returns_available_html(self):
        driver = FakeDriver(fail_navigation=True)

        html = _navigate_with_timeout(
            driver,
            "https://example.test/product/one",
            label="test product",
        )

        self.assertIn("Example content", html)
        self.assertNotIn("window.stop();", driver.scripts)


if __name__ == "__main__":
    unittest.main()
