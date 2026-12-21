"""T-CHL-30..: entry 43. Every objection code that `challenger_design.md` section 2 says must cite
evidence does cite it, over all 14 registered objection codes (13 plus CHK_SCAN_SIGNAL, CCR-008).

The contract does not catch a missing citation: `Objection` exempts every code in
`OBJECTION_CODES` from the `ev_ids` rule (see `contracts/codes.py`). This test is the guard.

Codes that legitimately cite no evidence id (design section 2, "must cite" column):
- CHK_AGENT_FAILED and AGENT_FAILED: an agent failing has no document behind it.
- CHK_FALLBACK_USED: it cites LLM call ids, which are not evidence ids.
- CHK_BINDING_NOT_REQUESTED: it cites a proposal id, which is not an evidence id.
- CHK_CAM_INSUFFICIENT_EVIDENCE: about the CAM as a whole (post-CAM checklist, not Layer 1).
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from tests.challenger.test_checklist import (
    EV_S,
    EV_T,
    EV_T2,
    _finding,
    _inputs,
    _metric,
    _proposal,
    _result,
)

from saakshya.agents.challenger.checklist import ChecklistInputs, run_checklist
from saakshya.contracts.codes import OBJECTION_CODES
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    BlockerClass,
    FactBasis,
    MetricStatus,
    RuleKind,
    Severity,
)
from saakshya.contracts.objections import Objection

pytestmark = pytest.mark.unit

SCAN_CODE = "CHK_SCAN_SIGNAL"
REGISTERED = OBJECTION_CODES | {SCAN_CODE}
"""CCR-008 adds `CHK_SCAN_SIGNAL` to `OBJECTION_CODES` in a contract PR of its own. The union keeps
these tests valid before and after that PR merges."""

MUST_CITE = frozenset(
    {
        "CHK_SCAN_SIGNAL",
        "CHK_POLICY_HARD",
        "CHK_CRITICAL_FINDING",
        "CHK_AGENT_INCONCLUSIVE",
        "CHK_GST_MISSING",
        "CHK_MISSING_MONTHS",
        "CHK_STALE_BUREAU",
        "CHK_NEAR_LIMIT",
        "CHK_CONTRADICTION",
    }
)
NO_EVIDENCE_ID = frozenset(
    {
        "CHK_AGENT_FAILED",
        "AGENT_FAILED",
        "CHK_FALLBACK_USED",
        "CHK_BINDING_NOT_REQUESTED",
        "CHK_CAM_INSUFFICIENT_EVIDENCE",
    }
)
NOT_LAYER_1 = frozenset({"AGENT_FAILED", "CHK_CAM_INSUFFICIENT_EVIDENCE"})
_REVERSAL = {
    "reversal_count": 1,
    "reversed_paise": 1,
    "share_of_credits_bp": 1,
    "near_period_end_count": 1,
}


def _everything(*, with_evidence: bool = True) -> ChecklistInputs:
    """One case that trips every Layer 1 row. `with_evidence=False` removes the evidence ids the
    inputs carry (the findings keep theirs: a finding of this basis cannot exist without them)."""
    ev = (EV_T,) if with_evidence else ()
    return _inputs(
        policy_results=(
            _result("POL-AMT-001", "FAIL", "600000000", RuleKind.HARD, ev=ev),
            _result("POL-TEN-001", "PASS", "58", RuleKind.HARD, ev=ev),  # near the 60 cap
            _result("POL-BUR-002", "FAIL", "321", RuleKind.SOFT, ev=ev),
        ),
        findings=(
            _finding(
                "F-TAMPER-1",
                "TAMPER_METADATA",
                Severity.CRITICAL,
                ev=(EV_S,),
                params={"signal_kind": "k", "signal_count": 1},
            ),
            _finding(
                "F-SCAN-1",
                "HIDDEN_TEXT",
                Severity.MEDIUM,
                agent=AgentName.INTAKE,
                ev=(EV_S,),
                params={"signal_kind": "OFF_PAGE", "signal_count": 1},
            ),
            _finding("F-REV-1", "REVERSAL_PATTERN", Severity.HIGH, params=_REVERSAL),
            _finding(
                "F-CON-1",
                "GST_BANK_MISMATCH",
                Severity.HIGH,
                FactBasis.CONTRADICTION,
                params={
                    "period_label": "2026-03",
                    "gst_paise": 1,
                    "bank_paise": 2,
                    "ratio_bp": 3,
                    "tolerance_bp": 4,
                    "direction": "BANK_LOW",
                    "adjusted": False,
                },
            ),
            _finding(
                "F-FILING-1",
                "MISSING_FILING",
                Severity.HIGH,
                FactBasis.MISSING,
                params={"form": "GSTR-3B", "period_label": "2026-03", "no_txn_reason": "NOT_FILED"},
                ev=(EV_T2,) if with_evidence else (),
            ),
        ),
        metrics=(
            # the contract lets an INCONCLUSIVE metric keep the evidence it did read
            _metric("DSCR", MetricStatus.INCONCLUSIVE).model_copy(update={"input_ev_ids": ev}),
            _metric("ABB", MetricStatus.PARTIAL).model_copy(update={"input_ev_ids": ev}),
        ),
        proposals=(_proposal("POLICY_CAP"),),
        agent_statuses={
            AgentName.CASH_FLOW: AgentStatus.FAILED,
            AgentName.FRAUD: AgentStatus.FALLBACK,
        },
    )


def _evidence_gaps(objections: Sequence[Objection]) -> list[str]:
    """Codes that must cite evidence but carry none."""
    return sorted({o.code for o in objections if o.code in MUST_CITE and not o.ev_ids})


def test_t_chl_30_the_two_lists_cover_the_14_registered_codes_exactly() -> None:
    assert len(REGISTERED) == 14
    assert MUST_CITE | NO_EVIDENCE_ID == REGISTERED
    assert not MUST_CITE & NO_EVIDENCE_ID
    assert NOT_LAYER_1 <= NO_EVIDENCE_ID


def test_t_chl_31_the_fixture_trips_every_layer_1_row() -> None:
    emitted = {o.code for o in run_checklist(_everything())}
    assert emitted == REGISTERED - NOT_LAYER_1  # the 12 checklist rows


@pytest.mark.parametrize("code", sorted(REGISTERED))
def test_t_chl_32_each_code_cites_evidence_exactly_where_the_design_says(code: str) -> None:
    emitted = [o for o in run_checklist(_everything()) if o.code == code]
    if code in NOT_LAYER_1:
        assert emitted == []  # raised elsewhere (the orchestrator, the post-CAM checklist)
        return
    assert emitted, f"{code} did not fire on the fixture"
    if code in MUST_CITE:
        assert all(o.ev_ids for o in emitted), f"{code} cites no evidence"
    else:
        assert all(o.ev_ids == () for o in emitted)  # documented: no evidence id exists


def test_t_chl_33_removing_the_evidence_from_a_fixture_makes_the_guard_fail() -> None:
    assert _evidence_gaps(run_checklist(_everything())) == []
    stripped = _evidence_gaps(run_checklist(_everything(with_evidence=False)))
    assert stripped == [
        "CHK_AGENT_INCONCLUSIVE",
        "CHK_GST_MISSING",
        "CHK_MISSING_MONTHS",
        "CHK_NEAR_LIMIT",
        "CHK_POLICY_HARD",
        "CHK_STALE_BUREAU",
    ]  # the six rows whose evidence came from the removed ids; findings keep their own


def test_t_chl_34_an_inconclusive_mandatory_metric_with_no_inputs_is_still_a_hard_objection() -> (
    None
):
    """The case the design table does not cover: INCONCLUSIVE because an input was missing, so the
    metric has nothing to cite. The objection must still exist and must still be HARD (Nikhil,
    7 Dec); whether it also has evidence is not what this test is about."""
    inp = _inputs(metrics=(_metric("DSCR", MetricStatus.INCONCLUSIVE),))
    found = [o for o in run_checklist(inp) if o.code == "CHK_AGENT_INCONCLUSIVE"]
    assert len(found) == 1
    assert found[0].blocker_class is BlockerClass.HARD
