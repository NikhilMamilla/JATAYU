"""The register of approved loans (GET /sanctions). The ledger table holds a row for EVERY decision; only an approval may
ever show here. A rejected loan in this list would be a serious mistake."""

from __future__ import annotations

from typing import Any

import pytest
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _decision_body,
    _simulate_worker,
    h,  # noqa: F401
)

from saakshya.contracts.cam import compute_cam_hash
from saakshya.contracts.proposal import compute_proposal_hash
from saakshya.store.repos import cam_versions, proposals

pytestmark = pytest.mark.unit
PATH = "/api/v1/sanctions"


def _real_hashes(h: StoreHarness, case_id: str) -> None:  # noqa: F811
    """The stand-in worker writes 'aaaa…'; here the hashes are the real ones, as the agents write them."""
    loan = proposals.latest_proposal(h.conn, case_id, 1)
    memo = cam_versions.latest_cam_version(h.conn, case_id, 1)
    assert loan is not None and memo is not None
    loan = loan.model_copy(update={"proposal_hash": compute_proposal_hash(loan)})
    memo = memo.model_copy(update={"cam_hash": compute_cam_hash(memo)})
    h.conn.execute(
        "UPDATE proposals SET payload_json = ?, proposal_hash = ? WHERE case_id = ?",
        (loan.model_dump_json(), loan.proposal_hash, case_id),
    )
    h.conn.execute(
        "UPDATE cam_versions SET payload_json = ?, cam_hash = ? WHERE case_id = ?",
        (memo.model_dump_json(), memo.cam_hash, case_id),
    )
    h.conn.commit()


def _decide(h: StoreHarness, kind: str) -> tuple[str, dict[str, Any]]:  # noqa: F811
    case_id = h.create_case()
    h.start_run(case_id)
    _simulate_worker(h, case_id)
    _real_hashes(h, case_id)
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1")).json()
    done = h.client.post(
        f"{CASES}/{case_id}/decision",
        json=_decision_body(packet, kind, "SYNTHETIC reason"),
        headers=h.headers("officer2" if kind == "APPROVE" else "officer1"),  # officer1 opened it
    )
    assert done.status_code == 200, done.text
    return case_id, packet


def test_a_rejected_and_a_sent_back_loan_are_never_in_the_register(h: StoreHarness) -> None:  # noqa: F811
    _decide(h, "REJECT")
    _decide(h, "SEND_BACK")
    assert h.conn.execute("SELECT COUNT(*) FROM ledger_drafts").fetchone()[0] == 2  # the trap
    body = h.client.get(PATH, headers=h.headers("officer1")).json()
    assert body == {"items": [], "total_paise": 0}
    # not even when the table itself says so: the decision counts, never the status of the row alone
    h.conn.execute("UPDATE ledger_drafts SET status = 'SANCTIONED'")
    h.conn.commit()
    assert h.client.get(PATH, headers=h.headers("officer1")).json()["items"] == []


def test_an_approval_shows_the_terms_that_were_approved(h: StoreHarness) -> None:  # noqa: F811
    _decide(h, "REJECT")
    case_id, packet = _decide(h, "APPROVE")
    body = h.client.get(PATH, headers=h.headers("officer1")).json()
    assert len(body["items"]) == 1
    item, loan = body["items"][0], packet["proposal"]
    assert item["case_id"] == case_id and item["business"] == "SYNTHETIC STORE CO"
    assert (item["amount_paise"], item["emi_paise"], item["rate_bp"], item["months"]) == (
        loan["amount_paise"], loan["emi_paise"], loan["rate_bp"], loan["tenure_months"],
    )  # fmt: skip
    assert item["grade"] == loan["risk_grade"] and item["approved_by"] == "officer2"
    assert item["reason"] == "SYNTHETIC reason" and item["entry_id"].startswith("LEDGER-")
    assert (item["proposal_hash"], item["memo_hash"]) == (
        packet["proposal_hash"],
        packet["cam_hash"],
    )
    assert item["fits"] is True and body["total_paise"] == loan["amount_paise"]


