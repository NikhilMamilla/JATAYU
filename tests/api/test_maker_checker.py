"""CCR-012 over HTTP, on the real store and on the dev stand-in: the person who opened a case cannot approve it."""

from __future__ import annotations

import pytest
from tests.api.helpers import Harness
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _decision_body,
    _err,
    _ready_case,
    h,  # noqa: F401
)

pytestmark = pytest.mark.unit


def _refusals(h: StoreHarness, case_id: str) -> int:  # noqa: F811
    return int(
        h.conn.execute(
            "SELECT COUNT(*) FROM audit_log WHERE case_id = ? AND action = 'DECISION_REFUSED' "
            "AND error_code = 'E-DEC-008'",
            (case_id,),
        ).fetchone()[0]
    )


def test_the_officer_who_opened_the_case_is_refused_and_another_one_approves(
    h: StoreHarness,  # noqa: F811
) -> None:
    case_id, packet = _ready_case(h)  # opened by officer1
    url, body = f"{CASES}/{case_id}/decision", _decision_body(packet)
    for count in (1, 2):  # every call has a new idempotency key
        refused = h.client.post(url, json=body, headers=h.headers("officer1"))
        assert (refused.status_code, _err(refused)) == (403, "E-DEC-008")
        assert _refusals(h, case_id) == count
    detail = h.client.get(f"{CASES}/{case_id}", headers=h.headers("officer1")).json()
    assert detail["status"] == "AWAITING_APPROVAL" and detail["last_decision"] is None
    assert h.count("ledger_drafts", case_id) == 0

    done = h.client.post(url, json=body, headers=h.headers("officer2"))
    assert done.status_code == 200, done.text
    detail = h.client.get(f"{CASES}/{case_id}", headers=h.headers("officer1")).json()
    assert detail["status"] == "APPROVED"
    assert (detail["created_by_name"], detail["last_decision"]["decided_by_name"]) == (
        "officer1",
        "officer2",
    )


@pytest.mark.parametrize("kind", ["REJECT", "SEND_BACK"])
def test_the_officer_who_opened_the_case_can_reject_it_and_send_it_back(
    h: StoreHarness,  # noqa: F811
    kind: str,
) -> None:
    case_id, packet = _ready_case(h)
    body = _decision_body(packet, kind, "SYNTHETIC reason")
    done = h.client.post(f"{CASES}/{case_id}/decision", json=body, headers=h.headers("officer1"))
    assert done.status_code == 200, done.text


def test_an_admin_who_opened_the_case_is_refused(h: StoreHarness) -> None:  # noqa: F811
    case_id, packet = _ready_case(h)
    h.conn.execute(
        "UPDATE cases SET created_by = ? WHERE case_id = ?", (h.user_ids["admin1"], case_id)
    )
    url, body = f"{CASES}/{case_id}/decision", _decision_body(packet)
    refused = h.client.post(url, json=body, headers=h.headers("admin1"))
    assert (refused.status_code, _err(refused)) == (403, "E-DEC-008")


def test_the_screen_can_tell_who_opened_the_case(h: StoreHarness) -> None:  # noqa: F811
    """The screen compares `created_by` with the id of the signed-in user, so both must be the same kind of id."""
    case_id = h.create_case()
    headers = h.headers("officer1")
    me = h.client.get("/api/v1/auth/me", headers=headers).json()
    assert h.client.get(f"{CASES}/{case_id}", headers=headers).json()["created_by"] == me["user_id"]


def test_the_dev_services_have_the_same_rule() -> None:
    dev = Harness()
    case_id = "CASE-A001"
    dev.services.cases[case_id].created_by = dev.services.get_user_by_username("officer1").user_id  # type: ignore[union-attr]
    packet = dev.client.get(f"{CASES}/{case_id}/review", headers=dev.as_user("officer1")).json()
    url, body = f"{CASES}/{case_id}/decision", _decision_body(packet)
    refused = dev.client.post(url, json=body, headers=dev.as_user("officer1"))
    assert (refused.status_code, _err(refused)) == (403, "E-DEC-008")
    assert dev.services.audit[-1].view.error_code == "E-DEC-008"
    done = dev.client.post(url, json=body, headers=dev.as_user("officer2"))
    assert done.status_code == 200, done.text
