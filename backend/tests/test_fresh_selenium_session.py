from selenium import webdriver
from selenium.common.exceptions import TimeoutException, WebDriverException
from selenium.webdriver.chrome.options import Options
from bs4 import BeautifulSoup

PRODUCT_URL = (
    "https://www.bestbuy.com/product/acer-chromebook-315-15-6-2k-laptop-"
    "mediatek-kompanio-500-series-2025-4gb-memory-64gb-storage-google-ai-"
    "silver/JJ8V8HLKPT/sku/6667575"
)
PAGE_LOAD_TIMEOUT = 45


def main():
    options = Options()
    options.page_load_strategy = "eager"
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-http2")

    driver = None
    try:
        print("Starting a completely fresh Selenium Chrome session...")
        driver = webdriver.Chrome(options=options)
        driver.set_page_load_timeout(PAGE_LOAD_TIMEOUT)
        driver.set_script_timeout(20)

        print(f"Opening product URL directly:\n{PRODUCT_URL}\n")
        try:
            driver.get(PRODUCT_URL)
        except TimeoutException as error:
            print(f"PAGE LOAD TIMEOUT after {PAGE_LOAD_TIMEOUT} seconds: {error}")
            try:
                driver.execute_script("window.stop();")
            except WebDriverException as stop_error:
                print(f"Could not stop page load cleanly: {stop_error}")
        except WebDriverException as error:
            print(f"WEBDRIVER NAVIGATION ERROR: {error}")

        try:
            print("\n--- Fresh Selenium session result ---")
            print(f"Current URL: {driver.current_url}")
            print(f"Title: {driver.title}")
            html = driver.page_source
            print(f"HTML characters: {len(html)}")
            soup = BeautifulSoup(html, "html.parser")
            h1 = soup.find("h1")
            print(f"H1: {h1.get_text(' ', strip=True) if h1 else '<no H1>'}")
            product_json_ld = 0
            for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
                if '"Product"' in (script.string or script.get_text()):
                    product_json_ld += 1
            print(f"Product JSON-LD script candidates: {product_json_ld}")
            body_text = soup.get_text(" ", strip=True).lower()
            for marker in ("access denied", "captcha", "verify you are human", "this site can't be reached"):
                if marker in body_text:
                    print(f"Page marker detected: {marker}")
        except WebDriverException as error:
            print(f"Could not inspect browser state: {error}")

    except Exception as error:
        print(f"Could not start or run fresh Selenium session: {type(error).__name__}: {error}")
    finally:
        if driver:
            print("\nClosing fresh Selenium session...")
            try:
                driver.quit()
            except Exception as error:
                print(f"Browser close warning: {error}")
        print("\nDiagnostic complete. No project files or database records were changed.")


if __name__ == "__main__":
    main()