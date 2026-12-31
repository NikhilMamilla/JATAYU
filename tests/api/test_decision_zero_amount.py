"""APPROVE on a NONE_FEASIBLE proposal through the API on the real store: 409 E-DEC-006.

Reuses the real-store harness of `test_lifecycle_services` (imported, not changed)."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _decision_body,
    _err,
    _ready_case,
)
from tests.store.sealed import sealed, stored_hashes

from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskGrade
from saakshya.store import db
from saakshya.store.repos import proposals

pytestmark = pytest.mark.unit


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def test_t_api_130_approve_on_a_none_feasible_proposal_is_409_e_dec_006(h: StoreHarness) -> None:
    case_id, _ = _ready_case(h)
    h.conn.execute("DELETE FROM proposals WHERE case_id = ?", (case_id,))
    with db.transaction(h.conn):
        proposals.insert_proposal(
            h.conn,
            sealed(
                LoanProposal(
                    proposal_id=f"PROP-{case_id}-NF",
                    case_id=case_id,
                    run_no=1,
                    amount_paise=0,
                    tenure_months=12,
                    emi_paise=0,
                    rate_bps=1200,
                    binding_constraint="NONE_FEASIBLE",
                    risk_grade=RiskGrade.B,
                    sanctionable=False,
                    rounding_unit_paise=1_00_000,
                    proposal_hash="d" * 64,
                )
            ),
            at=h.clock.now(),
        )
    officer = h.headers("officer1")
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=officer).json()
    assert packet["proposal_hash"] == stored_hashes(h.conn, case_id)["proposal_hash"]
    resp = h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("officer2")
    )
    assert resp.status_code == 409, resp.text
    assert _err(resp) == "E-DEC-006"
    assert h.count("decisions", case_id) == 0
