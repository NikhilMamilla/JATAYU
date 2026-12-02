"""T-API tests for objections and decisions (on DEV services that mimic the store invariant)."""

from __future__ import annotations

import uuid

import pytest
from tests.api.helpers import Harness

from saakshya.api.schemas import AuditAction, PolicyOutcome

CASES = "/api/v1/cases"


@pytest.fixture
def h() -> Harness:
    return Harness()


def _err(resp: object) -> dict[str, object]:
    return dict(resp.json()["error"])  # type: ignore[attr-defined]


def _binding(h: Harness, case_id: str, headers: dict[str, str]) -> dict[str, object]:
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=headers).json()
    return {k: packet[k] for k in ("case_version", "run_no", "proposal_hash", "cam_hash")}


def _decide(h: Harness, case_id: str, headers: dict[str, str], **body: object) -> object:
    return h.client.post(f"{CASES}/{case_id}/decision", json=body, headers=headers)


def test_t_api_50_officer_approves_clean_case_identity_from_token(h: Harness) -> None:
    headers = h.as_user("officer1")
    resp = _decide(h, "CASE-A001", headers, kind="APPROVE", **_binding(h, "CASE-A001", headers))
    assert resp.status_code == 200, resp.text  # type: ignore[attr-defined]
    body = resp.json()  # type: ignore[attr-defined]
    officer = h.services.get_user_by_username("officer1")
    assert officer is not None
    assert body["decided_by"] == officer.user_id
    assert body["decided_by_role"] == "officer"
    assert body["resulting_status"] == "APPROVED"
    case = h.client.get(f"{CASES}/CASE-A001", headers=headers).json()
    assert case["status"] == "APPROVED"


def test_t_api_51_body_cannot_name_the_decider(h: Harness) -> None:
    headers = h.as_user("officer1")
    resp = _decide(
        h,
        "CASE-A001",
        headers,
        kind="APPROVE",
        decided_by="u-someone-else",
        **_binding(h, "CASE-A001", headers),
    )
    assert resp.status_code == 422  # type: ignore[attr-defined]
    assert "body.decided_by" in _err(resp)["details"]["fields"]  # type: ignore[index]


def test_t_api_52_analyst_cannot_decide_or_answer(h: Harness) -> None:
    headers = h.as_user("analyst1")
    resp = _decide(h, "CASE-A001", headers, kind="APPROVE", **_binding(h, "CASE-A001", headers))
    assert resp.status_code == 403  # type: ignore[attr-defined]
    assert _err(resp)["code"] == "E-AUTH-003"
    answer = h.client.post(
        f"{CASES}/CASE-C001/objections/CASE-C001-O1/answer",
        json={"answer_text": "Checked the original document."},
        headers=headers,
    )
    assert _err(answer)["code"] == "E-AUTH-003"


@pytest.mark.parametrize("field", ["case_version", "run_no", "proposal_hash", "cam_hash"])
def test_t_api_53_stale_binding_value_is_refused_and_audited(h: Harness, field: str) -> None:
    headers = h.as_user("officer1")
    binding = _binding(h, "CASE-A001", headers)
    binding[field] = binding[field] + 1 if isinstance(binding[field], int) else "f" * 64
    resp = _decide(h, "CASE-A001", headers, kind="APPROVE", **binding)
    assert resp.status_code == 409  # type: ignore[attr-defined]
    err = _err(resp)
    assert err["code"] == "E-DEC-001"
    assert err["details"] == {"fields": field}
    refused, _ = h.services.list_audit("CASE-A001", AuditAction.DECISION_REFUSED, 0, 10)
    assert refused[0].error_code == "E-DEC-001"


