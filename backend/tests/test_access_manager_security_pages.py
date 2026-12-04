"""
Offline tests for CAPTCHA and login-page detection.

These tests use mocked HTTPX responses and do not contact real websites.
Run from the backend folder:
    python -m tests.test_access_manager_security_pages
"""

from unittest.mock import patch

from app.services import access_manager


class FakeResponse:
    def __init__(self, html, status_code=200, url="https://example.test/"):
        self.status_code = status_code
        self.url = url
        self.text = html
        self.headers = {"content-type": "text/html; charset=utf-8"}


class FakeDatabase:
    def __init__(self):
        self.logs = []
        self.commit_count = 0

    def add(self, item):
        self.logs.append(item)

    def commit(self):
        self.commit_count += 1


def run_security_page_test(html, expected_status, expected_diagnostic):
    fake_db = FakeDatabase()
    fake_response = FakeResponse(html)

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
                "https://example.test/restricted-page",
                website_id=999,
                db=fake_db,
            )
        except access_manager.WebsiteAccessError as error:
            assert error.access_status == expected_status
            assert error.diagnostic_code == expected_diagnostic
        else:
            raise AssertionError(
                f"Expected WebsiteAccessError with status {expected_status}"
            )

    # Security pages must stop the flow instead of invoking Selenium.
    assert mocked_selenium.call_count == 0

    # Exactly one page-access event should be written.
    assert len(fake_db.logs) == 1
    log = fake_db.logs[0]
    assert log.access_method == "httpx"
    assert log.access_status == expected_status
    assert log.status_code == 200

    return log


def test_captcha_page_stops_access():
    html = """
    <html>
      <head><title>Security verification</title></head>
      <body>
        <h1>Verify you are human</h1>
        <p>Complete the captcha to continue.</p>
      </body>
    </html>
    """

    log = run_security_page_test(
        html,
        expected_status="captcha",
        expected_diagnostic="CAPTCHA_DETECTED",
    )

    assert "captcha" in log.error_message.lower()
    print("PASS: CAPTCHA page was detected and logged.")
    print("PASS: Selenium fallback was not launched for CAPTCHA.")


def test_login_page_stops_access():
    html = """
    <html>
      <head><title>Sign in</title></head>
      <body>
        <h1>Sign in to continue</h1>
        <p>Please log in to continue to this page.</p>
      </body>
    </html>
    """

    log = run_security_page_test(
        html,
        expected_status="login_required",
        expected_diagnostic="LOGIN_REQUIRED",
    )

    assert "login" in log.error_message.lower()
    print("PASS: Login-required page was detected and logged.")
    print("PASS: Selenium fallback was not launched for login page.")


if __name__ == "__main__":
    test_captcha_page_stops_access()
    test_login_page_stops_access()
    print("\nAll CAPTCHA and login detection tests passed.")