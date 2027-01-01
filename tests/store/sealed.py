"""Not a test module: real fingerprints for proposals and memos that tests build by hand. APPROVE
works the fingerprint out again from the stored content, so a placeholder like "aaaa..." is refused."""

from __future__ import annotations

import sqlite3

from saakshya.contracts.cam import CamVersion, compute_cam_hash
from saakshya.contracts.proposal import LoanProposal, compute_proposal_hash
from saakshya.store.repos import cam_versions, proposals


def sealed[T: (LoanProposal, CamVersion)](record: T) -> T:
    """The same record with the hash the agents would write."""
    if isinstance(record, LoanProposal):
        return record.model_copy(update={"proposal_hash": compute_proposal_hash(record)})
    return record.model_copy(update={"cam_hash": compute_cam_hash(record)})


def stored_hashes(conn: sqlite3.Connection, case_id: str, run_no: int = 1) -> dict[str, str]:
    """What the review page hands to the officer's request."""
    proposal = proposals.latest_proposal(conn, case_id, run_no)
    memo = cam_versions.latest_cam_version(conn, case_id, run_no)
    assert proposal is not None and memo is not None
    return {"proposal_hash": proposal.proposal_hash, "cam_hash": memo.cam_hash}
