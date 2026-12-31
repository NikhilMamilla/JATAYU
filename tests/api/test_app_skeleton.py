"""T-API tests for the app factory, error envelope, middleware and health endpoints."""

from __future__ import annotations

import sys
import types
from collections.abc import Callable, Iterator

import pytest
from fastapi import APIRouter, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, ConfigDict, ValidationError
from tests.api.helpers import SMALL_LIMIT, TEST_SECRET, ReadyServices, dev_settings

from saakshya.api.app import SECURITY_HEADERS, create_app, include_optional_routers
from saakshya.api.deps import ApiSettings
from saakshya.api.errors import API_ERRORS, ApiError


class EchoIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    count: int


def _add_test_routes(app: FastAPI) -> None:
    """Test-only routes to exercise POST bodies, catalogue errors and crashes."""
    router = APIRouter(prefix="/api/v1/_test")

    @router.post("/echo")
    def echo(body: EchoIn) -> dict[str, int]:
        return {"count": body.count}

    @router.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret-internal-detail PAN ABCDE1234F")

    @router.get("/api-error")
    def api_error() -> None:
        raise ApiError("E-API-003", {"hint": "key_reused"})

    app.include_router(router)


@pytest.fixture
def test_client() -> TestClient:
    app = create_app(services=ReadyServices(), settings=dev_settings())
    _add_test_routes(app)
    return TestClient(app, raise_server_exceptions=False)


def _assert_envelope(resp: object, status: int, code: str) -> dict[str, object]:
    assert hasattr(resp, "status_code") and hasattr(resp, "json") and hasattr(resp, "headers")
    assert resp.status_code == status, resp.text  # type: ignore[attr-defined]
    body = resp.json()  # type: ignore[attr-defined]
    assert set(body) == {"error"}
    err = body["error"]
    assert set(err) == {"code", "message", "retryable", "request_id", "details"}
    assert err["code"] == code
    assert err["retryable"] is API_ERRORS[code].retryable
    assert err["request_id"] == resp.headers["X-Request-ID"]  # type: ignore[attr-defined]
    return dict(err)


