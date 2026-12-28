"""The rules and the score behind every decision, readable by any signed-in user. It holds no case data.
The code itself is only for the admin."""

from __future__ import annotations

from fastapi import APIRouter

from saakshya.api.auth import AdminDep, AnyRoleDep
from saakshya.api.code_view import CodeView, code_view
from saakshya.api.deps import ClockDep, ServicesDep
from saakshya.api.desk_view import DeskView, desk_view
from saakshya.api.engine_view import engine_view
from saakshya.api.errors import error_responses
from saakshya.api.results_view import ResultsView, results_view
from saakshya.api.schemas import EngineView

router = APIRouter(prefix="/api/v1/engine", tags=["engine"])


@router.get("", response_model=EngineView, responses=error_responses(401, 403, 503))
def get_engine(user: AnyRoleDep) -> EngineView:
    return engine_view()


@router.get("/code", response_model=CodeView, responses=error_responses(401, 403))
def get_code(user: AdminDep) -> CodeView:
    return code_view()


@router.get("/desk", response_model=DeskView, responses=error_responses(401, 403, 503))
def get_desk(user: AnyRoleDep, services: ServicesDep, clock: ClockDep) -> DeskView:
    return desk_view(services, clock.now())


@router.get("/results", response_model=ResultsView, responses=error_responses(401, 403))
def get_results(user: AnyRoleDep) -> ResultsView:
    """Our measured test results, misses included, per set. Made-up documents: not real-world accuracy."""
    return results_view()
