"""
Isolated Best Buy product-navigation diagnostic.

Run from the backend folder:
    python -m tests.test_product_navigation

This test opens the Best Buy search page, waits for permitted manual
country selection, extracts one product URL, then tests that URL in a
separate browser tab. It does not bypass CAPTCHA or access controls.
"""

from urllib.parse import urlparse

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait

from app.services.scraper import (
    PAGE_LOAD_TIMEOUT,
    _navigate_with_timeout,
    extract_product_links,
    wait_for_human_intervention,
)

START_URL = "https://www.bestbuy.com/site/searchpage.jsp?st=laptop"


def print_page_state(driver, label):
    try:
        current_url = driver.current_url
    except WebDriverException as exc:
        current_url = f"<could not read URL: {exc}>"

    try:
        title = driver.title
    except WebDriverException as exc:
        title = f"<could not read title: {exc}>"

    try:
        html = driver.page_source
        html_length = len(html)
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        heading = h1.get_text(" ", strip=True) if h1 else "<no H1>"
        product_schema_count = sum(
            1
            for script in soup.find_all(
                "script", attrs={"type": "application/ld+json"}
            )
            if "Product" in (script.get_text() or "")
        )
    except WebDriverException as exc:
        html_length = -1
        heading = f"<could not read HTML: {exc}>"
        product_schema_count = -1

    print(f"\n--- {label} ---")
    print(f"Current URL: {current_url}")
    print(f"Title: {title}")
    print(f"HTML characters: {html_length}")
    print(f"H1: {heading}")
    print(f"Product JSON-LD script candidates: {product_schema_count}")
    print("------------------------------")


def main():
    options = Options()
    options.page_load_strategy = "eager"
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-http2")

    driver = None

    try:
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
        driver.set_script_timeout(20)

        print(f"Opening category page: {START_URL}")
        _navigate_with_timeout(driver, START_URL, label="category page")
        wait_for_human_intervention(driver, timeout=180)

        # Wait briefly for Best Buy's product-card anchors to appear.
        try:
            WebDriverWait(driver, 30).until(
                lambda d: len(
                    d.find_elements(
                        "css selector", "a.product-list-item-link"
                    )
                ) > 0
            )
        except TimeoutException:
            print("Timed out waiting for Best Buy product-card anchors.")

        category_html = driver.page_source
        category_soup = BeautifulSoup(category_html, "html.parser")
        products = extract_product_links(
            category_soup, driver.current_url
        )

        print(f"\nProduct links extracted: {len(products)}")
        if not products:
            print(
                "No product URL was extracted. This diagnostic cannot "
                "continue to the separate-tab test."
            )
            print_page_state(driver, "Category page state")
            return

        product = products[0]
        product_url = product["url"]
        parsed = urlparse(product_url)

        print(f"Selected product: {product.get('name')}")
        print(f"Selected product URL: {product_url}")
        print(f"Product host: {parsed.netloc}")

        original_handle = driver.current_window_handle
        print("\nOpening a separate tab for the product URL...")

        driver.switch_to.new_window("tab")
        product_handle = driver.current_window_handle

        try:
            driver.get(product_url)
            print("driver.get() returned without a navigation exception.")
        except TimeoutException as exc:
            print(f"PRODUCT NAVIGATION TIMEOUT: {exc}")
            try:
                driver.execute_script("window.stop();")
            except WebDriverException as stop_exc:
                print(f"Could not stop page load: {stop_exc}")
        except WebDriverException as exc:
            print(f"PRODUCT NAVIGATION WEBDRIVER ERROR: {exc}")
        except Exception as exc:
            print(f"PRODUCT NAVIGATION ERROR: {type(exc).__name__}: {exc}")

        # Give the browser a short opportunity to expose the resulting page.
        try:
            WebDriverWait(driver, 10).until(
                lambda d: d.execute_script("return document.readyState")
                in ("interactive", "complete")
            )
        except (TimeoutException, WebDriverException) as exc:
            print(f"Document-ready check did not complete: {exc}")

        print_page_state(driver, "Separate product tab result")

        print("\nSwitching back to the original category tab...")
        try:
            driver.switch_to.window(original_handle)
            print_page_state(driver, "Original category tab after test")
        except WebDriverException as exc:
            print(f"Could not return to category tab: {exc}")

        print("\nDiagnostic complete. No product data was saved or modified.")

    finally:
        if driver:
            driver.quit()


if __name__ == "__main__":
    main()