"""One-request HTTPX diagnostic for a Best Buy product page.

This test does not retry, bypass access controls, or modify project data.
Run from the backend directory with:
    python -m tests.test_httpx_product_streaming
"""

import httpx

PRODUCT_URL = (
    "https://www.bestbuy.com/product/acer-chromebook-315-15-6-2k-laptop-"
    "mediatek-kompanio-500-series-2025-4gb-memory-64gb-storage-google-ai-"
    "silver/JJ8V8HLKPT/sku/6667575"
)


def main():
    print("HTTPX streaming product diagnostic")
    print(f"Product URL: {PRODUCT_URL}")
    print("Sending one GET request with a 90-second timeout...")

    timeout = httpx.Timeout(90.0, connect=20.0)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                      "AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/158.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers=headers) as client:
            with client.stream("GET", PRODUCT_URL) as response:
                print("\n--- Response headers received ---")
                print(f"Status code: {response.status_code}")
                print(f"Final URL: {response.url}")
                print(f"Content-Type: {response.headers.get('content-type', 'Not provided')}")
                print(f"Content-Length: {response.headers.get('content-length', 'Not provided')}")

                content = bytearray()
                for chunk in response.iter_bytes():
                    content.extend(chunk)

                html = bytes(content).decode("utf-8", errors="replace")
                print("\n--- Response body summary ---")
                print(f"HTML bytes received: {len(content)}")
                print(f"HTML characters: {len(html)}")

                from bs4 import BeautifulSoup
                soup = BeautifulSoup(html, "html.parser")
                print(f"Page title: {soup.title.get_text(' ', strip=True) if soup.title else '<no title>'}")
                h1 = soup.find("h1")
                print(f"H1: {h1.get_text(' ', strip=True) if h1 else '<no H1>'}")
                print(f"Product JSON-LD scripts: {len(soup.find_all('script', attrs={'type': 'application/ld+json'}))}")

                if response.status_code in (401, 403, 429):
                    print("\nThe server returned an access/rate-limit status. Do not retry or attempt to bypass it.")

    except httpx.TimeoutException as error:
        print(f"\nHTTPX TIMEOUT: {type(error).__name__}: {error}")
        print("No response was completed within the configured timeout.")
    except httpx.HTTPError as error:
        print(f"\nHTTPX ERROR: {type(error).__name__}: {error}")

    print("\nDiagnostic complete. No project files or database records were changed.")


if __name__ == "__main__":
    main()