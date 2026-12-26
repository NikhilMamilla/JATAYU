"""The register of approved loans: a practice ledger. Each entry is a draft and no money moves from here. A read only."""

from __future__ import annotations

import sqlite3
from datetime import datetime

from pydantic import Field

from saakshya.api.schemas import ApiModel, Paise, UntrustedText
from saakshya.contracts.cam import compute_cam_hash
from saakshya.contracts.proposal import compute_proposal_hash
from saakshya.store.repos import cam_versions, ledger_drafts, proposals
from saakshya.store.repos.ledger_drafts import Sanction


class ApprovedTerms(ApiModel):
    amount_paise: Paise
    months: int
    rate_bp: int
    emi_paise: Paise
    grade: str


class SanctionView(ApiModel):
    entry_id: str
    case_id: str
    run_no: int = Field(ge=1)
    business: UntrustedText | None
    amount_paise: Paise
    months: int
    rate_bp: int
    emi_paise: Paise
    grade: str
    approved_by: str | None
    approved_at: datetime
    reason: UntrustedText
    memo_hash: str
    proposal_hash: str
    fits: bool = Field(
        description="the memo and the proposal of the case still give the two numbers the officer approved"
    )
    approved: ApprovedTerms | None = Field(
        default=None,
        description="only for an entry that no longer fits: the terms the officer approved, when a stored copy of the "
        "loan still gives the approved number; null when no copy does, so they cannot be shown",
    )


class SanctionsView(ApiModel):
    items: list[SanctionView]
    total_paise: Paise = Field(
        description="the sum of the entries that still fit; one that was changed after the approval is not in it"
    )


def _fits(conn: sqlite3.Connection, entry: Sanction) -> bool:
    d = entry.decision
    loan = proposals.latest_proposal(conn, d.case_id, d.run_no)
    memo = cam_versions.latest_cam_version(conn, d.case_id, d.run_no)
    return (
        compute_proposal_hash(entry.loan) == d.proposal_hash
        and loan is not None
        and compute_proposal_hash(loan) == d.proposal_hash
        and memo is not None
        and compute_cam_hash(memo) == d.cam_hash
    )


def _approved(conn: sqlite3.Connection, entry: Sanction) -> ApprovedTerms | None:
    """The approved terms from a copy that is proved to be the approved one, never from one that was changed."""
    d = entry.decision
    for loan in (entry.loan, proposals.latest_proposal(conn, d.case_id, d.run_no)):
        if loan is not None and compute_proposal_hash(loan) == d.proposal_hash:
            return ApprovedTerms(
                amount_paise=loan.amount_paise,
                months=loan.tenure_months,
                rate_bp=loan.rate_bps,
                emi_paise=loan.emi_paise,
                grade=loan.risk_grade.value,
            )
    return None


def sanctions_view(conn: sqlite3.Connection) -> SanctionsView:
    entries = [(e, _fits(conn, e)) for e in ledger_drafts.list_sanctions(conn)]
    items = [
        SanctionView(
            entry_id=e.draft_id,
            case_id=e.decision.case_id,
            run_no=e.decision.run_no,
            business=e.applicant_name,
            amount_paise=e.loan.amount_paise,
            months=e.loan.tenure_months,
            rate_bp=e.loan.rate_bps,
            emi_paise=e.loan.emi_paise,
            grade=e.loan.risk_grade.value,
            approved_by=e.decided_by_name,
            approved_at=e.decision.decided_at,
            reason=e.decision.reason_text or "",
            memo_hash=e.decision.cam_hash,
            proposal_hash=e.decision.proposal_hash,
            fits=fits,
            approved=None if fits else _approved(conn, e),
        )
        for e, fits in entries
    ]
    return SanctionsView(items=items, total_paise=sum(i.amount_paise for i in items if i.fits))
