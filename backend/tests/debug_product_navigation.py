"""
Diagnose Best Buy product-page navigation using the known-working category page.

Save as:
    backend/tests/debug_product_navigation.py

Run from the backend folder:
    python -m tests.debug_product_navigation

This script does not bypass CAPTCHA, access controls, or security checks.
It extracts links using the project's previously working Best Buy card selector,
then opens only the first extracted product URL and records what Chrome receives.
"""

import json
import time
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait


CATEGORY_URL = "https://www.bestbuy.com/site/searchpage.jsp?st=laptop"
CARD_SELECTOR = "a.product-list-item-link"
WAIT_SECONDS = 30
MANUAL_WAIT_SECONDS = 180


def wait_until_document_ready(driver, timeout=WAIT_SECONDS):
    try:
        WebDriverWait(driver, timeout).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
    except TimeoutException:
        print("WARNING: document.readyState did not become complete.")
    time.sleep(3)


def detect_manual_page_issue(driver):
    try:
        text = driver.find_element(By.TAG_NAME, "body").text.lower()
    except WebDriverException:
        return "unable_to_read_body"

    if "choose a country" in text or "select your country" in text:
        return "country_selection"
    if "verify you are human" in text or "checking your browser" in text:
        return "human_verification"
    if "access denied" in text or "request blocked" in text:
        return "access_denied"
    return None


def wait_for_normal_manual_action(driver):
    issue = detect_manual_page_issue(driver)
    if issue != "country_selection":
        if issue:
            print(f"Page issue detected: {issue}")
        return

    print("\nCountry selection detected.")
    print("Complete the normal country selection in the Chrome window.")
    print(f"Waiting up to {MANUAL_WAIT_SECONDS} seconds...")

    deadline = time.time() + MANUAL_WAIT_SECONDS
    while time.time() < deadline:
        time.sleep(2)
        if detect_manual_page_issue(driver) is None:
            print("Country selection completed.")
            return

    print("Manual wait ended; continuing with the current page.")


def extract_bestbuy_card_links(html, page_url):
    soup = BeautifulSoup(html, "html.parser")
    products = []
    seen = set()

    cards = soup.select(CARD_SELECTOR)
    print(f"Elements matching {CARD_SELECTOR!r}: {len(cards)}")

    for card in cards:
        href = card.get("href")
        if not href:
            continue

        url = urljoin(page_url, href)
        url, _fragment = urldefrag(url)
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            continue
        if (parsed.hostname or "").lower() not in ("bestbuy.com", "www.bestbuy.com"):
            continue
        if "/product/" not in parsed.path.lower():
            continue
        if url in seen:
            continue

        heading = card.select_one("h3.product-title")
        if heading:
            name = heading.get("title") or heading.get_text(" ", strip=True)
        else:
            name = card.get_text(" ", strip=True)

        seen.add(url)
        products.append({"name": name.strip(), "url": url})

    return products


def save_text(filename, content):
    Path(filename).write_text(content, encoding="utf-8")
    print(f"Saved: {Path(filename).resolve()}")


def inspect_product_response(driver, requested_url, navigation_error=None):
    print("\n========== PRODUCT NAVIGATION RESULT ==========")
    print("Requested URL:", requested_url)
    print("Current browser URL:", driver.current_url)

    try:
        print("Browser title:", driver.title)
    except WebDriverException as exc:
        print("Could not read browser title:", repr(exc))

    print("Navigation exception:", repr(navigation_error) if navigation_error else "None")

    try:
        ready_state = driver.execute_script("return document.readyState")
    except WebDriverException as exc:
        ready_state = f"Could not read: {exc!r}"
    print("document.readyState:", ready_state)

    try:
        html = driver.page_source
    except WebDriverException as exc:
        html = ""
        print("Could not read page_source:", repr(exc))

    print("HTML length:", len(html))

    soup = BeautifulSoup(html, "html.parser")
    body_text = soup.body.get_text(" ", strip=True) if soup.body else ""
    print("\n========== PAGE TEXT (FIRST 5000 CHARACTERS) ==========")
    print(body_text[:5000] if body_text else "(No body text found)")

    print("\n========== PAGE HTML (FIRST 2500 CHARACTERS) ==========")
    print(html[:2500] if html else "(No HTML found)")

    save_text("debug_product_navigation.html", html)
    save_text("debug_product_navigation.txt", body_text)

    try:
        driver.save_screenshot("debug_product_navigation.png")
        print("Saved screenshot: debug_product_navigation.png")
    except WebDriverException as exc:
        print("Screenshot could not be saved:", repr(exc))

    # Chrome performance logs may reveal navigation response/error details.
    try:
        entries = driver.get_log("performance")
        relevant = []
        for entry in entries:
            try:
                message = json.loads(entry["message"]).get("message", {})
                method = message.get("method", "")
                params = message.get("params", {})
                if method in (
                    "Network.responseReceived",
                    "Network.loadingFailed",
                    "Network.requestWillBeSent",
                    "Page.frameNavigated",
                ):
                    relevant.append({
                        "method": method,
                        "params": params
                    })
            except (KeyError, TypeError, json.JSONDecodeError):
                continue

        print("\n========== CHROME NETWORK EVENTS (LAST 40) ==========")
        print(json.dumps(relevant[-40:], indent=2)[:16000])
        save_text(
            "debug_product_network_events.json",
            json.dumps(relevant, indent=2)
        )
    except Exception as exc:
        print("Chrome performance logs unavailable:", repr(exc))


def main():
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.set_capability("goog:loggingPrefs", {"performance": "ALL"})

    driver = webdriver.Chrome(options=options)

    try:
        print("Opening known category URL:")
        print(CATEGORY_URL)
        driver.get(CATEGORY_URL)
        wait_until_document_ready(driver)
        wait_for_normal_manual_action(driver)

        try:
            WebDriverWait(driver, WAIT_SECONDS).until(
                lambda d: len(d.find_elements(By.CSS_SELECTOR, CARD_SELECTOR)) > 0
            )
        except TimeoutException:
            print("Timed out waiting for Best Buy product-card selector.")

        category_url = driver.current_url
        category_html = driver.page_source
        products = extract_bestbuy_card_links(category_html, category_url)

        print("\n========== EXTRACTED BEST BUY PRODUCT LINKS ==========")
        print("Product links found:", len(products))

        for index, product in enumerate(products[:10], start=1):
            print(f"\n{index}. {product['name']}")
            print(product["url"])

        if not products:
            print("\nNo product links found with the known Best Buy card selector.")
            print("Category HTML will be saved for inspection.")
            save_text("debug_category_page.html", category_html)
            return

        selected = products[0]
        print("\n========== OPENING FIRST EXTRACTED PRODUCT ==========")
        print("Product name:", selected["name"])
        print("Exact extracted URL:", selected["url"])

        navigation_error = None
        try:
            driver.get(selected["url"])
        except WebDriverException as exc:
            navigation_error = exc
            print("driver.get raised:", repr(exc))

        wait_until_document_ready(driver, timeout=15)
        time.sleep(5)
        inspect_product_response(
            driver,
            requested_url=selected["url"],
            navigation_error=navigation_error
        )

    except Exception as exc:
        print("\nDiagnostic script encountered an error:")
        print(type(exc).__name__, str(exc))

    finally:
        input("\nPress Enter to close Chrome...")
        driver.quit()


if __name__ == "__main__":
    main()