# ---------------------------------------------------------------- health / ready
def test_t_api_01_health_needs_no_token(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_t_api_02_ready_with_ready_services(client: TestClient) -> None:
    resp = client.get("/api/v1/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ready"}


@pytest.mark.parametrize("services", [None, ReadyServices(ready=False)])
def test_t_api_03_ready_fails_closed(
    make_client: Callable[..., TestClient], services: object
) -> None:
    resp = make_client(services=services).get("/api/v1/ready")
    _assert_envelope(resp, 503, "E-SYS-002")


# ---------------------------------------------------------------- headers
def test_t_api_04_every_response_has_request_id_and_security_headers(
    test_client: TestClient,
) -> None:
    for resp in (
        test_client.get("/api/v1/health"),
        test_client.get("/no/such/route"),
        test_client.get("/api/v1/_test/boom"),
    ):
        assert len(resp.headers["X-Request-ID"]) >= 8
        for name, value in SECURITY_HEADERS:
            assert resp.headers[name] == value


API_POLICY = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"


def test_t_api_04b_every_api_response_tells_the_browser_to_run_nothing(
    test_client: TestClient,
) -> None:
    for resp in (
        test_client.get("/api/v1/health"),
        test_client.get("/no/such/route"),
        test_client.get("/api/v1/_test/boom"),
        test_client.post("/api/v1/auth/login", json={"username": "nobody", "password": "x"}),
        test_client.get("/api/v1/auth/me"),
    ):
        assert resp.headers["Content-Security-Policy"] == API_POLICY, resp.request.url


def test_t_api_04c_the_dev_docs_page_keeps_working_without_the_policy(client: TestClient) -> None:
    docs = client.get("/docs")
    if docs.status_code == 404:
        pytest.skip("docs are off in this app (not dev)")
    assert docs.status_code == 200
    assert "Content-Security-Policy" not in docs.headers  # Swagger UI needs its own inline script
    assert client.get("/openapi.json").headers["Content-Security-Policy"] == API_POLICY


def test_t_api_05_valid_incoming_request_id_is_echoed(client: TestClient) -> None:
    resp = client.get("/api/v1/health", headers={"X-Request-ID": "web-0123456789abcdef"})
    assert resp.headers["X-Request-ID"] == "web-0123456789abcdef"


@pytest.mark.parametrize("bad", ["short", "has space in it", "x" * 65, "<script>alert(1)</script>"])
def test_t_api_06_malformed_incoming_request_id_is_replaced(client: TestClient, bad: str) -> None:
    resp = client.get("/api/v1/health", headers={"X-Request-ID": bad})
    assert resp.headers["X-Request-ID"] != bad
    assert len(resp.headers["X-Request-ID"]) == 32


# ---------------------------------------------------------------- envelope for framework errors
def test_t_api_07_unknown_route_uses_envelope(client: TestClient) -> None:
    _assert_envelope(client.get("/api/v1/nope"), 404, "E-API-005")


def test_t_api_08_wrong_method_uses_envelope(client: TestClient) -> None:
    resp = client.post("/api/v1/health", json={})
    _assert_envelope(resp, 405, "E-API-006")
    assert resp.headers["Allow"] == "GET"


def test_t_api_09_validation_error_uses_envelope_and_names_fields_only(
    test_client: TestClient,
) -> None:
    resp = test_client.post(
        "/api/v1/_test/echo", json={"name": "SECRET-VALUE", "count": "not-a-number", "extra": 1}
    )
    err = _assert_envelope(resp, 422, "E-API-002")
    details = err["details"]
    assert isinstance(details, dict)
    assert "body.count" in details["fields"]
    assert "body.extra" in details["fields"]
    assert "SECRET-VALUE" not in resp.text
    assert "not-a-number" not in resp.text


def test_t_api_10_invalid_json_uses_envelope(test_client: TestClient) -> None:
    resp = test_client.post(
        "/api/v1/_test/echo", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    _assert_envelope(resp, 422, "E-API-002")


def test_t_api_11_api_error_carries_safe_details(test_client: TestClient) -> None:
    err = _assert_envelope(test_client.get("/api/v1/_test/api-error"), 409, "E-API-003")
    assert err["details"] == {"hint": "key_reused"}


def test_t_api_12_unhandled_exception_is_generic_and_leaks_nothing(test_client: TestClient) -> None:
    resp = test_client.get("/api/v1/_test/boom")
    err = _assert_envelope(resp, 500, "E-SYS-001")
    assert err["details"] == {}
    for leak in ("secret-internal-detail", "ABCDE1234F", "RuntimeError", "Traceback", "boom"):
        assert leak not in resp.text


def test_t_api_13_unknown_error_code_is_a_programming_error() -> None:
    with pytest.raises(KeyError):
        ApiError("E-NOPE-999")


# ---------------------------------------------------------------- body limit
def test_t_api_14_body_over_limit_by_content_length(test_client: TestClient) -> None:
    payload = b'{"name": "' + b"a" * (SMALL_LIMIT + 1) + b'", "count": 1}'
    resp = test_client.post(
        "/api/v1/_test/echo", content=payload, headers={"Content-Type": "application/json"}
    )
    _assert_envelope(resp, 413, "E-API-001")


def test_t_api_15_body_over_limit_when_streamed_without_length(test_client: TestClient) -> None:
    def chunks() -> Iterator[bytes]:
        yield b'{"name": "'
        for _ in range(10):
            yield b"a" * 200
        yield b'", "count": 1}'

    resp = test_client.post(
        "/api/v1/_test/echo", content=chunks(), headers={"Content-Type": "application/json"}
    )
    assert "content-length" not in {k.lower() for k in resp.request.headers}
    _assert_envelope(resp, 413, "E-API-001")


def test_t_api_16_body_at_limit_is_accepted(test_client: TestClient) -> None:
    head, tail = b'{"name": "', b'", "count": 7}'
    payload = head + b"a" * (SMALL_LIMIT - len(head) - len(tail)) + tail
    assert len(payload) == SMALL_LIMIT
    resp = test_client.post(
        "/api/v1/_test/echo", content=payload, headers={"Content-Type": "application/json"}
    )
    assert resp.status_code == 200
    assert resp.json() == {"count": 7}


def test_t_api_17_malformed_content_length_rejected(test_client: TestClient) -> None:
    # Sent through the ASGI app directly: httpx would refuse to send a bad Content-Length.
    import asyncio

    app = test_client.app
    sent: list[dict[str, object]] = []

    async def receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"{}", "more_body": False}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "path": "/api/v1/_test/echo",
        "raw_path": b"/api/v1/_test/echo",
        "query_string": b"",
        "headers": [(b"content-length", b"12abc"), (b"content-type", b"application/json")],
        "server": ("test", 80),
        "client": ("127.0.0.1", 1234),
        "scheme": "http",
        "root_path": "",
    }
    asyncio.run(app(scope, receive, send))  # type: ignore[arg-type]
    assert sent[0]["status"] == 422


