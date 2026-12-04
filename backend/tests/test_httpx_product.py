"""Single-URL diagnostic: check whether Best Buy serves a product page to HTTPX.

This script makes one ordinary HTTP GET request. It does not attempt to bypass
CAPTCHAs, access controls, login walls, or other site protections.
"""

import re
import httpx
from bs4 import BeautifulSoup

PRODUCT_URL = (
    "https://www.bestbuy.com/product/acer-chromebook-315-15-6-2k-laptop-"
    "mediatek-kompanio-500-series-2025-4gb-memory-64gb-storage-google-ai-"
    "silver/JJ8V8HLKPT/sku/6667575"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/158.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def main():
    print("HTTPX single-product diagnostic")
    print("Product URL:", PRODUCT_URL)
    print("Sending one standard HTTP GET request...\n")

    try:
        with httpx.Client(
            headers=HEADERS,
            follow_redirects=True,
            timeout=httpx.Timeout(30.0),
        ) as client:
            response = client.get(PRODUCT_URL)

        html = response.text
        soup = BeautifulSoup(html, "html.parser")
        title = soup.title.get_text(" ", strip=True) if soup.title else "<no title>"
        h1 = soup.find("h1")
        heading = h1.get_text(" ", strip=True) if h1 else "<no H1>"
        product_jsonld = 0

        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw = script.string or script.get_text()
            if not raw:
                continue
            # Count Product schema declarations without assuming a particular JSON-LD shape.
            product_jsonld += len(re.findall(r'"@type"\s*:\s*"Product"', raw, re.I))

        body_text = soup.get_text(" ", strip=True).lower()
        indicators = {
            "captcha_or_human_check": any(
                phrase in body_text
                for phrase in ("verify you are human", "complete the captcha", "checking your browser")
            ),
            "access_denied_or_blocked": any(
                phrase in body_text
                for phrase in ("access denied", "request blocked", "not authorized")
            ),
            "country_selection": any(
                phrase in body_text
                for phrase in ("select your country", "choose a country")
            ),
        }

        print("--- HTTPX RESULT ---")
        print("Status code:", response.status_code)
        print("Final URL:", response.url)
        print("Content-Type:", response.headers.get("content-type", "<missing>"))
        print("HTML characters:", len(html))
        print("Title:", title)
        print("H1:", heading)
        print("Product JSON-LD declarations:", product_jsonld)
        print("Page indicators:", indicators)

        if response.status_code == 200 and product_jsonld:
            print("\nResult: HTTPX received a page containing Product JSON-LD.")
        elif response.status_code == 200 and (title != "<no title>" or heading != "<no H1>"):
            print("\nResult: HTTPX received HTML, but Product JSON-LD was not detected.")
        else:
            print("\nResult: HTTPX did not receive a clearly usable product page.")

    except httpx.TimeoutException as error:
        print("HTTPX TIMEOUT:", repr(error))
    except httpx.RequestError as error:
        print("HTTPX REQUEST ERROR:", repr(error))
    except Exception as error:
        print("UNEXPECTED ERROR:", type(error).__name__, str(error))

    print("\nDiagnostic complete. No project files or database records were changed.")


if __name__ == "__main__":
    main()