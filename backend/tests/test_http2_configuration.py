"""
Compare Best Buy product navigation with two Selenium Chrome configurations.

Test A: Standard Chrome configuration.
Test B: Chrome with HTTP/2 disabled.

The same user-confirmed working Lenovo product URL is used in both tests.

Save as:
    backend/tests/test_http2_configuration.py

Run from the backend folder:
    python -m tests.test_http2_configuration

This is a diagnostic experiment, not a bypass. It does not disable or evade
Best Buy access controls, CAPTCHA, or other security checks.
"""

import time
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait


PRODUCT_URL = (
    "https://www.bestbuy.com/product/"
    "lenovo-yoga-7i-2-in-1-16-2k-oled-touchscreen-laptop-intel-core-ultra-5-"
    "processor-322-2026-8gb-memory-512gb-storage-luna-grey/"
    "J3PT7K8V57/sku/6688420"
)

PAGE_WAIT_SECONDS = 25


def create_driver(disable_http2=False):
    options = Options()
    options.add_argument("--start-maximized")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    if disable_http2:
        options.add_argument("--disable-http2")

    return webdriver.Chrome(options=options)


def inspect_page(driver, test_name):
    try:
        WebDriverWait(driver, PAGE_WAIT_SECONDS).until(
            lambda d: d.execute_script("return document.readyState") == "complete"
        )
    except TimeoutException:
        print("Warning: document.readyState did not become complete in time.")

    time.sleep(4)

    try:
        title = driver.title
    except WebDriverException as exc:
        title = f"Could not read title: {exc!r}"

    try:
        current_url = driver.current_url
    except WebDriverException as exc:
        current_url = f"Could not read URL: {exc!r}"

    try:
        html = driver.page_source
    except WebDriverException as exc:
        html = ""
        print("Could not read page source:", repr(exc))

    soup = BeautifulSoup(html, "html.parser")
    body_text = soup.body.get_text(" ", strip=True) if soup.body else ""

    lowered = body_text.lower()
    if (
        "err_http2_protocol_error" in lowered
        or "err_connection_closed" in lowered
        or "this site can’t be reached" in lowered
        or "this site can't be reached" in lowered
    ):
        status = "CHROME_NETWORK_ERROR"
    elif (
        soup.find("h1")
        and (
            "lenovo" in soup.find("h1").get_text(" ", strip=True).lower()
            or "yoga" in soup.find("h1").get_text(" ", strip=True).lower()
        )
    ):
        status = "PRODUCT_PAGE_CONTENT_FOUND"
    else:
        status = "INCONCLUSIVE - inspect page content"

    print(f"\n========== {test_name} ==========")
    print("Requested URL:", PRODUCT_URL)
    print("Final URL:", current_url)
    print("Browser title:", title)
    print("Result:", status)
    print("HTML length:", len(html))
    print("H1 headings:", [
        h.get_text(" ", strip=True)
        for h in soup.find_all("h1")[:5]
    ])
    print("Body text preview:")
    print(body_text[:2500] or "(No body text found)")

    return {
        "test": test_name,
        "title": title,
        "url": current_url,
        "status": status,
        "html_length": len(html),
        "body_preview": body_text[:2500],
        "html": html,
    }


def run_test(test_name, disable_http2):
    driver = None
    try:
        print(f"\nStarting {test_name}...")
        print("HTTP/2 disabled:", disable_http2)

        driver = create_driver(disable_http2=disable_http2)
        driver.get(PRODUCT_URL)

        return inspect_page(driver, test_name)

    except WebDriverException as exc:
        print(f"{test_name} raised a Selenium/WebDriver error:")
        print(repr(exc))
        return {
            "test": test_name,
            "status": "WEBDRIVER_EXCEPTION",
            "error": repr(exc),
        }

    finally:
        if driver:
            driver.quit()


def main():
    print("Best Buy Selenium HTTP/2 configuration comparison")
    print("Using the same Lenovo product URL for both tests.")
    print("No access-control or CAPTCHA bypass is attempted.")

    standard_result = run_test(
        "TEST A - STANDARD CHROME",
        disable_http2=False
    )

    modified_result = run_test(
        "TEST B - CHROME WITH HTTP/2 DISABLED",
        disable_http2=True
    )

    print("\n========== FINAL COMPARISON ==========")
    print("Standard Chrome:", standard_result.get("status"))
    print("HTTP/2 disabled:", modified_result.get("status"))

    if (
        standard_result.get("status") == "CHROME_NETWORK_ERROR"
        and modified_result.get("status") == "PRODUCT_PAGE_CONTENT_FOUND"
    ):
        print(
            "\nThe HTTP/2-disabled test loaded product content while the "
            "standard test failed. This suggests HTTP/2 negotiation may be "
            "involved in this environment."
        )
    elif (
        standard_result.get("status") == "CHROME_NETWORK_ERROR"
        and modified_result.get("status") == "CHROME_NETWORK_ERROR"
    ):
        print(
            "\nBoth configurations failed with a Chrome network error. "
            "Disabling HTTP/2 did not resolve the issue in this test."
        )
    else:
        print(
            "\nThe results are not conclusive. Compare the titles, final URLs, "
            "H1 headings, and body previews above."
        )

    print(
        "\nNote: a successful page load in this experiment does not prove "
        "HTTP/2 was the only cause; repeat testing may be needed."
    )


if __name__ == "__main__":
    main()