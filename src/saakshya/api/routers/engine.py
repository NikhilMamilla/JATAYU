"""The rules and the score behind every decision, readable by any signed-in user. It holds no case data."""

from __future__ import annotations

from fastapi import APIRouter

from saakshya.api.auth import AnyRoleDep
from saakshya.api.engine_view import engine_view
from saakshya.api.errors import error_responses
from saakshya.api.schemas import EngineView

router = APIRouter(prefix="/api/v1/engine", tags=["engine"])


@router.get("", response_model=EngineView, responses=error_responses(401, 403, 503))
def get_engine(user: AnyRoleDep) -> EngineView:
    return engine_view()
