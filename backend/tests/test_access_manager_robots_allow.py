"""
Offline tests for robots.txt allowed and missing-file behaviour.

Run from the backend folder:
    python -m tests.test_access_manager_robots_allow
"""

from unittest.mock import patch

from app.services import access_manager


class FakeResponse:
    def __init__(
        self,
        status_code,
        text="",
        url="https://example.test/",
        headers=None,
    ):
        self.status_code = status_code
        self.text = text
        self.url = url
        self.headers = headers or {}


class FakeClient:
    def __init__(self, response, **kwargs):
        self.response = response
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def get(self, url):
        self.calls.append(url)
        return self.response


class FakeDatabase:
    def __init__(self):
        self.logs = []
        self.commit_count = 0

    def add(self, item):
        self.logs.append(item)

    def commit(self):
        self.commit_count += 1


def run_allowed_flow(robots_response, expected_robots_status):
    page_url = "https://example.test/public/page"

    robots_client = FakeClient(
        robots_response,
        url="https://example.test/robots.txt",
    )
    page_response = FakeResponse(
        200,
        text="<html><body>Example useful page content</body></html>",
        url=page_url,
        headers={"content-type": "text/html; charset=utf-8"},
    )
    page_client = FakeClient(page_response, url=page_url)
    fake_db = FakeDatabase()

    result_data = {
        "url": page_url,
        "content": "Useful page content " * 10,
        "reviews": [],
        "products": [],
        "product_details": [],
        "product_metadata": {},
    }

    with patch.object(
        access_manager.httpx,
        "Client",
        side_effect=[robots_client, page_client],
    ), patch.object(
        access_manager,
        "_build_result",
        return_value=result_data.copy(),
    ), patch.object(
        access_manager,
        "_is_useful_result",
        return_value=True,
    ):
        result = access_manager.access_website(
            page_url,
            website_id=999,
            db=fake_db,
        )

    assert robots_client.calls == ["https://example.test/robots.txt"]
    assert page_client.calls == [page_url]
    assert result["access_method"] == "httpx"

    assert len(fake_db.logs) == 2
    assert fake_db.logs[0].access_method == "robots"
    assert fake_db.logs[0].access_status == expected_robots_status
    assert fake_db.logs[1].access_method == "httpx"
    assert fake_db.logs[1].access_status == "success"


def test_allowed_robots_rules_continue_to_page():
    robots_response = FakeResponse(
        200,
        text="User-agent: *\nDisallow: /private\n",
        url="https://example.test/robots.txt",
    )

    run_allowed_flow(
        robots_response,
        expected_robots_status="allowed",
    )
    print("PASS: robots.txt allowed the URL.")
    print("PASS: HTTPX requested the webpage and recorded success.")


def test_missing_robots_file_allows_page_request():
    for status_code in (404, 410):
        robots_response = FakeResponse(
            status_code,
            text="Not found",
            url="https://example.test/robots.txt",
        )

        run_allowed_flow(
            robots_response,
            expected_robots_status="not_found_allow",
        )

    print("PASS: robots.txt HTTP 404 allowed the page request.")
    print("PASS: robots.txt HTTP 410 allowed the page request.")
    print("PASS: Both missing-file cases were logged correctly.")


if __name__ == "__main__":
    test_allowed_robots_rules_continue_to_page()
    test_missing_robots_file_allows_page_request()
    print("\nAll robots.txt allowed-flow tests passed.")