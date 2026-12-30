"""T-API tests for the audit endpoints."""

from __future__ import annotations

import json

import pytest
from tests.api.helpers import Harness
from tests.api.test_lifecycle_services import StoreHarness
from tests.api.test_lifecycle_services import h as store_h  # noqa: F401
from tests.api.test_sanctions import _decide

from saakshya.store.audit_chain import Checkpoint, check_against

AUDIT = "/api/v1/audit"


@pytest.fixture
def h() -> Harness:
    return Harness()


def _err(resp: object) -> dict[str, object]:
    return dict(resp.json()["error"])  # type: ignore[attr-defined]


def test_t_api_70_analyst_cannot_read_audit(h: Harness) -> None:
    resp = h.client.get(AUDIT, headers=h.bearer(h.login("analyst1")))
    assert resp.status_code == 403
    assert _err(resp)["code"] == "E-AUTH-003"


def test_t_api_71_officer_reads_audit_newest_first_with_filters(h: Harness) -> None:
    headers = h.bearer(h.login("officer1"))
    body = h.client.get(AUDIT, headers=headers).json()
    assert body["total"] >= 1
    seqs = [e["seq"] for e in body["items"]]
    assert seqs == sorted(seqs, reverse=True)
    only = h.client.get(AUDIT, params={"action": "AUTH_LOGIN_SUCCEEDED"}, headers=headers).json()
    assert {e["action"] for e in only["items"]} == {"AUTH_LOGIN_SUCCEEDED"}
    assert h.client.get(AUDIT, params={"action": "NOPE"}, headers=headers).status_code == 422


def test_t_api_72_verify_is_admin_only(h: Harness) -> None:
    resp = h.client.get(f"{AUDIT}/verify", headers=h.bearer(h.login("officer1")))
    assert _err(resp)["code"] == "E-AUTH-003"


def test_t_api_73_verify_ok_then_detects_tampering(h: Harness) -> None:
    headers = h.bearer(h.login("admin1"))
    ok = h.client.get(f"{AUDIT}/verify", headers=headers).json()
    assert ok["ok"] is True
    assert ok["events_checked"] >= 1
    record = h.services.audit[0]
    record.payload = record.payload.replace("AUTH_LOGIN_SUCCEEDED", "AUTH_LOGOUT")
    broken = h.client.get(f"{AUDIT}/verify", headers=headers).json()
    assert broken == {"ok": False, "events_checked": 1, "first_broken_seq": 1}


def test_only_the_decisions_with_the_business_and_the_role_across_pages(
    store_h: StoreHarness,  # noqa: F811
) -> None:
    kinds = ["APPROVE", "REJECT", "SEND_BACK"]
    made = [_decide(store_h, kind)[0] for kind in kinds]
    headers = store_h.headers("officer1")
    params = {"decisions": "true", "page_size": 1}
    pages = [
        store_h.client.get(AUDIT, params={**params, "page": n}, headers=headers).json()
        for n in (1, 2, 3)
    ]
    assert [p["total"] for p in pages] == [3, 3, 3]  # the count is of the decisions, on every page
    found = [p["items"][0] for p in pages]
    assert [e["case_id"] for e in found] == made[::-1]
    assert [e["decision"] for e in found] == kinds[::-1]
    assert [(e["business"], e["actor_role"], e["actor_name"]) for e in found] == [
        ("SYNTHETIC STORE CO", "officer", who) for who in ("officer1", "officer1", "officer2")
    ]  # newest first; officer1 opened the cases, so officer2 approved
    every = store_h.client.get(AUDIT, headers=headers).json()
    assert every["total"] > 3
    signed_in = next(e for e in every["items"] if e["action"] == "AUTH_LOGIN_SUCCEEDED")
    assert signed_in["business"] is None and signed_in["actor_role"] == "officer"
    system = [e for e in every["items"] if e["actor_user_id"] is None]
    assert all(e["actor_role"] is None for e in system)


@pytest.mark.parametrize("store", [False, True])
def test_a_checkpoint_of_the_last_line_for_officers_and_admins(
    h: Harness,
    store_h: StoreHarness,  # noqa: F811
    store: bool,
) -> None:
    client, officer, analyst, admin = (
        (store_h.client, *(store_h.headers(u) for u in ("officer1", "analyst1", "admin1")))
        if store
        else (h.client, *(h.bearer(h.login(u)) for u in ("officer1", "analyst1", "admin1")))
    )
    refused = client.get(f"{AUDIT}/checkpoint", headers=analyst)
    assert (refused.status_code, _err(refused)["code"]) == (403, "E-AUTH-003")
    assert client.get(f"{AUDIT}/checkpoint").status_code == 401
    newest = client.get(AUDIT, headers=officer).json()
    for headers in (officer, admin):
        body = client.get(f"{AUDIT}/checkpoint", headers=headers).json()
        assert body["format"] == "saakshya-audit-checkpoint-1"
        assert (body["seq"], body["count"]) == (newest["items"][0]["seq"], newest["total"])
        assert body["hash"] == newest["items"][0]["event_hash"]
    if store:  # the file a person downloads is the file the script reads
        found = check_against(store_h.conn, Checkpoint.from_json(json.dumps(body)))
        assert found.status == "OK"


def test_an_old_decision_is_still_found_behind_many_failed_sign_ins(
    store_h: StoreHarness,  # noqa: F811
) -> None:
    """Anybody can write AUTH_LOGIN_FAILED lines without an account. They must not push a decision out of the list."""
    case_id = _decide(store_h, "REJECT")[0]
    headers = store_h.headers("officer1")
    before = store_h.client.get(AUDIT, headers=headers).json()["total"]
    many = 10_001
    store_h.conn.executemany(
        "INSERT INTO audit_log (action, actor_kind, request_id, hash, at) "
        "VALUES ('AUTH_LOGIN_FAILED', 'SYSTEM', 'r', ?, '2026-12-02T10:00:00+00:00')",
        [("a" * 64,)] * many,
    )
    decisions = store_h.client.get(AUDIT, params={"decisions": "true"}, headers=headers).json()
    assert decisions["total"] == 1
    assert decisions["items"][0]["case_id"] == case_id
    assert store_h.client.get(AUDIT, headers=headers).json()["total"] == before + many
    other = {"decisions": "true", "action": "AUTH_LOGIN_FAILED"}  # both filters: nothing is both
    assert store_h.client.get(AUDIT, params=other, headers=headers).json()["total"] == 0
