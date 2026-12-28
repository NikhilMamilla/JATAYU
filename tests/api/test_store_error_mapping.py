"""T-API-80..: the decision endpoint maps every `store.decisions` refusal to its catalogue code, and the API's
error table mirrors the contracts catalogue. These tests use a fake services layer that raises the store's
own exception types, i.e. exactly what `store.lifecycle.submit_decision` raises (Week 2 wiring)."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from tests.api.helpers import FakeClock, dev_settings

from saakshya.api.app import create_app
from saakshya.api.auth import PasswordHasher
from saakshya.api.dev_services import DevServices
from saakshya.api.errors import API_ERRORS
from saakshya.api.routers.decisions import STORE_DECISION_ERRORS
from saakshya.contracts.errors import ERROR_CATALOGUE
from saakshya.store import decisions as store_decisions


class RefusingServices(DevServices):
    """Dev services whose decision call raises one store refusal, as the real store would."""

    refusal: type[Exception] = ValueError

    def submit_decision(self, *args: object, **kwargs: object):  # type: ignore[no-untyped-def,override]
        raise self.refusal("refused by the store")


@pytest.mark.parametrize(
    ("refusal", "code", "status"),
    [
        (store_decisions.StaleApprovalError, "E-DEC-001", 409),
        (store_decisions.OpenCriticalObjectionError, "E-DEC-002", 409),
        (store_decisions.RoleNotAllowedError, "E-DEC-003", 403),
        (store_decisions.IdempotencyConflictError, "E-DEC-004", 409),
        (store_decisions.PolicyBlockedError, "E-DEC-006", 409),
        (store_decisions.ReasonTextRequiredError, "E-DEC-007", 409),
        (store_decisions.CreatorCannotApproveError, "E-DEC-008", 403),
    ],
)
def test_t_api_80_store_refusals_map_to_catalogue_codes(
    refusal: type[Exception], code: str, status: int
) -> None:
    clock = FakeClock()
    services, passwords = RefusingServices.with_demo_data(PasswordHasher(4), clock)
    assert isinstance(services, RefusingServices)
    services.refusal = refusal
    client = TestClient(
        create_app(
            services=services, settings=dev_settings(max_json_body_bytes=1_048_576), clock=clock
        ),
        raise_server_exceptions=False,
    )
    token = client.post(
        "/api/v1/auth/login", json={"username": "officer1", "password": passwords["officer1"]}
    ).json()["access_token"]
    body = {
        "kind": "APPROVE",
        "case_version": 3,
        "run_no": 1,
        "proposal_hash": "a" * 64,
        "cam_hash": "b" * 64,
        "reason_text": "",
    }
    resp = client.post(
        "/api/v1/cases/CASE-A001/decision",
        json=body,
        headers={"Authorization": f"Bearer {token}", "Idempotency-Key": str(uuid.uuid4())},
    )
    assert resp.status_code == status, resp.text
    err = resp.json()["error"]
    assert err["code"] == code
    assert "refused by the store" not in resp.text  # the store's message text never leaks


def test_t_api_81_mapping_covers_every_store_refusal_type() -> None:
    store_codes = dict(store_decisions._ERROR_TYPES)
    assert {cls: code for code, cls in store_codes.items()} == STORE_DECISION_ERRORS


def test_t_api_29_api_error_table_mirrors_the_contracts_catalogue() -> None:
    assert set(API_ERRORS) == set(ERROR_CATALOGUE)
    for code, spec in API_ERRORS.items():
        contract = ERROR_CATALOGUE[code]
        assert (spec.http_status, spec.retryable) == (contract.http_status, contract.retryable), (
            code
        )
