"""Shared helpers for API tests (Rishith). Tests never use real secrets or real data."""

from __future__ import annotations

from saakshya.api.deps import ApiSettings

SMALL_LIMIT = 1024


class ReadyServices:
    """Minimal fake: only what the health router needs."""

    def __init__(self, ready: bool = True) -> None:
        self.ready = ready

    def is_ready(self) -> bool:
        return self.ready


def dev_settings(**overrides: object) -> ApiSettings:
    values: dict[str, object] = {"env": "dev", "max_json_body_bytes": SMALL_LIMIT, "bcrypt_cost": 4}
    values.update(overrides)
    return ApiSettings.model_validate(values)
