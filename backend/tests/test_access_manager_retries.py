"""
Offline tests for the Automated Website Access and Fallback Manager.

These tests use mocked HTTPX responses. They do not contact real websites.
Run from the backend folder:
    python -m tests.test_access_manager_retries
"""

from unittest.mock import patch

from app.services import access_manager


class FakeResponse:
    def __init__(self, status_code, url="https://example.test/"):
        self.status_code = status_code
        self.url = url


class FakeClient:
    def __init__(self, responses, **kwargs):
        self.responses = list(responses)
        self.calls = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def get(self, url):
        self.calls += 1
        if not self.responses:
            raise AssertionError("Unexpected extra HTTPX request")
        return self.responses.pop(0)


class FakeDatabase:
    def __init__(self):
        self.logs = []
        self.commit_count = 0

    def add(self, item):
        self.logs.append(item)

    def commit(self):
        self.commit_count += 1


def test_retries_503_then_succeeds():
    """Two temporary 503 responses should be followed by a third attempt."""
    fake_client = FakeClient([
        FakeResponse(503),
        FakeResponse(503),
        FakeResponse(200),
    ])
    fake_db = FakeDatabase()

    with patch.object(
        access_manager.httpx,
        "Client",
        return_value=fake_client,
    ), patch.object(access_manager.time, "sleep") as mocked_sleep:
        response = access_manager._get_httpx_response_with_retries(
            "https://example.test/",
            website_id=999,
            db=fake_db,
        )

    assert response.status_code == 200
    assert fake_client.calls == 3
    assert mocked_sleep.call_count == 2
    assert len(fake_db.logs) == 2
    assert all(log.access_status == "retrying" for log in fake_db.logs)

    print("PASS: 503, 503, 200 -> three attempts, then success.")
    print("PASS: two retry log entries were recorded.")
    print("PASS: two retry delays were requested.")


def test_403_is_not_retried_by_retry_helper():
    """The retry helper must return 403 immediately."""
    fake_client = FakeClient([
        FakeResponse(403),
        FakeResponse(200),
    ])
    fake_db = FakeDatabase()

    with patch.object(
        access_manager.httpx,
        "Client",
        return_value=fake_client,
    ), patch.object(access_manager.time, "sleep") as mocked_sleep:
        response = access_manager._get_httpx_response_with_retries(
            "https://example.test/restricted",
            website_id=999,
            db=fake_db,
        )

    assert response.status_code == 403
    assert fake_client.calls == 1
    assert mocked_sleep.call_count == 0
    assert fake_db.logs == []

    print("PASS: HTTP 403 was not retried by the retry helper.")


def test_403_stops_access_and_does_not_launch_selenium():
    """
    The complete access flow must log HTTP 403 and stop.
    Selenium must not be used as a way around an access restriction.
    """
    fake_response = FakeResponse(
        403,
        url="https://example.test/restricted",
    )
    fake_db = FakeDatabase()

    with patch.object(
        access_manager,
        "_check_robots_permission",
    ), patch.object(
        access_manager,
        "_get_httpx_response_with_retries",
        return_value=fake_response,
    ), patch.object(
        access_manager,
        "scrape_website",
    ) as mocked_selenium:
        try:
            access_manager.access_website(
                "https://example.test/restricted",
                website_id=999,
                db=fake_db,
            )
        except access_manager.WebsiteAccessError as error:
            assert error.status_code == 403
            assert error.diagnostic_code == "HTTP_403_BLOCKED"
        else:
            raise AssertionError("Expected WebsiteAccessError for HTTP 403")

    assert mocked_selenium.call_count == 0
    assert len(fake_db.logs) == 1

    log = fake_db.logs[0]
    assert log.access_method == "httpx"
    assert log.access_status == "blocked"
    assert log.status_code == 403
    assert "403" in log.error_message

    print("PASS: Full access flow detected HTTP 403.")
    print("PASS: HTTP 403 was recorded in the access log.")
    print("PASS: Selenium fallback was not launched.")


def test_429_stops_access_and_does_not_launch_selenium():
    """
    HTTP 429 is rate limiting, not a reason to switch to Selenium.
    The access manager should stop and record the event.
    """
    fake_response = FakeResponse(
        429,
        url="https://example.test/rate-limited",
    )
    fake_db = FakeDatabase()

    with patch.object(
        access_manager,
        "_check_robots_permission",
    ), patch.object(
        access_manager,
        "_get_httpx_response_with_retries",
        return_value=fake_response,
    ), patch.object(
        access_manager,
        "scrape_website",
    ) as mocked_selenium:
        try:
            access_manager.access_website(
                "https://example.test/rate-limited",
                website_id=999,
                db=fake_db,
            )
        except access_manager.WebsiteAccessError as error:
            assert error.status_code == 429
            assert error.diagnostic_code == "HTTP_429_RATE_LIMITED"
        else:
            raise AssertionError("Expected WebsiteAccessError for HTTP 429")

    assert mocked_selenium.call_count == 0
    assert len(fake_db.logs) == 1

    log = fake_db.logs[0]
    assert log.access_method == "httpx"
    assert log.access_status == "blocked"
    assert log.status_code == 429

    print("PASS: Full access flow detected HTTP 429.")
    print("PASS: HTTP 429 was recorded in the access log.")
    print("PASS: Selenium fallback was not launched.")


if __name__ == "__main__":
    test_retries_503_then_succeeds()
    test_403_is_not_retried_by_retry_helper()
    test_403_stops_access_and_does_not_launch_selenium()
    test_429_stops_access_and_does_not_launch_selenium()
    print("\nAll access manager tests passed.")
