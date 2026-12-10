import unittest

from app.api.access_log_routes import build_diagnostic


class AccessDiagnosticMessageTests(unittest.TestCase):
    def test_robots_disallowed_explains_that_page_was_not_requested(self):
        result = build_diagnostic("disallowed", 200)
        self.assertIn("robots.txt", result["user_message"])
        self.assertFalse(result["retryable"])

    def test_captcha_explains_automation_stopped(self):
        result = build_diagnostic("captcha")
        self.assertIn("CAPTCHA", result["user_message"])
        self.assertFalse(result["retryable"])

    def test_login_explains_no_bypass(self):
        result = build_diagnostic("login_required")
        self.assertIn("does not use credentials", result["user_message"])

    def test_http_403_has_explicit_explanation(self):
        result = build_diagnostic("blocked", 403)
        self.assertIn("HTTP 403", result["user_message"])

    def test_http_429_has_rate_limit_explanation(self):
        result = build_diagnostic("blocked", 429)
        self.assertIn("HTTP 429", result["user_message"])


if __name__ == "__main__":
    unittest.main()