# ---------------------------------------------------------------- settings / environments
def test_t_api_18_docs_and_openapi_only_in_dev(make_client: Callable[..., TestClient]) -> None:
    dev = make_client(settings=dev_settings())
    assert dev.get("/openapi.json").status_code == 200
    assert dev.get("/docs").status_code == 200
    prod = make_client(
        settings=ApiSettings(env="production", auth_secret=TEST_SECRET, bcrypt_cost=4)
    )
    _assert_envelope(prod.get("/openapi.json"), 404, "E-API-005")
    _assert_envelope(prod.get("/docs"), 404, "E-API-005")


def test_t_api_19_demo_data_refused_outside_dev() -> None:
    with pytest.raises(ValidationError):
        ApiSettings(env="production", demo_data=True)


def test_t_api_20_missing_env_is_not_dev() -> None:
    settings = ApiSettings.from_env({})
    assert not settings.is_dev
    assert not settings.demo_data


@pytest.mark.parametrize(
    ("environ", "is_dev", "demo"),
    [
        ({"SAAKSHYA_ENV": "dev"}, True, False),
        ({"SAAKSHYA_ENV": "dev", "SAAKSHYA_DEMO_DATA": "1"}, True, True),
        ({"SAAKSHYA_ENV": "dev", "SAAKSHYA_DEMO_DATA": ""}, True, False),
        ({"SAAKSHYA_ENV": "  "}, False, False),
    ],
)
def test_t_api_21_settings_from_env(environ: dict[str, str], is_dev: bool, demo: bool) -> None:
    settings = ApiSettings.from_env(environ)
    assert settings.is_dev is is_dev
    assert settings.demo_data is demo


@pytest.mark.parametrize("flag", ["yes", "true", "2"])
def test_t_api_22_bad_demo_flag_refused(flag: str) -> None:
    with pytest.raises(ValueError, match="SAAKSHYA_DEMO_DATA"):
        ApiSettings.from_env({"SAAKSHYA_ENV": "dev", "SAAKSHYA_DEMO_DATA": flag})


# ---------------------------------------------------------------- optional routers
def test_t_api_23_optional_router_included_when_module_exists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake = types.ModuleType("saakshya_test_fake_router")
    fake_router = APIRouter()

    @fake_router.get("/api/v1/_fake")
    def fake_endpoint() -> dict[str, str]:
        return {"ok": "yes"}

    fake.router = fake_router  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "saakshya_test_fake_router", fake)
    app = FastAPI()
    included = include_optional_routers(
        app, ["saakshya_test_fake_router", "saakshya_test_missing_router"]
    )
    assert included == ["saakshya_test_fake_router"]
    assert TestClient(app).get("/api/v1/_fake").json() == {"ok": "yes"}


def test_t_api_24_optional_router_without_router_attribute_fails_loudly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(
        sys.modules, "saakshya_test_broken_router", types.ModuleType("saakshya_test_broken_router")
    )
    with pytest.raises(AttributeError):
        include_optional_routers(FastAPI(), ["saakshya_test_broken_router"])


def test_t_api_25_hansika_routers_present_only_when_their_module_exists(client: TestClient) -> None:
    """Uploads arrived with W3-HK-02; the evidence router is still absent and the app still starts."""
    paths = client.get("/openapi.json").json()["paths"]
    assert any(p.startswith("/api/v1/uploads") for p in paths)
    assert not any(p.startswith("/api/v1/evidence") for p in paths)
