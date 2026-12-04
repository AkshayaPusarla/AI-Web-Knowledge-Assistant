"""
Debug Best Buy product-link extraction and product-page loading.

Run from the backend folder:
    python -m tests.debug_product_link

This script:
1. Opens the Best Buy toys category page shown in the user's screenshot.
2. Extracts real product URLs directly from the category page.
3. Prints the first few URLs so we can inspect their structure.
4. Opens the first extracted product URL in the SAME browser session.
5. Prints diagnostics and saves the product-page HTML.

It does not bypass CAPTCHA, access controls, or other security checks.
"""

import time
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


CATEGORY_URL = (
    "https://www.bestbuy.com/site/all-electronics-on-sale/"
    "all-toys-games-crafts-on-sale/pcmcat1690897771006.c"
    "?id=pcmcat1690897771006"
)

MAX_LINKS_TO_PRINT = 10
PAGE_WAIT_SECONDS = 25
MANUAL_WAIT_SECONDS = 180


def wait_for_page(driver):
    """Wait until Chrome reports that document loading has completed."""
    try:
        WebDriverWait(driver, PAGE_WAIT_SECONDS).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
    except TimeoutException:
        print("Warning: document.readyState did not become complete in time.")

    time.sleep(3)


def detect_basic_page_issue(driver):
    """Identify common visible interstitial/error text without bypassing it."""
    try:
        page_text = driver.find_element(By.TAG_NAME, "body").text.lower()
    except WebDriverException:
        return "browser_error"

    checks = {
        "country_selection": [
            "choose a country",
            "select your country",
        ],
        "captcha_or_human_check": [
            "verify you are human",
            "complete the captcha",
            "checking your browser",
        ],
        "access_denied": [
            "access denied",
            "request blocked",
        ],
        "site_error": [
            "we’re sorry, something went wrong",
            "we're sorry, something went wrong",
        ],
    }

    for issue, phrases in checks.items():
        if any(phrase in page_text for phrase in phrases):
            return issue

    return None


def wait_for_manual_action(driver):
    issue = detect_basic_page_issue(driver)

    if not issue:
        return

    if issue in {"access_denied", "captcha_or_human_check"}:
        print(f"\nA security/access page was detected: {issue}")
        print("No automated bypass will be attempted.")
        print("If the site offers a permitted manual action, complete it in Chrome.")
    else:
        print(f"\nPage issue detected: {issue}")
        print("Please complete any normal site selection/action in the opened Chrome window.")

    print(f"Waiting up to {MANUAL_WAIT_SECONDS} seconds for the page to become usable...")

    deadline = time.time() + MANUAL_WAIT_SECONDS
    while time.time() < deadline:
        time.sleep(2)
        current_issue = detect_basic_page_issue(driver)
        if current_issue is None:
            print("Page issue cleared.")
            return

    print("Manual wait ended; continuing with the page as it currently appears.")


def extract_product_links(html, page_url):
    """Extract actual product URLs from anchors whose href contains /product/."""
    soup = BeautifulSoup(html, "html.parser")
    results = []
    seen = set()

    for anchor in soup.select('a[href*="/product/"]'):
        href = anchor.get("href")
        if not href:
            continue

        product_url = urljoin(page_url, href)
        parsed = urlparse(product_url)

        if parsed.scheme not in {"http", "https"}:
            continue

        if parsed.hostname not in {"bestbuy.com", "www.bestbuy.com"}:
            continue

        if "/product/" not in parsed.path:
            continue

        if product_url in seen:
            continue

        seen.add(product_url)

        name = anchor.get_text(" ", strip=True)

        if not name:
            heading = anchor.find(["h2", "h3", "h4"])
            if heading:
                name = heading.get_text(" ", strip=True)

        if not name:
            image = anchor.find("img")
            if image:
                name = image.get("alt", "").strip()

        results.append({
            "name": name or "(name not found in anchor)",
            "url": product_url,
        })

    return results


