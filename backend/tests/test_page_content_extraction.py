import unittest

from app.services.scraper import extract_page_data


class PageContentExtractionTests(unittest.TestCase):
    def test_books_to_scrape_category_keeps_product_card_text(self):
        html = """
        <html>
          <head><title>Books catalogue</title></head>
          <body>
            <header>Site header</header>
            <nav><a href="/books">Books navigation</a></nav>
            <main>
              <h1>Books</h1>
              <article class="product_pod">
                <h3><a href="/book-one" title="A Light in the Attic">A Light...</a></h3>
                <p class="price_color">£51.77</p>
                <p class="instock availability">In stock</p>
              </article>
              <article class="product_pod">
                <h3><a href="/book-two" title="Tipping the Velvet">Tipping...</a></h3>
                <p class="price_color">£53.74</p>
                <p class="instock availability">In stock</p>
              </article>
            </main>
            <footer>Footer links</footer>
            <script>const secret = "script text";</script>
            <style>.hidden { display: none; }</style>
          </body>
        </html>
        """

        result = extract_page_data(html, "https://books.example.test/")

        self.assertIn("A Light...", result["content"])
        self.assertIn("Tipping...", result["content"])
        self.assertIn("£51.77", result["content"])
        self.assertIn("£53.74", result["content"])
        self.assertIn("In stock", result["content"])
        self.assertNotIn("Books navigation", result["content"])
        self.assertNotIn("Footer links", result["content"])
        self.assertNotIn("script text", result["content"])
        self.assertNotIn("display: none", result["content"])

    def test_books_to_scrape_layout_excludes_category_sidebar_and_controls(self):
        html = """
        <html>
          <head><title>Travel | Books catalogue</title></head>
          <body>
            <div class="sidebar">
              <div class="side_categories">
                <ul class="nav nav-list">
                  <li><a href="/books">Books</a></li>
                  <li><a href="/travel">Travel</a></li>
                  <li><a href="/mystery">Mystery</a></li>
                </ul>
              </div>
            </div>
            <div class="col-sm-8 col-md-9">
              <div class="page-header"><h1>Travel</h1></div>
              <p>11 results.</p>
              <article class="product_pod">
                <h3><a href="/book-one">It's Only the Himalayas</a></h3>
                <p class="price_color">£45.17</p>
                <p class="availability">In stock</p>
                <button>Add to basket</button>
              </article>
              <div class="pager">Page 1 of 2 <a href="/page-2">next</a></div>
            </div>
            <footer>Footer links</footer>
          </body>
        </html>
        """

        result = extract_page_data(html, "https://books.example.test/travel")

        self.assertIn("Travel", result["content"])
        self.assertIn("11 results.", result["content"])
        self.assertIn("It's Only the Himalayas", result["content"])
        self.assertIn("£45.17", result["content"])
        self.assertIn("In stock", result["content"])
        self.assertNotIn("Mystery", result["content"])
        self.assertNotIn("Books", result["content"])
        self.assertNotIn("Add to basket", result["content"])
        self.assertNotIn("Page 1 of 2", result["content"])
        self.assertNotIn("Footer links", result["content"])

    def test_extracts_text_from_div_and_list_based_layouts(self):
        html = """
        <html><body>
          <div role="main">
            <h1>Shipping information</h1>
            <div class="intro"><span>We deliver across the country.</span></div>
            <ul>
              <li>Standard delivery takes three to five days.</li>
              <li>Express delivery is available.</li>
            </ul>
            <div class="notice">Orders are processed on business days.</div>
          </div>
        </body></html>
        """

        result = extract_page_data(html, "https://example.test/shipping")

        self.assertIn("We deliver across the country.", result["content"])
        self.assertIn("Standard delivery takes three to five days.", result["content"])
        self.assertIn("Express delivery is available.", result["content"])
        self.assertIn("Orders are processed on business days.", result["content"])

    def test_structured_product_description_is_retained(self):
        html = """
        <html>
          <head>
            <script type="application/ld+json">
              {
                "@context": "https://schema.org",
                "@type": "Product",
                "name": "Example Camera",
                "description": "A weather-resistant camera with night vision."
              }
            </script>
          </head>
          <body>
            <main><h1>Example Camera</h1><p>Available now.</p></main>
          </body>
        </html>
        """

        result = extract_page_data(html, "https://example.test/camera")

        self.assertEqual(
            result["description"],
            "A weather-resistant camera with night vision."
        )
        self.assertIn(
            "A weather-resistant camera with night vision.",
            result["content"]
        )
        self.assertIn("Available now.", result["content"])


    def test_extracts_product_fields_and_internal_links_without_json_ld(self):
        html = """
        <html>
          <head><title>Sample Laptop | Store</title></head>
          <body>
            <main>
              <h1>Sample Laptop</h1>
              <p>Add to cart</p>
              <p>Customer reviews</p>
              <div itemprop="description">
                A lightweight laptop with 16 GB memory and 512 GB storage.
              </div>
              <div class="priceView-customer-price">$899.99</div>
              <div class="availability">In stock</div>
              <span aria-label="4.6 out of 5 stars"></span>
              <div class="product-image">
                <img src="/images/laptop-front.jpg" alt="Sample Laptop front">
              </div>
              <section id="specifications">
                <h2>Specifications</h2>
                <p>Memory: 16 GB</p>
                <p>Storage: 512 GB</p>
                <a href="/support/shipping">Shipping information</a>
              </section>
            </main>
          </body>
        </html>
        """

        result = extract_page_data(html, "https://store.example.test/product/laptop")

        self.assertEqual(result["page_type"], "product_page")
        metadata = result["product_metadata"]
        self.assertEqual(metadata["name"], "Sample Laptop")
        self.assertIn("lightweight laptop", metadata["description"])
        self.assertIn("$899.99", metadata["price"])
        self.assertEqual(metadata["availability"], "In stock")
        self.assertEqual(metadata["rating_value"], "4.6")
        self.assertEqual(
            metadata["images"],
            ["https://store.example.test/images/laptop-front.jpg"],
        )
        self.assertIn("Memory: 16 GB", result["content"])
        self.assertIn(
            "https://store.example.test/support/shipping",
            result["internal_links"],
        )


    def test_extracts_real_lazy_image_when_src_is_data_placeholder(self):
        html = """
        <html><body><main>
          <h1>Example shop</h1>
          <img src="data:image/gif;base64,R0lGODlhAQABA"
               data-src="/images/product-main.jpg"
               alt="Product main image">
        </main></body></html>
        """
        result = extract_page_data(html, "https://shop.example.test/")

        self.assertEqual(len(result["images"]), 1)
        self.assertEqual(
            result["images"][0]["image_url"],
            "https://shop.example.test/images/product-main.jpg",
        )
        self.assertEqual(result["images"][0]["alt_text"], "Product main image")

    def test_extracts_images_from_data_original_and_data_srcset(self):
        html = """
        <html><body><main>
          <h1>Example gallery</h1>
          <img data-original="/images/original.jpg" alt="Original image">
          <img data-srcset="/images/large.jpg 1200w, /images/small.jpg 400w"
               alt="Responsive image">
        </main></body></html>
        """
        result = extract_page_data(html, "https://shop.example.test/")

        extracted_urls = [item["image_url"] for item in result["images"]]
        self.assertIn("https://shop.example.test/images/original.jpg", extracted_urls)
        self.assertIn("https://shop.example.test/images/large.jpg", extracted_urls)

if __name__ == "__main__":
    unittest.main()