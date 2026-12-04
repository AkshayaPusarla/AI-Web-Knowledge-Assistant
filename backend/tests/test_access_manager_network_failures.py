"""
Offline tests for transient HTTPX network failures and Selenium fallback.
Run from the backend folder:
    python -m tests.test_access_manager_network_failures
"""

from unittest.mock import patch
import httpx

from app.services import access_manager


class FakeClient:
    def __init__(self, errors, **kwargs):
        self.errors = list(errors)
        self.calls = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def get(self, url):
        self.calls += 1
        if not self.errors:
            raise AssertionError("Unexpected extra HTTPX request")
        outcome = self.errors.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


class FakeDatabase:
    def __init__(self):
        self.logs = []
        self.commit_count = 0

    def add(self, item):
        self.logs.append(item)

    def commit(self):
        self.commit_count += 1


def run_network_failure_test(error_factory, expected_httpx_status):
    fake_client = FakeClient([
        error_factory(),
        error_factory(),
        error_factory(),
    ])
    fake_db = FakeDatabase()

    selenium_result = {
        "content": "Useful webpage content. " * 10,
        "reviews": [],
        "products": [],
        "product_details": [],
        "product_metadata": {},
        "url": "https://example.test/",
    }

    with patch.object(
        access_manager, "_check_robots_permission"
    ), patch.object(
        access_manager.httpx, "Client", return_value=fake_client
    ), patch.object(
        access_manager.time, "sleep"
    ) as mocked_sleep, patch.object(
        access_manager, "scrape_website",
        return_value=selenium_result.copy()
    ) as mocked_selenium:
        result = access_manager.access_website(
            "https://example.test/",
            website_id=999,
            db=fake_db,
        )

    assert fake_client.calls == 3
    assert mocked_sleep.call_count == 2
    assert mocked_selenium.call_count == 1
    assert result["access_method"] == "selenium"

    httpx_logs = [
        log for log in fake_db.logs if log.access_method == "httpx"
    ]
    assert len(httpx_logs) == 3
    assert [log.access_status for log in httpx_logs] == [
        "retrying", "retrying", expected_httpx_status
    ]

    selenium_logs = [
        log for log in fake_db.logs if log.access_method == "selenium"
    ]
    assert len(selenium_logs) == 1
    assert selenium_logs[0].access_status == "success"


def test_timeout_retries_then_uses_selenium():
    run_network_failure_test(
        lambda: httpx.TimeoutException("simulated timeout"),
        "timeout",
    )
    print("PASS: HTTPX timeout was retried three times.")
    print("PASS: Timeout attempts were logged.")
    print("PASS: Selenium fallback succeeded after HTTPX retries.")


def test_connection_error_retries_then_uses_selenium():
    run_network_failure_test(
        lambda: httpx.ConnectError("simulated connection error"),
        "connection_error",
    )
    print("PASS: HTTPX connection error was retried three times.")
    print("PASS: Connection-error attempts were logged.")
    print("PASS: Selenium fallback succeeded after HTTPX retries.")


if __name__ == "__main__":
    test_timeout_retries_then_uses_selenium()
    test_connection_error_retries_then_uses_selenium()
    print("\nAll network failure tests passed.")