def print_product_diagnostics(driver, requested_url):
    print("\n========== PRODUCT PAGE DIAGNOSTICS ==========")
    print("Requested URL:", requested_url)
    print("Final browser URL:", driver.current_url)
    print("Final hostname:", urlparse(driver.current_url).hostname)
    print("Browser document title:", driver.title)

    issue = detect_basic_page_issue(driver)
    print("Detected page issue:", issue or "None detected")

    html = driver.page_source
    print("HTML length:", len(html))

    soup = BeautifulSoup(html, "html.parser")
    h1_elements = soup.find_all("h1")
    h2_elements = soup.find_all("h2")
    images = soup.find_all("img")
    json_ld_scripts = soup.find_all("script", attrs={"type": "application/ld+json"})

    print("H1 count:", len(h1_elements))
    print("H2 count:", len(h2_elements))
    print("Image tag count:", len(images))
    print("JSON-LD script count:", len(json_ld_scripts))

    print("\n========== H1 ELEMENTS ==========")
    for index, element in enumerate(h1_elements[:10], start=1):
        print(f"{index}. {element.get_text(' ', strip=True)[:300]}")

    print("\n========== FIRST 10 IMAGE ELEMENTS ==========")
    for index, image in enumerate(images[:10], start=1):
        print(f"\nImage {index}")
        print({
            "src": image.get("src"),
            "data-src": image.get("data-src"),
            "data-lazy-src": image.get("data-lazy-src"),
            "srcset": image.get("srcset"),
            "alt": image.get("alt"),
            "title": image.get("title"),
            "class": image.get("class"),
        })

    print("\n========== JSON-LD PREVIEW ==========")
    for index, script in enumerate(json_ld_scripts[:5], start=1):
        script_text = script.string or script.get_text()
        print(f"\nJSON-LD {index}:")
        print((script_text or "")[:1500])

    body_text = soup.body.get_text(" ", strip=True) if soup.body else ""
    print("\n========== PAGE TEXT PREVIEW ==========")
    print(body_text[:3000])

    with open("debug_product_page.html", "w", encoding="utf-8") as file:
        file.write(html)

    print("\nSaved full product-page HTML to:")
    print("backend/debug_product_page.html")


def main():
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(options=options)

    try:
        print("Opening Best Buy category page...")
        driver.get(CATEGORY_URL)
        wait_for_page(driver)
        wait_for_manual_action(driver)

        # Give product cards a little extra time to render.
        try:
            WebDriverWait(driver, PAGE_WAIT_SECONDS).until(
                lambda d: len(d.find_elements(By.CSS_SELECTOR, 'a[href*="/product/"]')) > 0
            )
        except TimeoutException:
            print("Timed out waiting for product links; checking the current HTML anyway.")

        category_html = driver.page_source
        products = extract_product_links(category_html, driver.current_url)

        print("\n========== CATEGORY PAGE ==========")
        print("Category URL:", driver.current_url)
        print("Extracted product links:", len(products))

        if not products:
            print("No product URLs containing /product/ were found.")
            print("Please share this terminal output; do not change scraper.py yet.")
            return

        print(f"\n========== FIRST {min(MAX_LINKS_TO_PRINT, len(products))} EXTRACTED PRODUCT LINKS ==========")
        for index, product in enumerate(products[:MAX_LINKS_TO_PRINT], start=1):
            print(f"\nProduct {index}")
            print("Name:", product["name"])
            print("URL:", product["url"])

        selected_product = products[0]
        product_url = selected_product["url"]

        print("\n========== OPENING FIRST EXTRACTED PRODUCT ==========")
        print("Selected product:", selected_product["name"])
        print("Selected URL:", product_url)

        driver.get(product_url)
        wait_for_page(driver)
        wait_for_manual_action(driver)

        # Wait briefly for a product heading to appear, if the page is rendering.
        try:
            WebDriverWait(driver, 12).until(
                lambda d: len(d.find_elements(By.TAG_NAME, "h1")) > 0
            )
        except TimeoutException:
            print("No H1 appeared within the additional wait.")

        print_product_diagnostics(driver, product_url)

    except Exception as error:
        print("\nDiagnostic script failed:")
        print(type(error).__name__, str(error))

    finally:
        input("\nPress Enter to close Chrome...")
        driver.quit()


if __name__ == "__main__":
    main()