def test_t_api_54_open_hard_objection_blocks_approval_but_not_rejection(h: Harness) -> None:
    headers = h.as_user("officer1")
    binding = _binding(h, "CASE-B001", headers)
    blocked = _decide(h, "CASE-B001", headers, kind="APPROVE", **binding)
    assert _err(blocked)["code"] == "E-DEC-002"
    assert _err(blocked)["details"] == {
        "open_objections": "1",
        "open_hard": "1",
        "open_critical": "1",
    }
    no_reason = _decide(
        h, "CASE-B001", {**headers, "Idempotency-Key": str(uuid.uuid4())}, kind="REJECT", **binding
    )
    assert _err(no_reason)["code"] == "E-API-002"
    rejected = _decide(
        h,
        "CASE-B001",
        {**headers, "Idempotency-Key": str(uuid.uuid4())},
        kind="REJECT",
        reason_text="Circular trading confirmed.",
        **binding,
    )
    assert rejected.status_code == 200  # type: ignore[attr-defined]
    assert rejected.json()["resulting_status"] == "REJECTED"  # type: ignore[attr-defined]


def test_t_api_55_hard_objection_cannot_be_answered(h: Harness) -> None:
    resp = h.client.post(
        f"{CASES}/CASE-B001/objections/CASE-B001-O1/answer",
        json={"answer_text": "I accept the circular trading risk."},
        headers=h.as_user("officer1"),
    )
    assert resp.status_code == 409
    assert _err(resp)["code"] == "E-DEC-005"


