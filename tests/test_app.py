import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from chime.app import create_app
from tests.test_domain import VALID


class WsgiClient:
    def __init__(self, app):
        self.app = app

    def request(self, path, method="GET", payload=None, headers=None, raw_body=None):
        body = raw_body if raw_body is not None else (json.dumps(payload).encode("utf-8") if payload is not None else b"")
        request_headers = headers or {}
        parsed_path = urlsplit(path)
        environ = {
            "REQUEST_METHOD": method,
            "PATH_INFO": parsed_path.path,
            "QUERY_STRING": parsed_path.query,
            "CONTENT_LENGTH": str(len(body)),
            "CONTENT_TYPE": request_headers.get("Content-Type", "application/json" if payload is not None or raw_body is not None else ""),
            "HTTP_AUTHORIZATION": request_headers.get("Authorization", ""),
            "wsgi.input": io.BytesIO(body),
        }
        captured = {}
        def start_response(status, response_headers):
            captured["status"] = status
            captured["headers"] = dict(response_headers)
        response = b"".join(self.app(environ, start_response))
        try:
            data = json.loads(response.decode("utf-8")) if response else None
        except json.JSONDecodeError:
            data = response
        return captured, data


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        app = create_app(Path(self.temp_dir.name) / "app.sqlite3", api_token="test-secret")
        self.client = WsgiClient(app)
        self.auth = {"Authorization": "Bearer test-secret", "Content-Type": "application/json"}

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_health_is_public_and_includes_security_headers(self):
        response, payload = self.client.request("/api/v1/health")
        self.assertEqual(response["status"], "200 OK")
        self.assertEqual(payload["status"], "ok")
        self.assertEqual(response["headers"]["X-Frame-Options"], "DENY")
        self.assertIn("Content-Security-Policy", response["headers"])
        self.assertEqual(len(response["headers"]["X-Request-ID"]), 32)

    def test_readiness_is_public_and_confirms_database_access(self):
        response, payload = self.client.request("/api/v1/ready")
        self.assertEqual(response["status"], "200 OK")
        self.assertEqual(payload["status"], "ready")
        self.assertEqual(payload["database"], "ok")
        self.assertEqual(payload["schema_version"], 1)

    def test_unhandled_errors_return_safe_response_with_request_id(self):
        def fail_readiness():
            raise RuntimeError("private implementation detail")
        self.client.app.store.readiness = fail_readiness

        response, payload = self.client.request("/api/v1/ready")
        self.assertEqual(response["status"], "500 Internal Server Error")
        self.assertEqual(payload["error"], "internal_error")
        self.assertNotIn("private implementation detail", payload["message"])
        self.assertEqual(len(response["headers"]["X-Request-ID"]), 32)

    def test_private_api_requires_token(self):
        response, payload = self.client.request("/api/v1/summary")
        self.assertEqual(response["status"], "401 Unauthorized")
        self.assertEqual(payload["error"], "unauthorized")

    def test_non_ascii_token_is_rejected_without_server_error(self):
        response, payload = self.client.request("/api/v1/summary", headers={"Authorization": "Bearer 漢字"})
        self.assertEqual(response["status"], "401 Unauthorized")
        self.assertEqual(payload["error"], "unauthorized")

    def test_field_lifecycle_and_summary(self):
        response, created = self.client.request("/api/v1/fields", "POST", VALID, self.auth)
        self.assertEqual(response["status"], "201 Created")
        self.assertIn("Location", response["headers"])
        identifier = created["id"]
        response, listing = self.client.request("/api/v1/fields?limit=20", headers=self.auth)
        self.assertEqual(response["status"], "200 OK")
        self.assertEqual(len(listing["items"]), 1)
        response, summary = self.client.request("/api/v1/summary", headers=self.auth)
        self.assertEqual(summary["field_count"], 1)
        response, fetched = self.client.request(f"/api/v1/fields/{identifier}", headers=self.auth)
        self.assertEqual(fetched["name"], VALID["name"])
        response, _ = self.client.request(f"/api/v1/fields/{identifier}", "DELETE", headers=self.auth)
        self.assertEqual(response["status"], "204 No Content")
        response, _ = self.client.request(f"/api/v1/fields/{identifier}", headers=self.auth)
        self.assertEqual(response["status"], "404 Not Found")

    def test_validation_error_is_422(self):
        response, payload = self.client.request("/api/v1/fields", "POST", {**VALID, "ndvi": 4}, self.auth)
        self.assertEqual(response["status"], "422 Unprocessable Entity")
        self.assertEqual(payload["error"], "validation_error")

    def test_bad_json_and_wrong_content_type_are_rejected(self):
        response, _ = self.client.request("/api/v1/fields", "POST", headers={**self.auth, "Content-Type": "text/plain"}, raw_body=b"{}")
        self.assertEqual(response["status"], "415 Unsupported Media Type")
        response, payload = self.client.request("/api/v1/fields", "POST", headers=self.auth, raw_body=b"{")
        self.assertEqual(response["status"], "400 Bad Request")
        self.assertEqual(payload["error"], "invalid_json")

    def test_oversized_request_is_rejected_before_parsing(self):
        raw = b" " * (64 * 1024 + 1)
        response, payload = self.client.request("/api/v1/fields", "POST", headers=self.auth, raw_body=raw)
        self.assertEqual(response["status"], "413 Payload Too Large")
        self.assertEqual(payload["error"], "payload_too_large")

    def test_bad_limit_and_unknown_route(self):
        response, _ = self.client.request("/api/v1/fields?limit=0", headers=self.auth)
        self.assertEqual(response["status"], "400 Bad Request")
        response, _ = self.client.request("/api/v1/missing", headers=self.auth)
        self.assertEqual(response["status"], "404 Not Found")

    def test_field_api_supports_pagination_and_filters(self):
        first, _ = self.client.request("/api/v1/fields", "POST", VALID, self.auth)
        second, _ = self.client.request("/api/v1/fields", "POST", {**VALID, "name": "South Block", "crop": "Rice"}, self.auth)
        self.assertEqual(first["status"], "201 Created")
        self.assertEqual(second["status"], "201 Created")

        response, page = self.client.request("/api/v1/fields?limit=1&offset=0", headers=self.auth)
        self.assertEqual(response["status"], "200 OK")
        self.assertEqual(page["total"], 2)
        self.assertEqual(page["limit"], 1)
        self.assertTrue(page["has_more"])

        response, filtered = self.client.request("/api/v1/fields?crop=Rice&search=south", headers=self.auth)
        self.assertEqual(response["status"], "200 OK")
        self.assertEqual(filtered["total"], 1)
        self.assertEqual(filtered["items"][0]["name"], "South Block")

    def test_invalid_field_query_parameters_are_rejected(self):
        response, payload = self.client.request("/api/v1/fields?limit=201", headers=self.auth)
        self.assertEqual(response["status"], "400 Bad Request")
        self.assertEqual(payload["error"], "invalid_query")
        response, payload = self.client.request("/api/v1/fields?risk_level=critical", headers=self.auth)
        self.assertEqual(response["status"], "400 Bad Request")
        self.assertEqual(payload["error"], "invalid_query")

    def test_analytics_api_is_protected_and_validates_window(self):
        response, payload = self.client.request("/api/v1/analytics")
        self.assertEqual(response["status"], "401 Unauthorized")
        self.assertEqual(payload["error"], "unauthorized")
        self.client.request("/api/v1/fields", "POST", VALID, self.auth)
        response, report = self.client.request("/api/v1/analytics?days=30", headers=self.auth)
        self.assertEqual(response["status"], "200 OK")
        self.assertEqual(report["field_count"], 1)
        self.assertEqual(report["window_days"], 30)
        self.assertEqual(len(report["daily_trend"]), 1)
        response, payload = self.client.request("/api/v1/analytics?days=400", headers=self.auth)
        self.assertEqual(response["status"], "400 Bad Request")
        self.assertEqual(payload["error"], "invalid_query")

    def test_audit_api_is_protected_and_exposes_mutation_history(self):
        create_response, _ = self.client.request("/api/v1/fields", "POST", VALID, self.auth)
        self.assertEqual(create_response["status"], "201 Created")

        response, payload = self.client.request("/api/v1/audit")
        self.assertEqual(response["status"], "401 Unauthorized")
        response, payload = self.client.request("/api/v1/audit?event_type=field.created", headers=self.auth)
        self.assertEqual(response["status"], "200 OK")
        self.assertEqual(payload["total"], 1)
        self.assertEqual(payload["items"][0]["event_type"], "field.created")
        self.assertEqual(payload["items"][0]["request_id"], create_response["headers"]["X-Request-ID"])

    def test_dashboard_is_served(self):
        response, body = self.client.request("/")
        self.assertEqual(response["status"], "200 OK")
        self.assertIn(b"Crop Health", body)
        self.assertIn(b"Recent field activity", body)
        self.assertIn(b"Export filtered CSV", body)
        self.assertIn("text/html", response["headers"]["Content-Type"])


if __name__ == "__main__":
    unittest.main()
