"""The decision certificate (GET /cases/{id}/certificate): an integrity check of a decided case.

Each check says MATCH or DOES_NOT_MATCH. Editing one stored value turns the check that covers it. The
certificate is a read: it writes nothing. It is not a signature and never says it is.
"""

# ruff: noqa: F811
from __future__ import annotations

import json
from typing import Any

import pytest
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _simulate_worker,
    h,  # noqa: F401
)
from tests.api.test_sanctions import _decide, _real_hashes

from saakshya.contracts.cam import compute_cam_hash
from saakshya.contracts.enums import AgentName, FactBasis, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import compute_proposal_hash
from saakshya.orchestrator.policy_wiring import load_active_bundle
from saakshya.store import db
from saakshya.store.repos import cam_versions, findings, policy_results, proposals

pytestmark = pytest.mark.unit


def _get(h: StoreHarness, case_id: str, user: str = "officer1") -> Any:
    return h.client.get(f"{CASES}/{case_id}/certificate", headers=h.headers(user))


def _checks(body: dict[str, Any]) -> dict[str, str]:
    return {c["name"]: c["result"] for c in body["checks"]}


def _approved(h: StoreHarness) -> str:
    case_id, _ = _decide(h, "APPROVE")
    return case_id


def test_an_untouched_approved_case_matches_on_every_check(h: StoreHarness) -> None:
    case_id = _approved(h)
    resp = _get(h, case_id)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert _checks(body) == {
        "PROPOSAL_HASH": "MATCH",
        "MEMO_HASH": "MATCH",
        "AUDIT_LOG": "MATCH",
        "APPROVER_AND_TIME": "MATCH",
    }
    assert body["all_match"] is True
    assert body["case_id"] == case_id and body["decision"] == "APPROVE"
    assert body["decided_by"] == "officer2" and body["terms"]["amount_paise"] == 10_00_000_00
    assert body["proposal_hash"] and body["memo_hash"]


def test_editing_the_stored_amount_breaks_the_proposal_check_only(h: StoreHarness) -> None:
    case_id = _approved(h)
    row = h.conn.execute(
        "SELECT payload_json FROM proposals WHERE case_id = ?", (case_id,)
    ).fetchone()
    edited = json.loads(row["payload_json"])
    edited["amount_paise"] += 1_00
    h.conn.execute(
        "UPDATE proposals SET payload_json = ? WHERE case_id = ?", (json.dumps(edited), case_id)
    )
    h.conn.commit()
    body = _get(h, case_id).json()
    assert _checks(body)["PROPOSAL_HASH"] == "DOES_NOT_MATCH"
    assert _checks(body)["MEMO_HASH"] == "MATCH" and _checks(body)["AUDIT_LOG"] == "MATCH"
    assert body["all_match"] is False
    assert body["terms"] is None  # terms are never read from a copy that does not fit


def test_editing_a_memo_sentence_breaks_the_memo_check_only(h: StoreHarness) -> None:
    case_id = _approved(h)
    row = h.conn.execute(
        "SELECT payload_json FROM cam_versions WHERE case_id = ?", (case_id,)
    ).fetchone()
    edited = row["payload_json"].replace("average monthly credits are stable", "credits are huge")
    assert edited != row["payload_json"]
    h.conn.execute("UPDATE cam_versions SET payload_json = ? WHERE case_id = ?", (edited, case_id))
    h.conn.commit()
    checks = _checks(_get(h, case_id).json())
    assert checks["MEMO_HASH"] == "DOES_NOT_MATCH"
    assert checks["PROPOSAL_HASH"] == "MATCH" and checks["AUDIT_LOG"] == "MATCH"


def test_editing_an_audit_row_breaks_the_audit_check(h: StoreHarness) -> None:
    case_id = _approved(h)
    h.conn.execute(
        "DROP TRIGGER audit_log_no_update"
    )  # the database refuses edits; a copy that was changed outside it does not
    h.conn.execute(
        "UPDATE audit_log SET request_id = 'edited' WHERE seq = (SELECT MIN(seq) FROM audit_log)"
    )
    h.conn.commit()
    body = _get(h, case_id).json()
    assert _checks(body)["AUDIT_LOG"] == "DOES_NOT_MATCH"
    assert "first_broken_seq" not in json.dumps(body)  # a match or not, no chain details


def test_another_approver_in_the_decision_breaks_the_approver_check(h: StoreHarness) -> None:
    case_id = _approved(h)
    row = h.conn.execute(
        "SELECT payload_json FROM decisions WHERE case_id = ?", (case_id,)
    ).fetchone()
    swapped = row["payload_json"].replace(h.user_ids["officer2"], h.user_ids["admin1"])
    assert swapped != row["payload_json"]
    h.conn.execute("UPDATE decisions SET payload_json = ? WHERE case_id = ?", (swapped, case_id))
    h.conn.commit()
    checks = _checks(_get(h, case_id).json())
    assert checks["APPROVER_AND_TIME"] == "DOES_NOT_MATCH"
    assert checks["AUDIT_LOG"] == "MATCH"


