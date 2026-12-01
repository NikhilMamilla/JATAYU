"""Shared helpers for API tests (Rishith). Tests never use real secrets or real data."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from pydantic import SecretStr

from saakshya.api.app import create_app
from saakshya.api.auth import PasswordHasher
from saakshya.api.deps import ApiSettings
from saakshya.api.dev_services import DevServices

SMALL_LIMIT = 1024
TEST_SECRET = SecretStr("test-secret-" + "x" * 40)  # test only, 52 bytes


class ReadyServices:
    """Minimal fake: only what the health router needs."""

    def __init__(self, ready: bool = True) -> None:
        self.ready = ready

    def is_ready(self) -> bool:
        return self.ready


class FakeClock:
    """Starts at the real current time (PyJWT checks exp/iat against real time) and can be moved."""

    def __init__(self) -> None:
        self.current = datetime.now(UTC)

    def now(self) -> datetime:
        return self.current

    def advance(self, delta: timedelta) -> None:
        self.current += delta


def dev_settings(**overrides: object) -> ApiSettings:
    values: dict[str, object] = {
        "env": "dev",
        "max_json_body_bytes": SMALL_LIMIT,
        "bcrypt_cost": 4,
        "auth_secret": TEST_SECRET,
    }
    values.update(overrides)
    return ApiSettings.model_validate(values)


class Harness:
    """A full app on DEV services with known credentials, for end-to-end API tests."""

    def __init__(self, **setting_overrides: object) -> None:
        self.clock = FakeClock()
        self.settings = dev_settings(max_json_body_bytes=1_048_576, **setting_overrides)
        self.services, self.passwords = DevServices.with_demo_data(PasswordHasher(4), self.clock)
        self.app = create_app(services=self.services, settings=self.settings, clock=self.clock)
        self.client = TestClient(self.app, raise_server_exceptions=False)

    def login(self, username: str) -> str:
        resp = self.client.post(
            "/api/v1/auth/login", json={"username": username, "password": self.passwords[username]}
        )
        assert resp.status_code == 200, resp.text
        token: str = resp.json()["access_token"]
        return token

    @staticmethod
    def bearer(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    def as_user(self, username: str, idempotency_key: str | None = None) -> dict[str, str]:
        headers = self.bearer(self.login(username))
        headers["Idempotency-Key"] = idempotency_key or str(uuid.uuid4())
        return headers
