from pathlib import Path
from urllib.parse import urlparse

from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.common.exceptions import TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait


# First product URL from the latest category-page test output.
PRODUCT_URL = (
    "https://www.bestbuy.com/product/"
    "dell-googlebook-xps-13-4-3k-touchscreen-laptop-snapdragon-x-elite/"
)


def detect_page_issue(html):
    text = BeautifulSoup(html, "html.parser").get_text(
        " ", strip=True
    ).lower()

    issue_messages = {
        "country_selection": [
            "choose a country",
            "select your country"
        ],
        "captcha_or_verification": [
            "verify you are human",
            "complete the captcha",
            "checking your browser"
        ],
        "access_denied": [
            "access denied",
            "request blocked",
            "you don't have permission to access"
        ],
        "browser_error": [
            "this site can't be reached",
            "this webpage is not available",
            "the webpage might be temporarily down"
        ]
    }

    for issue, messages in issue_messages.items():
        if any(message in text for message in messages):
            return issue

    return None


def wait_for_manual_action(driver, timeout=180):
    issue = detect_page_issue(driver.page_source)

    if not issue:
        return

    print(f"\nPossible page issue detected: {issue}")
    print("If Chrome shows a permitted country/consent action,")
    print("complete it manually in the open browser.")
    print("This diagnostic does not bypass CAPTCHA or access controls.")

    try:
        WebDriverWait(driver, timeout).until(
            lambda browser: detect_page_issue(browser.page_source) is None
        )
        print("The page issue message is no longer detected.")
    except TimeoutException:
        print("Timed out waiting for the page issue to clear.")


def main():
    options = Options()
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = None

    try:
        driver = webdriver.Chrome(options=options)

        print("Opening first product URL...")
        driver.get(PRODUCT_URL)

        WebDriverWait(driver, 30).until(
            lambda browser: browser.execute_script(
                "return document.readyState"
            ) == "complete"
        )

        wait_for_manual_action(driver)

        # Give the page a further bounded wait for a meaningful product heading.
        try:
            WebDriverWait(driver, 15).until(
                lambda browser: len(
                    BeautifulSoup(
                        browser.page_source, "html.parser"
                    ).find_all("h1")
                ) > 0
            )
        except TimeoutException:
            print("\nNo H1 appeared within the additional 15-second wait.")

        html = driver.page_source
        soup = BeautifulSoup(html, "html.parser")

        print("\n========== PAGE DIAGNOSTICS ==========")
        print("Requested URL:", PRODUCT_URL)
        print("Final browser URL:", driver.current_url)
        print("Final hostname:", urlparse(driver.current_url).hostname)
        print("Browser document title:", driver.title)
        print("Detected page issue:", detect_page_issue(html) or "None detected")
        print("HTML length:", len(html))
        print("H1 count:", len(soup.find_all("h1")))
        print("H2 count:", len(soup.find_all("h2")))
        print("Image tag count:", len(soup.find_all("img")))

        print("\n========== H1 ELEMENTS ==========")
        for index, element in enumerate(soup.find_all("h1")[:10], start=1):
            print(f"{index}. {element.get_text(' ', strip=True)}")
            print("   attributes:", element.attrs)

        print("\n========== FIRST H2 ELEMENTS ==========")
        for index, element in enumerate(soup.find_all("h2")[:10], start=1):
            print(f"{index}. {element.get_text(' ', strip=True)}")

        print("\n========== FIRST 12 IMAGE ELEMENTS ==========")
        for index, image in enumerate(soup.find_all("img")[:12], start=1):
            print(f"\nImage {index}")
            print({
                "src": image.get("src"),
                "data-src": image.get("data-src"),
                "data-lazy-src": image.get("data-lazy-src"),
                "srcset": image.get("srcset"),
                "alt": image.get("alt"),
                "title": image.get("title"),
                "class": image.get("class")
            })

        print("\n========== JSON-LD STRUCTURED DATA ==========")
        scripts = soup.find_all(
            "script", type="application/ld+json"
        )
        print("JSON-LD script count:", len(scripts))

        for index, script in enumerate(scripts[:8], start=1):
            raw = script.string or script.get_text()
            print(f"\nJSON-LD script {index}:")
            print((raw or "")[:1200])

        print("\n========== PAGE TEXT PREVIEW ==========")
        print(soup.get_text(" ", strip=True)[:2500])

        # Save the exact HTML received by Selenium for deeper inspection.
        output_file = Path("debug_product_page.html")
        output_file.write_text(html, encoding="utf-8")
        print(f"\nSaved full browser HTML to: {output_file.resolve()}")

    except Exception as error:
        print("\nDiagnostic failed:", repr(error))

    finally:
        if driver:
            driver.quit()


if __name__ == "__main__":
    main()