def test_t_api_56_answering_overridable_objection_unblocks_but_makes_old_view_stale(
    h: Harness,
) -> None:
    headers = h.as_user("officer1")
    old = _binding(h, "CASE-C001", headers)
    assert _err(_decide(h, "CASE-C001", headers, kind="APPROVE", **old))["code"] == "E-DEC-002"

    answer = h.client.post(
        f"{CASES}/CASE-C001/objections/CASE-C001-O1/answer",
        json={"answer_text": "Hidden text ignored; original statement verified with the bank."},
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert answer.status_code == 200
    assert answer.json()["status"] == "ANSWERED"
    assert answer.json()["answered_by"]

    stale = _decide(
        h, "CASE-C001", {**headers, "Idempotency-Key": str(uuid.uuid4())}, kind="APPROVE", **old
    )
    assert _err(stale)["code"] == "E-DEC-001"
    fresh = _binding(h, "CASE-C001", headers)
    assert fresh["case_version"] == old["case_version"] + 1  # type: ignore[operator]
    ok = _decide(
        h,
        "CASE-C001",
        {**headers, "Idempotency-Key": str(uuid.uuid4())},
        kind="APPROVE",
        reason_text="Hidden text ignored; figures verified against the bank's own statement.",
        **fresh,
    )
    assert ok.status_code == 200  # type: ignore[attr-defined]


def _answer_c(h: Harness, headers: dict[str, str]) -> None:
    answer = h.client.post(
        f"{CASES}/CASE-C001/objections/CASE-C001-O1/answer",
        json={"answer_text": "Hidden text ignored; original statement verified with the bank."},
        headers={**headers, "Idempotency-Key": str(uuid.uuid4())},
    )
    assert answer.status_code == 200, answer.text


def test_t_api_63_approve_after_cleared_overridable_needs_reason_e_dec_007(h: Harness) -> None:
    headers = h.as_user("officer1")
    _answer_c(h, headers)
    binding = _binding(h, "CASE-C001", headers)
    for reason in ("", "   "):
        resp = _decide(
            h,
            "CASE-C001",
            {**headers, "Idempotency-Key": str(uuid.uuid4())},
            kind="APPROVE",
            reason_text=reason,
            **binding,
        )
        assert resp.status_code == 409  # type: ignore[attr-defined]
        assert _err(resp)["code"] == "E-DEC-007"
    refused, _ = h.services.list_audit("CASE-C001", AuditAction.DECISION_REFUSED, 0, 10)
    assert {e.error_code for e in refused} == {"E-DEC-007"}


@pytest.mark.parametrize("outcome", ["FAIL", "UNKNOWN"])
def test_t_api_64_failing_or_unknown_hard_policy_blocks_approval_e_dec_006(
    h: Harness, outcome: str
) -> None:
    # Case A has no objections; make its HARD DSCR rule FAIL or UNKNOWN (a re-run's result in real life).
    packet = h.services.cases["CASE-A001"].packet
    assert packet is not None
    packet.policy_results[0] = packet.policy_results[0].model_copy(
        update={"outcome": PolicyOutcome(outcome)}
    )
    headers = h.as_user("officer1")
    resp = _decide(h, "CASE-A001", headers, kind="APPROVE", **_binding(h, "CASE-A001", headers))
    assert resp.status_code == 409  # type: ignore[attr-defined]
    assert _err(resp)["code"] == "E-DEC-006"
    assert _err(resp)["details"] == {"rules": "POL-DSCR-MIN"}


def test_t_api_65_open_objection_is_checked_before_policy(h: Harness) -> None:
    # Case B has an open objection AND a failing HARD rule: the store reports E-DEC-002 first.
    headers = h.as_user("officer1")
    resp = _decide(h, "CASE-B001", headers, kind="APPROVE", **_binding(h, "CASE-B001", headers))
    assert _err(resp)["code"] == "E-DEC-002"


def test_t_api_66_hard_policy_failure_does_not_block_reject(h: Harness) -> None:
    packet = h.services.cases["CASE-A001"].packet
    assert packet is not None
    packet.policy_results[0] = packet.policy_results[0].model_copy(
        update={"outcome": PolicyOutcome.FAIL}
    )
    headers = h.as_user("officer1")
    resp = _decide(
        h,
        "CASE-A001",
        headers,
        kind="REJECT",
        reason_text="DSCR below the hard minimum.",
        **_binding(h, "CASE-A001", headers),
    )
    assert resp.status_code == 200  # type: ignore[attr-defined]


@pytest.mark.parametrize("text", ["", "too short"])
def test_t_api_57_answer_text_is_required_and_meaningful(h: Harness, text: str) -> None:
    resp = h.client.post(
        f"{CASES}/CASE-C001/objections/CASE-C001-O1/answer",
        json={"answer_text": text},
        headers=h.as_user("officer1"),
    )
    assert _err(resp)["code"] == "E-API-002"


def test_t_api_58_decision_idempotency(h: Harness) -> None:
    headers = h.as_user("officer1")
    binding = _binding(h, "CASE-A001", headers)
    first = _decide(h, "CASE-A001", headers, kind="APPROVE", **binding)
    replay = _decide(h, "CASE-A001", headers, kind="APPROVE", **binding)
    assert first.json() == replay.json()  # type: ignore[attr-defined]
    assert len(h.services.decisions) == 1
    conflict = _decide(
        h, "CASE-A001", headers, kind="REJECT", reason_text="changed my mind", **binding
    )
    assert conflict.status_code == 409  # type: ignore[attr-defined]
    assert _err(conflict)["code"] == "E-DEC-004"


def test_t_api_59_second_decision_on_a_decided_case_is_refused(h: Harness) -> None:
    headers = h.as_user("officer1")
    binding = _binding(h, "CASE-A001", headers)
    _decide(h, "CASE-A001", headers, kind="APPROVE", **binding)
    again = _decide(
        h, "CASE-A001", {**headers, "Idempotency-Key": str(uuid.uuid4())}, kind="APPROVE", **binding
    )
    assert _err(again)["code"] == "E-API-008"


def test_t_api_60_decision_requires_idempotency_key(h: Harness) -> None:
    headers = h.bearer(h.login("officer1"))
    resp = _decide(h, "CASE-A001", headers, kind="APPROVE", **_binding(h, "CASE-A001", headers))
    assert resp.status_code == 428  # type: ignore[attr-defined]
    assert _err(resp)["code"] == "E-API-007"


@pytest.mark.parametrize("kind", ["DISBURSE", "PAYOUT", "approve", ""])
def test_t_api_61_only_three_decision_kinds_exist(h: Harness, kind: str) -> None:
    headers = h.as_user("officer1")
    resp = _decide(h, "CASE-A001", headers, kind=kind, **_binding(h, "CASE-A001", headers))
    assert _err(resp)["code"] == "E-API-002"


def test_t_api_62_admin_may_decide(h: Harness) -> None:
    headers = h.as_user("admin1")
    resp = _decide(
        h,
        "CASE-B001",
        headers,
        kind="SEND_BACK",
        reason_text="Need related-party statements.",
        **_binding(h, "CASE-B001", headers),
    )
    assert resp.status_code == 200  # type: ignore[attr-defined]
    assert resp.json()["resulting_status"] == "SENT_BACK"  # type: ignore[attr-defined]
