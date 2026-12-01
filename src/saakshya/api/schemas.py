"""Request and response models of the HTTP API.

Owner: Rishith.
Rules: pydantic only, `extra="forbid"`, frozen, no `float` (money is integer paise, ratios are Decimal strings).
Built from contract types where they exist; until contracts v0.1/v1.0 land, the models here are local.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ApiModel(BaseModel):
    """Base for every API model: immutable and strict about unknown fields."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class HealthResponse(ApiModel):
    """Liveness: the process is up. Reveals nothing else."""

    status: Literal["ok"]


class ReadyResponse(ApiModel):
    """Readiness: the services the API depends on answer."""

    status: Literal["ready"]


class ErrorBody(ApiModel):
    """The single error shape. `details` carries only safe, structured hints (never raw exception text)."""

    code: str = Field(pattern=r"^E-[A-Z]{2,4}-\d{3}$")
    message: str = Field(max_length=200)
    retryable: bool
    request_id: str
    details: dict[str, str] = Field(default_factory=dict)


class ErrorEnvelope(ApiModel):
    """Every error response body: `{"error": {...}}`."""

    error: ErrorBody
