"""Small dependency-light WSGI application and versioned JSON API."""
from __future__ import annotations

import hmac
import json
import logging
import mimetypes
import os
import sqlite3
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs
from uuid import uuid4

from chime import __version__
from chime.domain import CROP_PROFILES, GROWTH_STAGES, FieldObservation, ValidationError, analyse_observation
from chime.storage import FieldStore

ROOT = Path(__file__).resolve().parent.parent
WEB_ROOT = ROOT / "web"
MAX_BODY_BYTES = 64 * 1024
LOGGER = logging.getLogger(__name__)


class ChimeApplication:
    def __init__(self, store: FieldStore, api_token: str = ""):
        self.store = store
        self.api_token = api_token.strip()

    def __call__(self, environ: dict[str, Any], start_response: Callable[..., Any]) -> list[bytes]:
        method = str(environ.get("REQUEST_METHOD", "GET")).upper()
        path = str(environ.get("PATH_INFO", "/"))
        query = parse_qs(str(environ.get("QUERY_STRING", "")), keep_blank_values=True)
        request_id = uuid4().hex
        headers: list[tuple[str, str]] = [
            ("X-Request-ID", request_id),
            ("X-Content-Type-Options", "nosniff"),
            ("Referrer-Policy", "strict-origin-when-cross-origin"),
            ("X-Frame-Options", "DENY"),
            ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
            ("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"),
        ]

        try:
            if path.startswith("/api/v1/") and path not in {"/api/v1/health", "/api/v1/ready", "/api/v1/config"}:
                if not self._authorized(environ):
                    return self._json(start_response, "401 Unauthorized", {"error": "unauthorized", "message": "A valid CHIME API token is required."}, headers, extra=(("WWW-Authenticate", "Bearer"),))
            if method not in {"GET", "POST", "DELETE"}:
                return self._json(start_response, "405 Method Not Allowed", {"error": "method_not_allowed", "message": "Method not supported."}, headers, extra=(("Allow", "GET, POST, DELETE"),))
            if path == "/" or path.startswith("/assets/"):
                if method != "GET":
                    return self._json(start_response, "405 Method Not Allowed", {"error": "method_not_allowed", "message": "Static resources are read-only."}, headers)
                return self._static(path, method, start_response, headers)
            if path == "/api/v1/health" and method == "GET":
                return self._json(start_response, "200 OK", {"status": "ok", "service": "CHIME", "version": __version__}, headers)
            if path == "/api/v1/ready" and method == "GET":
                readiness = self.store.readiness()
                return self._json(start_response, "200 OK", {"status": "ready", "service": "CHIME", **readiness}, headers)
            if path == "/api/v1/config" and method == "GET":
                config = {"crops": sorted(CROP_PROFILES), "growth_stages": list(GROWTH_STAGES), "units": {"area": "hectares", "yield": "metric tonnes", "rainfall": "millimetres", "temperature": "degrees Celsius"}}
                return self._json(start_response, "200 OK", config, headers)
            if path == "/api/v1/summary" and method == "GET":
                return self._json(start_response, "200 OK", self.store.summary(), headers)
            if path == "/api/v1/analytics" and method == "GET":
                raw_days = query.get("days", ["30"])[0]
                try:
                    days = int(raw_days)
                except (TypeError, ValueError):
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "days must be an integer from 1 to 365."}, headers)
                if not 1 <= days <= 365:
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "days must be an integer from 1 to 365."}, headers)
                return self._json(start_response, "200 OK", self.store.analytics(days), headers)
            if path == "/api/v1/fields" and method == "GET":
                raw_limit = query.get("limit", ["100"])[0]
                raw_offset = query.get("offset", ["0"])[0]
                try:
                    limit = int(raw_limit)
                    offset = int(raw_offset)
                except (TypeError, ValueError):
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "limit and offset must be integers."}, headers)
                if not 1 <= limit <= 200 or not 0 <= offset <= 1_000_000:
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "limit must be 1–200 and offset must be 0–1000000."}, headers)
                crop = query.get("crop", [""])[0].strip()
                risk_level = query.get("risk_level", [""])[0].strip()
                search = query.get("search", [""])[0].strip()
                if crop and crop not in CROP_PROFILES:
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "crop is not supported."}, headers)
                if risk_level and risk_level not in {"stable", "watch", "elevated"}:
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "risk_level must be stable, watch, or elevated."}, headers)
                if len(search) > 120:
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "search cannot exceed 120 characters."}, headers)
                page = self.store.list_page(
                    limit=limit, offset=offset, crop=crop or None,
                    risk_level=risk_level or None, search=search or None,
                )
                return self._json(start_response, "200 OK", page, headers)
            if path == "/api/v1/audit" and method == "GET":
                raw_limit = query.get("limit", ["100"])[0]
                raw_offset = query.get("offset", ["0"])[0]
                try:
                    limit = int(raw_limit)
                    offset = int(raw_offset)
                except (TypeError, ValueError):
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "limit and offset must be integers."}, headers)
                if not 1 <= limit <= 200 or not 0 <= offset <= 1_000_000:
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "limit must be 1–200 and offset must be 0–1000000."}, headers)
                event_type = query.get("event_type", [""])[0].strip()
                resource_id = query.get("resource_id", [""])[0].strip()
                if event_type and event_type not in {"field.created", "field.deleted"}:
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "event_type must be field.created or field.deleted."}, headers)
                if len(resource_id) > 64:
                    return self._json(start_response, "400 Bad Request", {"error": "invalid_query", "message": "resource_id cannot exceed 64 characters."}, headers)
                page = self.store.audit_page(
                    limit=limit, offset=offset, event_type=event_type or None,
                    resource_id=resource_id or None,
                )
                return self._json(start_response, "200 OK", page, headers)
            if path == "/api/v1/fields" and method == "POST":
                body, error_response = self._read_json(environ, start_response, headers)
                if error_response is not None:
                    return error_response
                observation = FieldObservation.from_payload(body)
                observation_dict = observation.to_dict()
                analysis = analyse_observation(observation)
                actor = "authenticated_client" if self.api_token else "local_client"
                created = self.store.create(observation_dict, analysis, actor=actor, request_id=request_id)
                return self._json(start_response, "201 Created", created, headers, extra=(("Location", f"/api/v1/fields/{created['id']}"),))
            prefix = "/api/v1/fields/"
            if path.startswith(prefix):
                identifier = path[len(prefix):]
                if not identifier or "/" in identifier:
                    return self._json(start_response, "404 Not Found", {"error": "not_found", "message": "Field not found."}, headers)
                if method == "GET":
                    item = self.store.get(identifier)
                    if item is None:
                        return self._json(start_response, "404 Not Found", {"error": "not_found", "message": "Field not found."}, headers)
                    return self._json(start_response, "200 OK", item, headers)
                if method == "DELETE":
                    actor = "authenticated_client" if self.api_token else "local_client"
                    if not self.store.delete(identifier, actor=actor, request_id=request_id):
                        return self._json(start_response, "404 Not Found", {"error": "not_found", "message": "Field not found."}, headers)
                    return self._empty(start_response, "204 No Content", headers)
                return self._json(start_response, "405 Method Not Allowed", {"error": "method_not_allowed", "message": "Method not supported for this field."}, headers, extra=(("Allow", "GET, DELETE"),))
            return self._json(start_response, "404 Not Found", {"error": "not_found", "message": "Route not found."}, headers)
        except ValidationError as exc:
            return self._json(start_response, "422 Unprocessable Entity", {"error": "validation_error", "message": str(exc)}, headers)
        except json.JSONDecodeError:
            return self._json(start_response, "400 Bad Request", {"error": "invalid_json", "message": "Request body must contain valid JSON."}, headers)
        except (OSError, sqlite3.Error):
            LOGGER.exception("CHIME storage failure request_id=%s method=%s path=%s", request_id, method, path)
            # Do not leak database paths or internal exception details to API clients.
            return self._json(start_response, "503 Service Unavailable", {"error": "storage_unavailable", "message": "The field store is temporarily unavailable."}, headers)
        except UnicodeDecodeError:
            return self._json(start_response, "400 Bad Request", {"error": "invalid_encoding", "message": "Request body must be UTF-8 encoded."}, headers)
        except Exception:
            LOGGER.exception("CHIME unhandled failure request_id=%s method=%s path=%s", request_id, method, path)
            return self._json(start_response, "500 Internal Server Error", {"error": "internal_error", "message": "An unexpected server error occurred."}, headers)

    def _authorized(self, environ: dict[str, Any]) -> bool:
        if not self.api_token:
            return True
        supplied = str(environ.get("HTTP_AUTHORIZATION", ""))
        scheme, separator, token = supplied.partition(" ")
        if not separator or scheme.lower() != "bearer":
            return False
        return hmac.compare_digest(token.strip().encode("utf-8"), self.api_token.encode("utf-8"))

    def _read_json(self, environ: dict[str, Any], start_response: Callable[..., Any], headers: list[tuple[str, str]]) -> tuple[Any, Any | None]:
        content_type = str(environ.get("CONTENT_TYPE", "")).split(";", 1)[0].strip().lower()
        if content_type != "application/json":
            return None, self._json(start_response, "415 Unsupported Media Type", {"error": "unsupported_media_type", "message": "Content-Type must be application/json."}, headers)
        raw_length = environ.get("CONTENT_LENGTH", "")
        try:
            length = int(raw_length)
        except (TypeError, ValueError):
            return None, self._json(start_response, "411 Length Required", {"error": "length_required", "message": "Content-Length is required."}, headers)
        if length < 0:
            return None, self._json(start_response, "400 Bad Request", {"error": "invalid_length", "message": "Content-Length cannot be negative."}, headers)
        if length > MAX_BODY_BYTES:
            return None, self._json(start_response, "413 Payload Too Large", {"error": "payload_too_large", "message": f"Request body cannot exceed {MAX_BODY_BYTES} bytes."}, headers)
        stream = environ.get("wsgi.input")
        raw = stream.read(length) if stream is not None else b""
        if len(raw) != length:
            return None, self._json(start_response, "400 Bad Request", {"error": "incomplete_body", "message": "Request body length did not match Content-Length."}, headers)
        return json.loads(raw.decode("utf-8")), None

    @staticmethod
    def _json(start_response: Callable[..., Any], status: str, payload: Any, headers: list[tuple[str, str]], extra: tuple[tuple[str, str], ...] = ()) -> list[bytes]:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        response_headers = headers + [("Content-Type", "application/json; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store")] + list(extra)
        start_response(status, response_headers)
        return [body]

    @staticmethod
    def _empty(start_response: Callable[..., Any], status: str, headers: list[tuple[str, str]]) -> list[bytes]:
        start_response(status, headers + [("Content-Length", "0"), ("Cache-Control", "no-store")])
        return [b""]

    @staticmethod
    def _static(path: str, method: str, start_response: Callable[..., Any], headers: list[tuple[str, str]]) -> list[bytes]:
        relative = "index.html" if path == "/" else path.removeprefix("/assets/")
        target = (WEB_ROOT / ("index.html" if path == "/" else Path("assets") / Path(relative))).resolve()
        allowed_root = WEB_ROOT.resolve()
        if allowed_root not in target.parents or not target.is_file():
            return ChimeApplication._json(start_response, "404 Not Found", {"error": "not_found", "message": "Static resource not found."}, headers)
        content = target.read_bytes()
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        response_headers = headers + [("Content-Type", f"{content_type}; charset=utf-8" if content_type.startswith(("text/", "application/javascript")) else content_type), ("Content-Length", str(len(content))), ("Cache-Control", "no-cache" if target.name == "index.html" else "public, max-age=3600")]
        start_response("200 OK", response_headers)
        return [content]


def create_app(database_path: str | Path | None = None, api_token: str | None = None) -> ChimeApplication:
    configured_path = database_path or os.environ.get("CHIME_DATABASE_PATH", "data/chime.sqlite3")
    configured_token = os.environ.get("CHIME_API_TOKEN", "") if api_token is None else api_token
    return ChimeApplication(FieldStore(configured_path), configured_token)


application = create_app()
