"""Shared fixtures for API tests (Rishith)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from tests.api.helpers import ReadyServices, dev_settings

from saakshya.api.app import create_app
from saakshya.api.deps import ApiSettings, Services


@pytest.fixture
def make_client() -> Callable[..., TestClient]:
    def _make(services: Services | None = None, settings: ApiSettings | None = None) -> TestClient:
        app = create_app(services=services, settings=settings or dev_settings())
        return TestClient(app, raise_server_exceptions=False)

    return _make


@pytest.fixture
def client(make_client: Callable[..., TestClient]) -> TestClient:
    return make_client(services=ReadyServices())