def test_a_decision_with_no_audit_line_does_not_match_the_approver_check(h: StoreHarness) -> None:
    case_id = _approved(h)
    headers = h.headers("officer1")
    h.conn.execute("DROP TRIGGER audit_log_no_delete")
    h.conn.execute(
        "DELETE FROM audit_log WHERE case_id = ? AND action = 'DECISION_ACCEPTED'", (case_id,)
    )
    h.conn.commit()
    body = h.client.get(f"{CASES}/{case_id}/certificate", headers=headers).json()
    assert _checks(body)["APPROVER_AND_TIME"] == "DOES_NOT_MATCH"


def test_a_case_with_no_decision_is_a_clear_conflict(h: StoreHarness) -> None:
    case_id = h.create_case()
    h.start_run(case_id)
    _simulate_worker(h, case_id)
    _real_hashes(h, case_id)
    resp = _get(h, case_id)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "E-API-008"
    assert resp.json()["error"]["details"]["reason"] == "NO_DECISION"


def test_an_unknown_case_is_404_and_the_doors_are_the_report_doors(h: StoreHarness) -> None:
    case_id = _approved(h)
    assert _get(h, "CASE-NOPE000000").status_code == 404
    assert _get(h, case_id, "admin1").status_code == 200
    assert _get(h, case_id, "analyst1").status_code == 403
    assert h.client.get(f"{CASES}/{case_id}/certificate").status_code == 401


def test_a_rejection_has_a_certificate_too(h: StoreHarness) -> None:
    case_id, _ = _decide(h, "REJECT")
    body = _get(h, case_id).json()
    assert body["decision"] == "REJECT" and body["all_match"] is True


def test_the_certificate_writes_nothing(h: StoreHarness) -> None:
    case_id = _approved(h)
    tables = (
        "audit_log",
        "decisions",
        "proposals",
        "cam_versions",
        "policy_results",
        "ledger_drafts",
    )

    def counts() -> list[int]:
        return [h.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables]

    headers = h.headers("officer1")  # signing in writes an audit line, so it comes first
    before = counts()
    assert h.client.get(f"{CASES}/{case_id}/certificate", headers=headers).status_code == 200
    assert counts() == before


def test_the_policy_name_shows_only_when_the_loaded_policy_is_the_one_of_the_run(
    h: StoreHarness,
) -> None:
    case_id = _approved(h)
    body = _get(h, case_id).json()
    assert body["policy_name"] is None and body["policy_version"] is None
    assert "not available" in body["policy_note"].lower()
    h.conn.execute("UPDATE runs SET policy_hash = ? WHERE case_id = ?", ("c" * 64, case_id))
    h.conn.commit()
    body = _get(h, case_id).json()
    assert body["policy_hash"] == "c" * 64 and body["policy_name"] is None
    assert "not available" in body["policy_note"].lower()
    bundle = load_active_bundle()
    h.conn.execute(
        "UPDATE runs SET policy_hash = ? WHERE case_id = ?", (bundle.policy_hash, case_id)
    )
    h.conn.commit()
    body = _get(h, case_id).json()
    assert body["policy_hash"] == bundle.policy_hash
    assert body["policy_name"] == bundle.policy_id and body["policy_version"] == bundle.version


def test_each_rule_shows_its_stored_outcome_and_unfinished_checks_are_listed(
    h: StoreHarness,
) -> None:
    case_id = _approved(h)
    with db.transaction(h.conn):
        policy_results.insert_policy_result(
            h.conn,
            case_id,
            1,
            PolicyResult(
                rule_id="RULE-SEED-UNKNOWN",
                outcome="UNKNOWN",
                kind="HARD",
                value_shown="unknown",
                threshold_shown="LTE 3",
                reason_code="UNKNOWN_FACT",
                clause_ref="POL-1.2",
                stage="PRE_STRUCTURING",
            ),
            at=h.clock.now(),
        )
        findings.insert_finding(
            h.conn,
            case_id,
            Finding(
                finding_id="FND-CERT-CUT",
                code="CYCLE_SEARCH_TRUNCATED",
                severity=Severity.MEDIUM,
                basis=FactBasis.MISSING,
                agent=AgentName.FRAUD,
                run_no=1,
                summary="The cycle search stopped at its budget.",
                params={
                    "no_txn_reason": "SEARCH_BUDGET_EXHAUSTED",
                    "ops_used": 1000,
                    "cycles_found": 0,
                    "budget_kind": "OPS",
                    "reproducible": True,
                },
            ),
            at=h.clock.now(),
        )
    body = _get(h, case_id).json()
    rules = {r["rule_id"]: r["outcome"] for r in body["rules"]}
    assert rules.pop("RULE-SEED-UNKNOWN") == "UNKNOWN" and set(rules.values()) == {"PASS"}
    kinds = {(n["what"], n["why"]) for n in body["not_checked"]}
    assert ("RULE-SEED-UNKNOWN", "NOT_CHECKED_RULE") in kinds
    assert ("CYCLE_SEARCH_TRUNCATED", "NOT_CHECKED_SEARCH") in kinds
    assert all("pass" not in n["text"].lower() for n in body["not_checked"])


