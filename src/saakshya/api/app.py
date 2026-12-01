"""FastAPI app factory for the Saakshya API.

Owner: Rishith.
Started by compose as `uvicorn saakshya.api.app:create_app --factory`.
The API is a thin layer: no business rules here; every state change will go through Nikhil's lifecycle
functions (via `Services`), and the approval invariant lives in the store, not in this file.
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Iterable
from typing import Final
from uuid import uuid4

import structlog
from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from saakshya.api.deps import ApiSettings, Services
from saakshya.api.errors import error_response, register_exception_handlers
from saakshya.api.routers import health

log = structlog.get_logger(__name__)

# Hansika's routers. Included only if the module exists; listed explicitly, never discovered by wildcard.
OPTIONAL_ROUTER_MODULES: Final[tuple[str, ...]] = (
    "saakshya.api.routers.uploads",
    "saakshya.api.routers.evidence",
)

SECURITY_HEADERS: Final[tuple[tuple[str, str], ...]] = (
    ("X-Content-Type-Options", "nosniff"),
    ("Referrer-Policy", "no-referrer"),
    ("Cache-Control", "no-store"),
    ("X-Frame-Options", "DENY"),
)
REQUEST_ID_HEADER: Final = "X-Request-ID"
_REQUEST_ID_RE: Final = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


class BodyTooLarge(StarletteHTTPException):
    """Raised while streaming a request body past the limit. FastAPI re-raises HTTPException from body
    parsing (checked in fastapi 0.165.0 routing source), so the envelope handler turns it into 413."""

    def __init__(self) -> None:
        super().__init__(status_code=413)


class RequestContextMiddleware:
    """Pure ASGI middleware: request id, body size limit, security headers, last-resort error envelope.

    - Accepts a well-formed incoming X-Request-ID, otherwise generates one; echoes it on every response.
    - Rejects a body above `max_json_body_bytes` (by Content-Length up front, and while streaming for
      chunked bodies) with 413 E-API-001. Paths in `body_limit_exempt_prefixes` are not limited here.
    - Any exception that escapes the app becomes 500 E-SYS-001 with no detail; it is logged with the
      request id, method and path only (no body, no headers).
    """

    def __init__(self, app: ASGIApp, settings: ApiSettings) -> None:
        self.app = app
        self.limit = settings.max_json_body_bytes
        self.exempt = settings.body_limit_exempt_prefixes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        incoming = headers.get(REQUEST_ID_HEADER, "")
        request_id = incoming if _REQUEST_ID_RE.fullmatch(incoming) else uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        response_started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                out = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS:
                    out[name] = value
                out[REQUEST_ID_HEADER] = request_id
            await send(message)

        path: str = scope.get("path", "")
        if not path.startswith(self.exempt):
            length = headers.get("content-length")
            if length is not None and (not length.isdigit() or int(length) > self.limit):
                code = "E-API-001" if length.isdigit() else "E-API-002"
                await error_response(code, request_id)(scope, receive, send_with_headers)
                return
            receive = _limited_receive(receive, self.limit)

        try:
            await self.app(scope, receive, send_with_headers)
        except BodyTooLarge:
            if response_started:
                raise
            await error_response("E-API-001", request_id)(scope, receive, send_with_headers)
        except Exception:
            log.exception(
                "unhandled_error", request_id=request_id, method=scope.get("method"), path=path
            )
            if response_started:
                raise
            await error_response("E-SYS-001", request_id)(scope, receive, send_with_headers)


def _limited_receive(receive: Receive, limit: int) -> Receive:
    received = 0

    async def limited() -> Message:
        nonlocal received
        message = await receive()
        if message["type"] == "http.request":
            received += len(message.get("body", b""))
            if received > limit:
                raise BodyTooLarge()
        return message

    return limited


def include_optional_routers(app: FastAPI, module_names: Iterable[str]) -> list[str]:
    """Include `module.router` for each listed module that exists. Returns the names included.

    A module that is missing is skipped. A module that exists but fails to import (or has no `router`)
    raises: a broken router must stop startup, not disappear silently.
    """
    included: list[str] = []
    for name in module_names:
        try:
            module = importlib.import_module(name)
        except ModuleNotFoundError as exc:
            if exc.name == name:
                continue
            raise
        app.include_router(module.router)
        included.append(name)
    return included


def create_app(services: Services | None = None, settings: ApiSettings | None = None) -> FastAPI:
    """Build the API. `services=None` means no backing services yet: /ready answers 503.

    Raises ValueError (via ApiSettings) if demo data is requested outside dev.
    OpenAPI and /docs are served only when SAAKSHYA_ENV=dev.
    """
    settings = settings if settings is not None else ApiSettings.from_env()
    app = FastAPI(
        title="Saakshya API",
        version="0.1.0",
        summary="Decision support for MSME loan underwriting. Synthetic data only. Human approval required.",
        docs_url="/docs" if settings.is_dev else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.is_dev else None,
    )
    app.state.settings = settings
    app.state.services = services

    register_exception_handlers(app)
    app.add_middleware(RequestContextMiddleware, settings=settings)
    app.include_router(health.router)
    optional = include_optional_routers(app, OPTIONAL_ROUTER_MODULES)

    log.info(
        "api_created",
        env=settings.env,
        services_configured=services is not None,
        optional_routers=optional,
        optional_routers_missing=[m for m in OPTIONAL_ROUTER_MODULES if m not in optional],
    )
    return app
