import unittest

from app.services.scraper import _chrome_options


class HeadlessChromeConfigurationTests(unittest.TestCase):
    def test_normal_scraping_uses_headless_chrome(self):
        options = _chrome_options(headless=True)
        self.assertIn("--headless=new", options.arguments)

    def test_manual_intervention_browser_is_visible(self):
        options = _chrome_options(headless=False)
        self.assertNotIn("--headless=new", options.arguments)
        self.assertIn("--disable-http2", options.arguments)


if __name__ == "__main__":
    unittest.main()