def test_the_newest_is_first_and_the_sum_is_the_sum(h: StoreHarness) -> None:  # noqa: F811
    ids = [_decide(h, "APPROVE")[0] for _ in range(3)]
    body = h.client.get(PATH, headers=h.headers("officer1")).json()
    assert [i["case_id"] for i in body["items"]] == ids[::-1]
    assert body["total_paise"] == sum(i["amount_paise"] for i in body["items"])


def test_a_memo_that_was_changed_afterwards_no_longer_fits(h: StoreHarness) -> None:  # noqa: F811
    case_id, _ = _decide(h, "APPROVE")
    h.conn.execute(
        "UPDATE cam_versions SET payload_json = replace(payload_json, 'SYNTHETIC', 'CHANGED') WHERE case_id = ?",
        (case_id,),
    )
    assert h.conn.total_changes > 0
    h.conn.commit()
    item = h.client.get(PATH, headers=h.headers("officer1")).json()["items"][0]
    assert item["fits"] is False


def test_an_entry_that_was_changed_afterwards_is_not_in_the_sum(h: StoreHarness) -> None:  # noqa: F811
    good, _ = _decide(h, "APPROVE")
    changed, _ = _decide(h, "APPROVE")

    def said() -> str:
        body = {"question": "How many loans are approved?"}
        done = h.client.post("/api/v1/insight/questions", json=body, headers=h.headers("officer1"))
        assert done.status_code == 200, done.text
        return str(done.json()["lines"][0]["text"])

    before = h.client.get(PATH, headers=h.headers("officer1")).json()
    assert "2 loans approved" in said() and "changed" not in said()
    h.conn.execute(
        "UPDATE cam_versions SET payload_json = replace(payload_json, 'SYNTHETIC', 'CHANGED') WHERE case_id = ?",
        (changed,),
    )
    h.conn.commit()
    body = h.client.get(PATH, headers=h.headers("officer1")).json()
    fits = {i["case_id"]: i["fits"] for i in body["items"]}
    assert fits == {good: True, changed: False}  # it stays in the list, marked
    left = next(i["amount_paise"] for i in body["items"] if i["case_id"] == good)
    assert 0 < body["total_paise"] == left < before["total_paise"]
    assert "1 of them was changed after the approval and is not in this sum." in said()


def test_a_changed_entry_shows_what_was_approved_only_when_a_copy_proves_it(
    h: StoreHarness,  # noqa: F811
) -> None:
    case_id, packet = _decide(h, "APPROVE")

    def entry() -> dict[str, Any]:
        items = h.client.get(PATH, headers=h.headers("officer1")).json()["items"]
        return dict(items[0])

    assert entry()["approved"] is None  # it fits: there is nothing to compare
    loan = packet["proposal"]
    raised = loan["amount_paise"] + 30_00_000_00
    sql = (
        "UPDATE {} SET payload_json = json_set(payload_json, '$.amount_paise', ?) WHERE case_id = ?"
    )
    h.conn.execute(sql.format("ledger_drafts"), (raised, case_id))
    h.conn.commit()
    changed = entry()
    assert changed["fits"] is False and changed["amount_paise"] == raised
    assert changed["approved"] == {
        "amount_paise": loan["amount_paise"],
        "months": loan["tenure_months"],
        "rate_bp": loan["rate_bp"],
        "emi_paise": loan["emi_paise"],
        "grade": loan["risk_grade"],
    }
    h.conn.execute(sql.format("proposals"), (raised, case_id))  # the other copy is changed too
    h.conn.commit()
    assert entry()["fits"] is False and entry()["approved"] is None


@pytest.mark.parametrize("user", ["officer1", "admin1", "analyst1"])
def test_every_role_may_look_and_nobody_can_change_an_entry(h: StoreHarness, user: str) -> None:  # noqa: F811
    headers = h.headers(user)
    assert h.client.get(PATH, headers=headers).status_code == 200
    for method in ("post", "put", "patch", "delete"):
        assert h.client.request(method, PATH, headers=headers).status_code == 405
    assert h.client.get(PATH).status_code == 401
