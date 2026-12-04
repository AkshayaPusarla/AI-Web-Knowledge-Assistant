"""
Offline tests for robots.txt restrictions and failures.

Run from the backend folder:
    python -m tests.test_access_manager_robots
"""

from types import SimpleNamespace
from unittest.mock import patch

import httpx

from app.services import access_manager


class FakeResponse:
    def __init__(self, status_code, text="", url="https://example.test/robots.txt"):
        self.status_code = status_code
        self.text = text
        self.url = url


class FakeClient:
    def __init__(self, outcome, **kwargs):
        self.outcome = outcome
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def get(self, url):
        self.calls.append(url)
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome


class FakeDatabase:
    def __init__(self):
        self.logs = []
        self.commit_count = 0

    def add(self, item):
        self.logs.append(item)

    def commit(self):
        self.commit_count += 1


def run_blocked_robots_test(response, expected_status, expected_diagnostic):
    fake_client = FakeClient(response)
    fake_db = FakeDatabase()
    page_url = "https://example.test/private/page"

    with patch.object(
        access_manager.httpx, "Client", return_value=fake_client
    ), patch.object(
        access_manager, "scrape_website"
    ) as mocked_selenium:
        try:
            access_manager.access_website(
                page_url,
                website_id=999,
                db=fake_db,
            )
        except access_manager.WebsiteAccessError as error:
            assert error.access_status == expected_diagnostic
        else:
            raise AssertionError("Expected WebsiteAccessError was not raised")

    assert fake_client.calls == ["https://example.test/robots.txt"]
    assert mocked_selenium.call_count == 0

    assert len(fake_db.logs) == 1
    assert fake_db.logs[0].access_method == "robots"
    assert fake_db.logs[0].access_status == expected_status
    assert fake_db.commit_count == 1


def test_disallowed_url_stops_before_page_request():
    robots_text = "User-agent: *\nDisallow: /private\n"
    response = FakeResponse(200, robots_text)

    run_blocked_robots_test(
        response,
        expected_status="disallowed",
        expected_diagnostic="robots_disallowed",
    )
    print("PASS: robots.txt disallowed the URL and scraping stopped.")
    print("PASS: No webpage request or Selenium fallback was started.")


def test_robots_http_403_stops_access():
    response = FakeResponse(403, "Forbidden")

    run_blocked_robots_test(
        response,
        expected_status="check_restricted",
        expected_diagnostic="robots_unavailable",
    )
    print("PASS: robots.txt HTTP 403 stopped access.")
    print("PASS: The restriction was logged; Selenium was not started.")


def test_robots_timeout_stops_access():
    fake_client = FakeClient(httpx.TimeoutException("simulated robots timeout"))
    fake_db = FakeDatabase()
    page_url = "https://example.test/private/page"

    with patch.object(
        access_manager.httpx, "Client", return_value=fake_client
    ), patch.object(
        access_manager, "scrape_website"
    ) as mocked_selenium:
        try:
            access_manager.access_website(
                page_url,
                website_id=999,
                db=fake_db,
            )
        except access_manager.WebsiteAccessError as error:
            assert error.access_status == "robots_unavailable"
            assert error.diagnostic_code == "ROBOTS_CHECK_FAILED"
        else:
            raise AssertionError("Expected WebsiteAccessError was not raised")

    assert fake_client.calls == ["https://example.test/robots.txt"]
    assert mocked_selenium.call_count == 0
    assert len(fake_db.logs) == 1
    assert fake_db.logs[0].access_method == "robots"
    assert fake_db.logs[0].access_status == "check_timeout"
    assert fake_db.commit_count == 1

    print("PASS: robots.txt timeout stopped access.")
    print("PASS: The timeout was logged; Selenium was not started.")


if __name__ == "__main__":
    test_disallowed_url_stops_before_page_request()
    test_robots_http_403_stops_access()
    test_robots_timeout_stops_access()
    print("\nAll robots.txt protection tests passed.")