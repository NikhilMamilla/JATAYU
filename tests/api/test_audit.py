"""T-API tests for the audit endpoints."""

from __future__ import annotations

import pytest
from tests.api.helpers import Harness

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
