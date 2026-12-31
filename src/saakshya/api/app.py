"""FastAPI app factory for the Saakshya API.

Owner: Rishith.
Started by compose as `uvicorn saakshya.api.app:create_app --factory`.
The API is a thin layer: no business rules here; every state change will go through Nikhil's lifecycle
functions (via `Services`), and the approval invariant lives in the store, not in this file.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import re
import secrets
import sys
from collections.abc import Iterable
from datetime import timedelta
from typing import Final
from uuid import uuid4

import structlog
from fastapi import FastAPI
from starlette.datastructures import Headers, MutableHeaders
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from saakshya.api.auth import (
    AuthComponents,
    AuthState,
    LoginLimiter,
    PasswordHasher,
    TokenService,
)
from saakshya.api.deps import ApiSettings, Clock, IdempotencyStore, Services, SystemClock
from saakshya.api.document_files import DocumentFiles
from saakshya.api.errors import error_response, register_exception_handlers
from saakshya.api.guide_online import Guide
from saakshya.api.mailer import Mailer
from saakshya.api.masking import AnalystMaskMiddleware
from saakshya.api.routers import (
    audit,
    cases,
    consent,
    decisions,
    engine,
    health,
    insight,
    messages,
    sanctions,
)
from saakshya.api.routers import auth as auth_router
from saakshya.api.routers import settings as settings_router
from saakshya.orchestrator.ingestion_wiring import upload_service_from_env
from saakshya.store.crash import crash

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
# The API answers only data (JSON, page pictures): the browser may run, load, frame or post nothing from it.
# The page's own policy belongs on the server that sends index.html (the Vite server in the demo).
CONTENT_SECURITY_POLICY: Final = (
    "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
)
_DOCS_PAGES: Final = frozenset(
    {"/docs", "/docs/oauth2-redirect"}
)  # dev only; Swagger UI runs inline script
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
                if scope.get("path", "") not in _DOCS_PAGES:
                    out["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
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
        except Exception as exc:
            log.error(
                "unhandled_error",
                request_id=request_id,
                method=scope.get("method"),
                path=path,
                **crash(exc),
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


def _auth_secret(settings: ApiSettings) -> bytes:
    """The token signing secret. Outside dev it MUST come from SAAKSHYA_AUTH_SECRET (refuse to start).
    In dev, a missing secret is replaced by a random one (tokens die on restart); the secret is never logged."""
    if settings.auth_secret is not None:
        return settings.auth_secret.get_secret_value().encode()
    if not settings.is_dev:
        raise RuntimeError("SAAKSHYA_AUTH_SECRET is required when SAAKSHYA_ENV is not dev")
    log.warning("auth_secret_generated_for_dev", note="tokens are invalidated on every restart")
    return secrets.token_bytes(48)


def _announce_dev_credentials(credentials: dict[str, str], *, persistent: bool = False) -> None:
    """DEV ONLY: show the generated passwords once on the terminal. Never logged; only the bcrypt hash is stored."""
    heading = (
        "DEV ONLY - dev users created in the store database (shown once; delete the database to reset):"
        if persistent
        else "DEV ONLY - synthetic demo users (passwords change on every start):"
    )
    lines = ["", "=" * 64, heading]
    lines += [f"  {username:<10} {password}" for username, password in credentials.items()]
    lines += ["=" * 64, ""]
    sys.stderr.write("\n".join(lines) + "\n")
    sys.stderr.flush()


def _stored_auth_state(services: Services | None) -> AuthState | None:
    """The database-backed sign-in state when the services sit on the store; None (memory) for the DEV ONLY
    in-memory services and test fakes, which have no database to keep it in."""
    make = getattr(services, "auth_state", None)
    state: AuthState | None = make() if callable(make) else None
    return state


def create_app(
    services: Services | None = None,
    settings: ApiSettings | None = None,
    clock: Clock | None = None,
) -> FastAPI:
    """Build the API.

    - `services` given (tests): used as is.
    - SAAKSHYA_SERVICES=store: the real store (`lifecycle_services.LifecycleServices`) on SAAKSHYA_DB_PATH, in any
      env, with no demo data. In dev only, missing dev users are created with random passwords shown once.
    - SAAKSHYA_DEMO_DATA=1 (dev only): DEV ONLY in-memory services with 3 synthetic cases.
    - neither: no backing services; /ready and data endpoints answer 503 (fail closed).
    Raises ValueError (via ApiSettings) for demo data or the dev services outside dev, RuntimeError for a missing
    secret outside dev. OpenAPI and /docs are served only when SAAKSHYA_ENV=dev.
    """
    settings = settings if settings is not None else ApiSettings.from_env()
    clock = clock if clock is not None else SystemClock()
    secret = _auth_secret(settings)
    hasher = PasswordHasher(settings.bcrypt_cost)
    if services is None and settings.backend == "dev":
        from saakshya.api.dev_services import DevServices  # DEV ONLY; never imported otherwise

        services, credentials = DevServices.with_demo_data(hasher, clock)
        _announce_dev_credentials(credentials)
    elif services is None and settings.backend == "store":
        from saakshya.api.lifecycle_services import LifecycleServices, seed_dev_users

        if settings.database_path is None:  # pragma: no cover - ApiSettings refuses this
            raise ValueError("SAAKSHYA_SERVICES=store needs SAAKSHYA_DB_PATH")
        store_services = LifecycleServices(
            settings.database_path, clock, files=DocumentFiles.from_env(os.environ)
        )
        if settings.is_dev:
            created = seed_dev_users(store_services, hasher)
            if created:
                _announce_dev_credentials(created, persistent=True)
        services = store_services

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
    app.state.clock = clock
    app.state.upload_service = upload_service_from_env(
        os.environ, clock
    )  # None: the routes answer 503
    auth_state = _stored_auth_state(services)
    app.state.auth = AuthComponents(
        hasher=hasher,
        tokens=TokenService(
            secret, timedelta(minutes=settings.access_token_minutes), clock, auth_state
        ),
        limiter=LoginLimiter(
            settings.login_max_failures,
            timedelta(minutes=settings.login_lockout_minutes),
            clock,
            auth_state,
        ),
    )
    app.state.idempotency = IdempotencyStore(
        timedelta(hours=settings.idempotency_ttl_hours), settings.idempotency_max_entries, clock
    )

    app.state.mailer = Mailer.from_env()
    app.state.guide = Guide.from_env()

    register_exception_handlers(app)
    # inside RequestContextMiddleware: it sees the request state
    app.add_middleware(AnalystMaskMiddleware)
    app.add_middleware(RequestContextMiddleware, settings=settings)
    for router_module in (
        health,
        auth_router,
        cases,
        decisions,
        audit,
        engine,
        insight,
        messages,
        consent,
        sanctions,
        settings_router,
    ):
        app.include_router(router_module.router)
    optional = include_optional_routers(app, OPTIONAL_ROUTER_MODULES)
    if settings.env == "dev" and importlib.util.find_spec("synthetic") is not None:
        from saakshya.api.routers import lab  # the "Try to fool us" page: never in production

        app.include_router(lab.router)

    log.info(
        "api_created",
        env=settings.env,
        demo_data=settings.demo_data,
        services_backend=settings.backend,
        services_configured=services is not None,
        optional_routers=optional,
        optional_routers_missing=[m for m in OPTIONAL_ROUTER_MODULES if m not in optional],
    )
    return app
