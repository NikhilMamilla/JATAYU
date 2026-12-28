"""The consent record through the API (H6): officers and admins add, every role reads, nothing is ever changed, and it
blocks nothing. Both the store and the dev stand-in."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from tests.api.helpers import Harness
from tests.api.test_lifecycle_services import CASES, StoreHarness, _err

from saakshya.api.consent_view import NOTE

pytestmark = pytest.mark.unit

BODY = {"basis": "SIGNED_FORM", "purpose": "Assess this loan application", "notice_version": "v1"}


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _add(h: StoreHarness, case_id: str, body: dict[str, Any] = BODY, user: str = "officer1") -> Any:
    return h.client.post(f"{CASES}/{case_id}/consent", json=body, headers=h.headers(user))


def test_an_officer_records_consent_and_every_role_reads_it_with_the_note(h: StoreHarness) -> None:
    case_id = h.create_case()
    empty = h.client.get(f"{CASES}/{case_id}/consent", headers=h.headers("analyst1"))
    assert empty.status_code == 200, empty.text
    assert empty.json() == {"case_id": case_id, "records": [], "note": NOTE}

    added = _add(h, case_id)
    assert added.status_code == 201, added.text
    record = added.json()
    assert record["basis"] == "SIGNED_FORM" and record["notice_version"] == "v1"
    assert record["recorded_by_name"] == "officer1"
    second = _add(h, case_id, {**BODY, "basis": "ON_A_CALL", "notice_version": "v2"}, user="admin1")
    assert second.status_code == 201, second.text

    for user in ("analyst1", "officer2", "admin1"):
        listed = h.client.get(f"{CASES}/{case_id}/consent", headers=h.headers(user)).json()
        assert [r["notice_version"] for r in listed["records"]] == ["v1", "v2"]
        assert (
            listed["note"]
            == "This is a record of consent. It is not by itself compliance with the data protection law."
        )


def test_an_analyst_may_not_record_consent(h: StoreHarness) -> None:
    case_id = h.create_case()
    refused = _add(h, case_id, user="analyst1")
    assert refused.status_code == 403
    assert (
        h.client.get(f"{CASES}/{case_id}/consent", headers=h.headers("officer1")).json()["records"]
        == []
    )


def test_an_unknown_case_is_not_found(h: StoreHarness) -> None:
    assert _err(_add(h, "CASE-0000000099")) == "E-API-005"
    assert (
        _err(h.client.get(f"{CASES}/CASE-0000000099/consent", headers=h.headers("officer1")))
        == "E-API-005"
    )


@pytest.mark.parametrize(
    "bad",
    [
        {**BODY, "basis": "SPOKEN"},
        {**BODY, "purpose": ""},
        {**BODY, "purpose": "two\nlines"},
        {**BODY, "purpose": "x" * 201},
        {**BODY, "notice_version": "v 1"},
        {**BODY, "notice_version": "v" * 21},
        {**BODY, "recorded_by": "someone else"},
        {"basis": "SIGNED_FORM", "purpose": "Assess"},
    ],
)
def test_a_bad_body_is_refused_and_nothing_is_recorded(
    h: StoreHarness, bad: dict[str, Any]
) -> None:
    case_id = h.create_case()
    assert _add(h, case_id, bad).status_code == 422
    assert (
        h.client.get(f"{CASES}/{case_id}/consent", headers=h.headers("officer1")).json()["records"]
        == []
    )


def test_there_is_no_way_to_change_or_delete_a_record(h: StoreHarness) -> None:
    case_id = h.create_case()
    assert _add(h, case_id).status_code == 201
    for method in ("PUT", "PATCH", "DELETE"):
        assert (
            h.client.request(
                method, f"{CASES}/{case_id}/consent", headers=h.headers("admin1")
            ).status_code
            == 405
        )


def test_consent_blocks_nothing_and_writes_no_audit_line(h: StoreHarness) -> None:
    case_id = h.create_case()
    signed_in = h.headers("officer1")  # signing in writes its own audit line, so it comes first
    before = h.conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    added = h.client.post(f"{CASES}/{case_id}/consent", json=BODY, headers=signed_in)
    assert added.status_code == 201, added.text
    assert h.conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == before
    without = h.create_case(
        "SYNTHETIC OTHER CO"
    )  # no consent recorded: its run starts the same way
    runs = [
        h.client.post(f"{CASES}/{c}/runs", headers=h.headers("officer1"))
        for c in (case_id, without)
    ]
    assert runs[0].status_code == runs[1].status_code == 202, [r.text for r in runs]


def test_the_dev_stand_in_keeps_records_the_same_way() -> None:
    dev = Harness()
    case_id = dev.client.get(CASES, headers=dev.as_user("officer1")).json()["items"][0]["case_id"]
    added = dev.client.post(
        f"{CASES}/{case_id}/consent", json=BODY, headers=dev.as_user("officer1")
    )
    assert added.status_code == 201, added.text
    assert added.json()["recorded_by_name"] == "officer1"
    assert (
        dev.client.post(
            f"{CASES}/{case_id}/consent", json=BODY, headers=dev.as_user("analyst1")
        ).status_code
        == 403
    )
    listed = dev.client.get(f"{CASES}/{case_id}/consent", headers=dev.as_user("analyst1")).json()
    assert [r["consent_id"] for r in listed["records"]] == [added.json()["consent_id"]]
    assert listed["note"] == NOTE