def test_the_words_say_what_is_covered_and_do_not_oversell(h: StoreHarness) -> None:
    case_id = _approved(h)
    body = _get(h, case_id).json()
    covers = " ".join(body["covers"]).lower()
    for part in ("loan", "memo", "audit log", "approver"):
        assert part in covers
    assert "rule results" in " ".join(body["does_not_cover"]).lower()
    text = json.dumps(body).lower()
    for banned in ("signed", "tamper", "tamper-proof", "tamper proof", "cannot be changed"):
        assert banned not in text
    assert "integrity check" in body["note"].lower()


def test_no_tax_id_or_account_number_is_in_the_answer(h: StoreHarness) -> None:
    case_id = _approved(h)
    text = json.dumps(_get(h, case_id).json()).lower()
    for banned in ("pan", "account_number", "account_no", "ifsc"):
        assert f'"{banned}"' not in text


def test_a_loan_and_its_decision_fingerprint_edited_together_still_match_and_the_words_say_so(
    h: StoreHarness,
) -> None:
    """The limit, shown on purpose: the loan is compared with the fingerprint stored in the decision. If both are
    changed to fit each other the check cannot see it, so the certificate must say so in words."""
    case_id = _approved(h)
    loan = proposals.latest_proposal(h.conn, case_id, 1)
    assert loan is not None
    edited = loan.model_copy(update={"amount_paise": loan.amount_paise + 1_00})
    new_hash = compute_proposal_hash(edited)
    assert new_hash != compute_proposal_hash(loan)
    edited = edited.model_copy(update={"proposal_hash": new_hash})
    h.conn.execute(
        "UPDATE proposals SET payload_json = ?, proposal_hash = ? WHERE case_id = ?",
        (edited.model_dump_json(), new_hash, case_id),
    )
    row = h.conn.execute(
        "SELECT payload_json FROM decisions WHERE case_id = ?", (case_id,)
    ).fetchone()
    h.conn.execute(
        "UPDATE decisions SET payload_json = ?, proposal_hash = ? WHERE case_id = ?",
        (row["payload_json"].replace(compute_proposal_hash(loan), new_hash), new_hash, case_id),
    )
    h.conn.commit()
    body = _get(h, case_id).json()
    assert (
        set(_checks(body).values()) == {"MATCH"} and body["all_match"] is True
    )  # the limit: not seen
    assert body["terms"]["amount_paise"] == loan.amount_paise + 1_00
    said = " ".join(body["does_not_cover"]).lower()
    assert "loan" in said and "together" in said and "audit line holds no fingerprints" in said


def test_a_memo_and_its_decision_fingerprint_edited_together_still_match_and_the_words_say_so(
    h: StoreHarness,
) -> None:
    case_id = _approved(h)
    memo = cam_versions.latest_cam_version(h.conn, case_id, 1)
    assert memo is not None
    old_hash = compute_cam_hash(memo)
    sentences = (
        memo.sentences[0].model_copy(update={"rendered_text": "SYNTHETIC: credits are lower."}),
        *memo.sentences[1:],
    )
    edited = memo.model_copy(update={"sentences": sentences})
    new_hash = compute_cam_hash(edited)
    assert new_hash != old_hash
    edited = edited.model_copy(update={"cam_hash": new_hash})
    h.conn.execute(
        "UPDATE cam_versions SET payload_json = ?, cam_hash = ? WHERE case_id = ?",
        (edited.model_dump_json(), new_hash, case_id),
    )
    row = h.conn.execute(
        "SELECT payload_json FROM decisions WHERE case_id = ?", (case_id,)
    ).fetchone()
    h.conn.execute(
        "UPDATE decisions SET payload_json = ?, cam_hash = ? WHERE case_id = ?",
        (row["payload_json"].replace(old_hash, new_hash), new_hash, case_id),
    )
    h.conn.commit()
    body = _get(h, case_id).json()
    assert (
        set(_checks(body).values()) == {"MATCH"} and body["all_match"] is True
    )  # the limit: not seen
    said = " ".join(body["does_not_cover"]).lower()
    assert "memo" in said and "together" in said and "audit line holds no fingerprints" in said
