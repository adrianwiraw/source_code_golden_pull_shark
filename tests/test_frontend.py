import unittest
from unittest.mock import patch

from frontend.app import app


class FrontendTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()

    def test_dashboard_renders_without_exposing_a_token(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Control room", response.data)
        self.assertIn(b"sessionStorage", response.data)

    @patch("frontend.app.httpx.request")
    def test_proxy_forwards_bearer_token_to_fixed_backend_route(self, request):
        request.return_value.status_code = 200
        request.return_value.content = b'{"ok":true}'
        request.return_value.headers = {"content-type": "application/json"}

        response = self.client.get(
            "/api/status", headers={"Authorization": "Bearer test-secret"}
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"ok": True})
        request.assert_called_once()
        self.assertEqual(request.call_args.args[:2], ("GET", "http://127.0.0.1:8000/status"))
        self.assertEqual(
            request.call_args.kwargs["headers"],
            {"Authorization": "Bearer test-secret"},
        )

    @patch("frontend.app.httpx.request")
    def test_proxy_rejects_unknown_routes_without_calling_backend(self, request):
        response = self.client.get("/api/anything")

        self.assertEqual(response.status_code, 404)
        request.assert_not_called()

    @patch("frontend.app.httpx.request")
    def test_proxy_returns_gateway_error_when_backend_is_unavailable(self, request):
        import httpx

        request.side_effect = httpx.ConnectError("unavailable")

        response = self.client.get("/api/status")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json, {"error": "bot_api_unavailable"})
