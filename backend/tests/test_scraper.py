"""
Manual live-scraping runner.

This file intentionally is not an automated unit test. Keep the browser
scraping operation behind main() so unittest discovery can import this module
without opening Chrome or contacting a live website.

Run explicitly from the backend directory:
    python -m tests.test_scraper
"""

from app.services.scraper import scrape_website


URL = "https://www.bestbuy.com/site/searchpage.jsp?st=laptop"


def main():
    try:
        result = scrape_website(URL)

        print("\n========== SCRAPING RESULT ==========")

        print("\nWebsite Title:")
        print(result.get("title"))

        print("\nMeta Description:")
        print(result.get("description"))

        print("\nHeadings:")
        for heading in result.get("headings", []):
            print("-", heading)

        print("\nExtracted Content:")
        print(result.get("content"))

        print("\nExtracted Images:")
        for image in result.get("images", []):
            print("\nImage URL:", image.get("image_url"))
            print("Alt Text:", image.get("alt_text"))
            print("Caption:", image.get("caption"))
            print("Image Title:", image.get("image_title"))

        print("\nTotal Images:", len(result.get("images", [])))

        print("\nExtracted Reviews:")
        for review in result.get("reviews", []):
            print("\nReviewer:", review.get("reviewer_name"))
            print("Rating:", review.get("rating"))
            print("Review:", review.get("review_text"))
            print("Date:", review.get("review_date"))
            print("Source:", review.get("source_url"))

        print("\nTotal Reviews:", len(result.get("reviews", [])))

        print("\nProduct detail crawl:")
        print("Products discovered:", len(result.get("products", [])))
        print("Products scraped:", result.get("products_scraped", 0))
        print("Products failed:", result.get("products_failed", 0))

        for product in result.get("product_details", []):
            print("\nProduct:", product.get("name"))
            if product.get("scrape_error"):
                print("Scrape error:", product["scrape_error"])
            else:
                print("Detail URL:", product.get("url"))
                print("Title:", product.get("title"))
                print("Content characters:", len(product.get("content", "")))
                print("Images:", len(product.get("images", [])))
                print("Reviews:", len(product.get("reviews", [])))

    except Exception as error:
        print(f"Live scraping failed: {error}")


if __name__ == "__main__":
    main()
