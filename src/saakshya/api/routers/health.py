"""Liveness and readiness endpoints. No authentication; they reveal nothing sensitive.

Owner: Rishith.
"""

from __future__ import annotations

from fastapi import APIRouter

from saakshya.api.deps import OptionalServicesDep
from saakshya.api.errors import ApiError
from saakshya.api.schemas import ErrorEnvelope, HealthResponse, ReadyResponse

router = APIRouter(prefix="/api/v1", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """The process is up. Never touches dependencies."""
    return HealthResponse(status="ok")


@router.get("/ready", response_model=ReadyResponse, responses={503: {"model": ErrorEnvelope}})
def ready(services: OptionalServicesDep) -> ReadyResponse:
    """The services the API needs answer. 503 E-SYS-002 when none are configured or they are not ready."""
    if services is None or not services.is_ready():
        raise ApiError("E-SYS-002")
    return ReadyResponse(status="ready")
