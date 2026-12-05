import unittest

from bs4 import BeautifulSoup

from app.services.scraper import extract_internal_links


class InternalLinkExtractionTests(unittest.TestCase):
    def test_extracts_unique_same_host_links_and_resolves_relative_urls(self):
        html = """
        <html><body>
            <a href="/about">About</a>
            <a href="products/camera?variant=1#details">Camera</a>
            <a href="https://shop.example.test/contact/">Contact</a>
            <a href="/about#team">About section</a>
            <a href="https://external.example.org/article">External</a>
            <a href="mailto:help@example.test">Email</a>
            <a href="tel:+123456789">Phone</a>
            <a href="javascript:void(0)">Script</a>
            <a href="/account/login">Login</a>
            <a href="/cart">Cart</a>
            <a href="/manual.pdf">PDF manual</a>
            <a href="/image.jpg">Image</a>
            <a href="#top">Fragment</a>
        </body></html>
        """
        soup = BeautifulSoup(html, "html.parser")

        links = extract_internal_links(
            soup,
            "https://shop.example.test/catalog/",
        )

        self.assertEqual(
            links,
            [
                "https://shop.example.test/about",
                "https://shop.example.test/catalog/products/camera?variant=1",
                "https://shop.example.test/contact",
            ],
        )

    def test_excludes_current_page_and_unsupported_schemes(self):
        html = """
        <html><body>
            <a href="https://shop.example.test/catalog/#reviews">Current page</a>
            <a href="//shop.example.test/policies/shipping">Shipping</a>
            <a href="data:text/plain,hello">Data URL</a>
        </body></html>
        """
        soup = BeautifulSoup(html, "html.parser")

        links = extract_internal_links(
            soup,
            "https://shop.example.test/catalog/",
        )

        self.assertEqual(
            links,
            ["https://shop.example.test/policies/shipping"],
        )


if __name__ == "__main__":
    unittest.main()
