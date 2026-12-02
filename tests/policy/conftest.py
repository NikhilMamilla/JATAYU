"""Fixtures for tests/policy."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from tests.policy.policy_builders import SHIPPED_POLICY, policy_text

from saakshya.kernel.policy import PolicyBundle, load_policy_from_text


@pytest.fixture
def load() -> Callable[..., PolicyBundle]:
    def _load(*rules: str, **kwargs: str) -> PolicyBundle:
        return load_policy_from_text(policy_text(*rules, **kwargs))

    return _load


@pytest.fixture(scope="session")
def shipped_text() -> str:
    return SHIPPED_POLICY.read_text(encoding="utf-8")


@pytest.fixture(scope="session")
def shipped() -> PolicyBundle:
    return load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))
