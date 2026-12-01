"""API settings, the `Services` protocol the routers call, and FastAPI dependencies.

Owner: Rishith.
The routers never talk to the store or the orchestrator directly; they call a `Services` object.
Week 1: tests inject fakes and dev mode uses in-memory dev services. Week 2: Nikhil's lifecycle functions.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Annotated, Protocol, Self

from fastapi import Depends, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator

DEV_ENV = "dev"
_DEFAULT_ENV = "unset"  # fail closed: a missing SAAKSHYA_ENV is treated as NOT dev


class ApiSettings(BaseModel):
    """Limits and switches for the API.

    Defaults are the values proposed in CCR-004 item 7 and spike R1. They move to `config/app.yaml`
    (`api:` section, owned by Nikhil) once he adds it; see docs/architecture/api/REQUESTS_TO_NIKHIL.md.
    Fails (pydantic ValidationError) when demo data is requested outside dev.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    env: str = Field(default=_DEFAULT_ENV, min_length=1, max_length=32)
    demo_data: bool = False
    max_json_body_bytes: int = Field(default=1_048_576, gt=0)
    # Hansika's chunked upload router enforces its own (larger) limits.
    body_limit_exempt_prefixes: tuple[str, ...] = ("/api/v1/uploads",)
    access_token_minutes: int = Field(default=60, gt=0)
    login_max_failures: int = Field(default=5, gt=0)
    login_lockout_minutes: int = Field(default=15, gt=0)
    page_size_default: int = Field(default=20, gt=0)
    page_size_max: int = Field(default=100, gt=0)
    bcrypt_cost: int = Field(default=13, ge=4, le=31)  # spike R1: 13 = ~374 ms on Rishith's laptop

    @property
    def is_dev(self) -> bool:
        return self.env == DEV_ENV

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.demo_data and not self.is_dev:
            raise ValueError("SAAKSHYA_DEMO_DATA=1 is only allowed with SAAKSHYA_ENV=dev")
        if self.page_size_default > self.page_size_max:
            raise ValueError("page_size_default must not exceed page_size_max")
        return self

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> ApiSettings:
        """Read SAAKSHYA_ENV and SAAKSHYA_DEMO_DATA. Raises ValueError on an unrecognised demo flag."""
        env = os.environ if environ is None else environ
        demo_flag = env.get("SAAKSHYA_DEMO_DATA", "0").strip()
        if demo_flag not in ("", "0", "1"):
            raise ValueError("SAAKSHYA_DEMO_DATA must be 0 or 1")
        return cls(
            env=env.get("SAAKSHYA_ENV", _DEFAULT_ENV).strip() or _DEFAULT_ENV,
            demo_data=demo_flag == "1",
        )


class Services(Protocol):
    """What the routers need from the rest of the system. Grows endpoint by endpoint."""

    def is_ready(self) -> bool:
        """True when the store and other dependencies answer. Must not raise."""
        ...


def get_settings(request: Request) -> ApiSettings:
    settings: ApiSettings = request.app.state.settings
    return settings


def get_optional_services(request: Request) -> Services | None:
    services: Services | None = request.app.state.services
    return services


def get_request_id(request: Request) -> str:
    request_id: str = request.state.request_id
    return request_id


SettingsDep = Annotated[ApiSettings, Depends(get_settings)]
OptionalServicesDep = Annotated[Services | None, Depends(get_optional_services)]
RequestIdDep = Annotated[str, Depends(get_request_id)]
