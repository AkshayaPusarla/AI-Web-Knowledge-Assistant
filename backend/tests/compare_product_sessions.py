"""
Compare Best Buy product-page navigation in:
1. The same Selenium session that opened the category page.
2. A fresh Selenium Chrome session.

Save as:
    backend/tests/compare_product_sessions.py

Run from the backend folder:
    python -m tests.compare_product_sessions

This script uses the known Best Buy category-card selector and does not
bypass CAPTCHA, access controls, or other security checks.
"""

import time
from urllib.parse import urldefrag, urljoin, urlparse

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait


CATEGORY_URL = "https://www.bestbuy.com/site/searchpage.jsp?st=laptop"
CARD_SELECTOR = "a.product-list-item-link"
WAIT_SECONDS = 30


def create_driver():
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    return webdriver.Chrome(options=options)


def wait_ready(driver, timeout=WAIT_SECONDS):
    try:
        WebDriverWait(driver, timeout).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
    except TimeoutException:
        print("Warning: document did not reach readyState=complete.")
    time.sleep(3)


def detect_issue(driver):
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
    if (
        "this site can't be reached" in text
        or "err_http2_protocol_error" in text
        or "err_connection_closed" in text
    ):
        return "chrome_network_error"

    return None


def wait_for_country_selection(driver, timeout=180):
    if detect_issue(driver) != "country_selection":
        return

    print("Country selection detected. Complete it manually in Chrome.")
    print(f"Waiting up to {timeout} seconds...")

    deadline = time.time() + timeout
    while time.time() < deadline:
        time.sleep(2)
        if detect_issue(driver) is None:
            print("Country selection completed.")
            return

    print("Timed out waiting for country selection.")


def extract_first_product(html, base_url):
    soup = BeautifulSoup(html, "html.parser")

    cards = soup.select(CARD_SELECTOR)
    print(f"Product-card elements found: {len(cards)}")

    for card in cards:
        href = card.get("href")
        if not href:
            continue

        url = urljoin(base_url, href)
        url, _fragment = urldefrag(url)
        parsed = urlparse(url)

        if parsed.scheme not in ("http", "https"):
            continue
        if (parsed.hostname or "").lower() not in ("bestbuy.com", "www.bestbuy.com"):
            continue
        if "/product/" not in parsed.path.lower():
            continue

        heading = card.select_one("h3.product-title")
        name = (
            heading.get_text(" ", strip=True)
            if heading
            else card.get_text(" ", strip=True)
        )
        return {"name": name, "url": url}

    return None


def report_result(label, driver, requested_url):
    try:
        title = driver.title
    except WebDriverException as exc:
        title = f"Could not read title: {exc!r}"

    try:
        html = driver.page_source
    except WebDriverException as exc:
        html = ""
        print("Could not read HTML:", repr(exc))

    soup = BeautifulSoup(html, "html.parser")
    body_text = soup.body.get_text(" ", strip=True) if soup.body else ""

    print(f"\n========== {label} ==========")
    print("Requested URL:", requested_url)
    print("Final URL:", driver.current_url)
    print("Title:", title)
    print("Detected issue:", detect_issue(driver) or "None detected")
    print("HTML length:", len(html))
    print("H1:", [
        h.get_text(" ", strip=True)
        for h in soup.find_all("h1")[:5]
    ])
    print("Body text preview:", body_text[:1800] or "(empty)")

    return {
        "label": label,
        "requested_url": requested_url,
        "final_url": driver.current_url,
        "title": title,
        "issue": detect_issue(driver),
        "html_length": len(html),
        "body_preview": body_text[:1800],
    }


def navigate_and_report(driver, label, product_url):
    navigation_error = None
    try:
        driver.get(product_url)
    except WebDriverException as exc:
        navigation_error = repr(exc)

    wait_ready(driver, timeout=15)
    result = report_result(label, driver, product_url)
    result["navigation_exception"] = navigation_error
    if navigation_error:
        print("Navigation exception:", navigation_error)
    return result


def main():
    same_session_driver = None
    fresh_driver = None

    try:
        print("========== TEST 1: CATEGORY THEN PRODUCT IN SAME SESSION ==========")
        same_session_driver = create_driver()
        same_session_driver.get(CATEGORY_URL)
        wait_ready(same_session_driver)
        wait_for_country_selection(same_session_driver)

        try:
            WebDriverWait(same_session_driver, WAIT_SECONDS).until(
                lambda d: len(d.find_elements(By.CSS_SELECTOR, CARD_SELECTOR)) > 0
            )
        except TimeoutException:
            print("Timed out waiting for category product cards.")

        product = extract_first_product(
            same_session_driver.page_source,
            same_session_driver.current_url
        )

        if not product:
            print("No product URL found. Cannot continue comparison.")
            return

        print("\nSelected product:", product["name"])
        print("Selected product URL:", product["url"])

        same_result = navigate_and_report(
            same_session_driver,
            "SAME SELENIUM SESSION",
            product["url"]
        )

        print("\n========== TEST 2: SAME PRODUCT IN FRESH CHROME SESSION ==========")
        fresh_driver = create_driver()
        fresh_result = navigate_and_report(
            fresh_driver,
            "FRESH SELENIUM SESSION",
            product["url"]
        )

        print("\n========== COMPARISON ==========")
        for key in ("title", "issue", "html_length", "final_url", "navigation_exception"):
            print(f"\n{key}:")
            print("  Same session:", same_result.get(key))
            print("  Fresh session:", fresh_result.get(key))

        print("\nInterpretation:")
        if (
            same_result.get("issue") == "chrome_network_error"
            and fresh_result.get("issue") == "chrome_network_error"
        ):
            print(
                "Both sessions show a Chrome network error. "
                "This suggests the issue is not limited to reusing the category session."
            )
        elif (
            same_result.get("issue") == "chrome_network_error"
            and fresh_result.get("issue") is None
        ):
            print(
                "Fresh session loaded without the detected Chrome network error, "
                "while the reused session failed. Session reuse may be a factor."
            )
        elif (
            same_result.get("issue") is None
            and fresh_result.get("issue") == "chrome_network_error"
        ):
            print(
                "Reused session loaded without the detected Chrome network error, "
                "while the fresh session failed. Session context may be a factor."
            )
        else:
            print(
                "The results need manual review. Compare titles, final URLs, "
                "HTML lengths, and body previews above."
            )

    except Exception as exc:
        print("\nComparison script failed:")
        print(type(exc).__name__, str(exc))

    finally:
        input("\nPress Enter to close the browser sessions...")
        if fresh_driver:
            fresh_driver.quit()
        if same_session_driver:
            same_session_driver.quit()


if __name__ == "__main__":
    main()