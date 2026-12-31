"""The decision certificate: an integrity check of a decided case. A read only; it writes nothing.

It answers one question: do the stored loan, memo, audit log and approver still fit what was approved? Each check says
`MATCH` or `DOES_NOT_MATCH`, nothing more (no chain details). It is not a signature. A match shows that the stored values
still give what was recorded; it does not prove that nothing else was changed, and the words in the answer say so.

What was checked is kept apart from what was not: every rule is shown as the policy stored it (PASS, FAIL or UNKNOWN),
and a rule that could not be checked or a search that was cut short is listed under `not_checked`, never as a pass.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Final, Literal

import structlog
from pydantic import Field

from saakshya.api.sanctions_view import ApprovedTerms
from saakshya.api.schemas import ApiModel, UntrustedText
from saakshya.contracts.audit import AuditAction
from saakshya.contracts.cam import compute_cam_hash
from saakshya.contracts.decision import Decision
from saakshya.contracts.enums import FactBasis, ObjectionStatus
from saakshya.contracts.proposal import compute_proposal_hash
from saakshya.kernel.policy.errors import PolicyInvalid
from saakshya.orchestrator.policy_wiring import load_active_bundle
from saakshya.store import audit_chain
from saakshya.store.repos import (
    audit_log,
    cam_versions,
    cases,
    decisions,
    findings,
    policy_results,
    proposals,
    users,
)

log = structlog.get_logger(__name__)

CheckName = Literal["PROPOSAL_HASH", "MEMO_HASH", "AUDIT_LOG", "APPROVER_AND_TIME"]
CheckResult = Literal["MATCH", "DOES_NOT_MATCH"]

NOTE: Final = (
    "This is an integrity check, not a digital signature. It shows whether the stored loan, memo and audit log "
    "still give what was recorded when the decision was made."
)
COVERS: Final = (
    "The approved loan: the stored loan still gives the fingerprint the officer approved.",
    "The memo: the stored memo still gives the fingerprint the officer approved.",
    "The audit log: its lines still follow each other as they were written.",
    "The approver and the time: the decision and its audit log line name the same person and the same moment.",
)
DOES_NOT_COVER: Final = (
    "The stored rule results: they are shown as stored. No check here shows that they are unchanged since the "
    "decision.",
    "Editing the loan and the decision's own stored loan fingerprint together: the check compares the loan with "
    "that stored fingerprint, so a loan and a fingerprint changed to fit each other still match.",
    "Editing the memo and the decision's own stored memo fingerprint together: the same limit holds for the memo.",
    "An audit log cut short or sealed again from the start; for that, keep a checkpoint outside this computer.",
)
POLICY_NOT_AVAILABLE: Final = (
    "Not available: the policy file loaded now is not the one this run was pinned to, so its name and version are "
    "not shown."
)
POLICY_SAME: Final = "The policy file loaded now is the one this run was pinned to."


class CertificateCheck(ApiModel):
    name: CheckName
    result: CheckResult
    says: str = Field(description="what this check compared, in words")


class CertificateRule(ApiModel):
    rule_id: str
    kind: str
    outcome: str = Field(description="PASS, FAIL or UNKNOWN, as the policy stored it")
    value_shown: str
    threshold_shown: str


class NotChecked(ApiModel):
    what: str = Field(description="the rule id or the finding code")
    why: Literal["NOT_CHECKED_RULE", "NOT_STORED_RULE", "NOT_CHECKED_SEARCH"]
    text: UntrustedText


class CertificateView(ApiModel):
    note: str
    case_id: str
    business: UntrustedText | None
    decision_id: str
    decision: str
    run_no: int = Field(ge=1)
    decided_by: str | None
    decided_by_role: str
    decided_at: datetime
    terms: ApprovedTerms | None = Field(
        description="the loan the officer approved, only from a stored copy that still gives the approved "
        "fingerprint; null when none does"
    )
    policy_hash: str | None
    policy_name: str | None
    policy_version: int | None
    policy_note: str
    rules: list[CertificateRule]
    proposal_hash: str
    memo_hash: str
    checks: list[CertificateCheck]
    all_match: bool
    covers: list[str]
    does_not_cover: list[str]
    not_checked: list[NotChecked]


def _approver_matches(conn: sqlite3.Connection, case_id: str, decision: Decision) -> bool:
    """The audit line written with the decision names the same person and the same moment."""
    events, _ = audit_log.page(conn, case_id, [AuditAction.DECISION_ACCEPTED], offset=0, limit=200)
    return any(
        e.run_no == decision.run_no
        and e.actor_user_id == decision.decided_by
        and e.at == decision.decided_at
        for e in events
    )


def certificate_view(conn: sqlite3.Connection, case_id: str) -> CertificateView | None:
    """The certificate of the latest decision of a case, or `None` when the case has no decision."""
    decision = decisions.latest_for_case(conn, case_id)
    record = cases.get_case(conn, case_id)
    if decision is None or record is None:
        return None
    run_no = decision.run_no
    loan = proposals.latest_proposal(conn, case_id, run_no)
    memo = cam_versions.latest_cam_version(conn, case_id, run_no)
    proposal_ok = loan is not None and compute_proposal_hash(loan) == decision.proposal_hash
    memo_ok = memo is not None and compute_cam_hash(memo) == decision.cam_hash
    audit_ok = audit_chain.verify_chain(conn) is None
    approver_ok = _approver_matches(conn, case_id, decision)

    def check(name: CheckName, ok: bool, says: str) -> CertificateCheck:
        return CertificateCheck(name=name, result="MATCH" if ok else "DOES_NOT_MATCH", says=says)

    checks = [
        check(
            "PROPOSAL_HASH",
            proposal_ok,
            "The stored loan, worked out again, gives the fingerprint approved.",
        ),
        check(
            "MEMO_HASH",
            memo_ok,
            "The stored memo, worked out again, gives the fingerprint approved.",
        ),
        check(
            "AUDIT_LOG",
            audit_ok,
            "Every line of the audit log still follows from the one before it.",
        ),
        check(
            "APPROVER_AND_TIME",
            approver_ok,
            "The decision and its audit log line name the same approver and the same time.",
        ),
    ]

    approver = users.get_by_id(conn, decision.decided_by)
    run = cases.get_run(conn, case_id, run_no)
    policy_hash = None if run is None else run.policy_hash
    name: str | None = None
    version: int | None = None
    note = POLICY_NOT_AVAILABLE
    bundle = None
    try:
        bundle = load_active_bundle()
    except PolicyInvalid:
        log.warning("certificate_policy_not_loaded")
    if bundle is not None and policy_hash is not None and bundle.policy_hash == policy_hash:
        name, version, note = bundle.policy_id, bundle.version, POLICY_SAME

    stored = sorted(
        policy_results.list_policy_results(conn, case_id, run_no), key=lambda r: r.rule_id
    )
    not_checked = [
        NotChecked(
            what=r.rule_id,
            why="NOT_CHECKED_RULE",
            text=f"Rule {r.rule_id} could not be checked: a paper or a figure it needs was missing.",
        )
        for r in stored
        if r.outcome == "UNKNOWN"
    ]
    if name is not None and bundle is not None:  # the rule list is known only for the pinned policy
        have = {r.rule_id for r in stored}
        not_checked += [
            NotChecked(
                what=r.rule_id,
                why="NOT_STORED_RULE",
                text=f"Rule {r.rule_id} has no stored result.",
            )
            for r in bundle.rules
            if r.rule_id not in have
        ]
    not_checked += [
        NotChecked(what=f.code, why="NOT_CHECKED_SEARCH", text=f.summary[:2000])
        for f in findings.list_findings(conn, case_id, run_no)
        if f.basis is FactBasis.MISSING and f.status is ObjectionStatus.OPEN
    ]

    terms = None
    if proposal_ok and loan is not None:
        terms = ApprovedTerms(
            amount_paise=loan.amount_paise,
            months=loan.tenure_months,
            rate_bp=loan.rate_bps,
            emi_paise=loan.emi_paise,
            grade=loan.risk_grade.value,
        )
    return CertificateView(
        note=NOTE,
        case_id=case_id,
        business=record.applicant_name,
        decision_id=decision.decision_id,
        decision=decision.kind.value,
        run_no=run_no,
        decided_by=None if approver is None else approver.username,
        decided_by_role=decision.decided_by_role.value,
        decided_at=decision.decided_at,
        terms=terms,
        policy_hash=policy_hash,
        policy_name=name,
        policy_version=version,
        policy_note=note,
        rules=[
            CertificateRule(
                rule_id=r.rule_id,
                kind=r.kind.value,
                outcome=r.outcome,
                value_shown=r.value_shown,
                threshold_shown=r.threshold_shown,
            )
            for r in stored
        ],
        proposal_hash=decision.proposal_hash,
        memo_hash=decision.cam_hash,
        checks=checks,
        all_match=all(c.result == "MATCH" for c in checks),
        covers=list(COVERS),
        does_not_cover=list(DOES_NOT_COVER),
        not_checked=not_checked,
    )
