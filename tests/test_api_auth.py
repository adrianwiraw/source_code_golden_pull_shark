import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app.api import require_api_token


class ApiAuthTests(unittest.TestCase):
    def test_requires_configured_token(self):
        with patch("app.api.settings.api_token", ""):
            with self.assertRaises(HTTPException) as raised:
                require_api_token("Bearer anything")

        self.assertEqual(raised.exception.status_code, 503)

    def test_rejects_missing_or_invalid_token(self):
        with patch("app.api.settings.api_token", "a" * 32):
            with self.assertRaises(HTTPException) as raised:
                require_api_token("Bearer " + "b" * 32)

        self.assertEqual(raised.exception.status_code, 401)

    def test_accepts_valid_bearer_token(self):
        token = "a" * 32
        with patch("app.api.settings.api_token", token):
            self.assertIsNone(require_api_token("Bearer " + token))


if __name__ == "__main__":
    unittest.main()
