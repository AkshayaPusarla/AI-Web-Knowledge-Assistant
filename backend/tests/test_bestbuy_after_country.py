"""Diagnostic: test Best Buy product navigation after manual country selection.

Run from the backend directory:
    python -m tests.test_bestbuy_after_country

This script does not modify project files or the database.
"""

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options

from app.services.scraper import (
    detect_page_issue,
    extract_product_links,
    wait_for_human_intervention,
)

CATEGORY_URL = "https://www.bestbuy.com/site/searchpage.jsp?st=laptop"
PAGE_LOAD_TIMEOUT = 45


def safe_read(label, driver):
    print(f"\n--- {label} ---")
    for field_name, getter in (
        ("Current URL", lambda: driver.current_url),
        ("Title", lambda: driver.title),
        ("HTML characters", lambda: len(driver.page_source)),
    ):
        try:
            print(f"{field_name}: {getter()}")
        except WebDriverException as error:
            print(f"{field_name}: UNAVAILABLE ({type(error).__name__}: {error})")

    try:
        html = driver.page_source
        soup = BeautifulSoup(html, "html.parser")
        h1 = soup.find("h1")
        print("H1:", h1.get_text(" ", strip=True) if h1 else "<no H1>")
        print("Detected issue:", detect_page_issue(html) or "none")
    except WebDriverException as error:
        print(f"HTML inspection unavailable ({type(error).__name__}: {error})")


def main():
    options = Options()
    options.page_load_strategy = "eager"
    options.add_argument("--disable-http2")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = None
    try:
        print("Starting one Selenium Chrome session...")
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
        driver.set_script_timeout(20)

        print("Opening Best Buy category page:", CATEGORY_URL)
        try:
            driver.get(CATEGORY_URL)
        except TimeoutException:
            print("Category navigation timed out; inspecting current page anyway.")
            try:
                driver.execute_script("window.stop();")
            except WebDriverException:
                pass

        wait_for_human_intervention(driver, timeout=180)
        safe_read("CATEGORY PAGE AFTER COUNTRY SELECTION", driver)

        category_html = driver.page_source
        category_soup = BeautifulSoup(category_html, "html.parser")
        products = extract_product_links(category_soup, driver.current_url)
        print("\nProduct links extracted:", len(products))
        if not products:
            print("No product links found. Stopping diagnostic.")
            return

        product = products[0]
        print("Selected product:", product["name"])
        print("Product URL:", product["url"])
        print("\nNavigating to product in the SAME TAB and SAME SESSION...")

        try:
            driver.get(product["url"])
            print("driver.get() returned without a page-load timeout.")
        except TimeoutException as error:
            print("PRODUCT NAVIGATION TIMEOUT:", str(error).splitlines()[0])
            try:
                driver.execute_script("window.stop();")
                print("Requested window.stop().")
            except WebDriverException as stop_error:
                print("window.stop() unavailable:", type(stop_error).__name__)
        except WebDriverException as error:
            print("PRODUCT NAVIGATION WEBDRIVER ERROR:", str(error).splitlines()[0])

        safe_read("PRODUCT PAGE AFTER NAVIGATION ATTEMPT", driver)
        print("\nDiagnostic complete. No project files or database records were modified.")

    finally:
        if driver is not None:
            try:
                driver.quit()
            except WebDriverException:
                pass


if __name__ == "__main__":
    main()