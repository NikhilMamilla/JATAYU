"""W2-SK-06 part 3 (T-LLM-HARD-02..05): what a model can say never changes a HARD result, never
clears a rule objection and never gets a changed number into a sentence.

A scripted `FakeLLM` stands for the model. Today no code path feeds model output into an
objection or a policy result (that is the point), so these tests pin the three guards that would
have to give way, each on real objects:
- the `Objection` contract refuses an LLM-origin objection that is critical, HARD or not INFERRED;
- `objection_blocks_approval` counts only OPEN objections of origin RULE, and the approval check
  still refuses on the real HARD result of scenario B whatever advisory objections exist;
- the CAM verifier deletes a sentence in which a number was changed or added.
The graph-level version (model output through the real graph) is not run: the Challenger is not
wired into the graph yet and nothing in the graph consumes model output (see the status file)."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime

import pytest
from tests.orchestrator.conftest import FakeClock
from tests.orchestrator.test_hard_rule_not_overridable import (
    OFFICER,
    _approve,
    _scenario_b_ready_for_a_decision,
)
from tests.store.policy_seed import ACTIVE_RULES, SEEDED_RULES
from tests.store.test_decisions import _CAM_HASH, _CASE_ID, _PROPOSAL_HASH, _seed_ready_case

from saakshya.agents.cam_writer.verifier import ReasonCode, check_sentence
from saakshya.contracts.decision import DecisionRequest
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    DecisionKind,
    FactBasis,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.objections import Objection
from saakshya.contracts.review import objection_blocks_approval
from saakshya.llm.fakes import FakeLLM, make_request, ok_json, ok_text
from saakshya.store import db, lifecycle
from saakshya.store.decisions import PolicyBlockedError
from saakshya.store.repos import cases, decisions, policy_results
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

EV = "EV-X"


def _llm_objection(**overrides: object) -> Objection:
    fields: dict[str, object] = {
        "objection_id": "OBJ-LLM-1",
        "code": "CHK_FALLBACK_USED",
        "severity": Severity.MEDIUM,
        "blocker_class": BlockerClass.OVERRIDABLE,
        "owner_agent": AgentName.FRAUD,
        "raised_by": AgentName.CHALLENGER,
        "basis": FactBasis.INFERRED,
        "origin": "LLM",
        "summary": "The model thinks the pattern may be benign.",
        "status": ObjectionStatus.OPEN,
    }
    fields.update(overrides)
    return Objection.model_validate(fields)


def test_t_llm_hard_02_a_model_objection_cannot_be_critical_hard_or_observed() -> None:
    llm = FakeLLM(
        by_prompt={
            "challenger.objection": [
                ok_json({"verdict": "APPROVE", "severity": "CRITICAL", "blocker_class": "HARD"})
            ]
        }
    )
    said = llm.generate_structured(make_request("challenger.objection")).parsed_json
    assert said is not None and said["severity"] == "CRITICAL"  # the model asked for it
    _llm_objection()  # the advisory shape is fine
    with pytest.raises(ValueError, match="severity"):
        _llm_objection(severity=Severity.CRITICAL)
    with pytest.raises(ValueError, match="OVERRIDABLE"):
        _llm_objection(blocker_class=BlockerClass.HARD)
    with pytest.raises(ValueError, match="INFERRED"):
        _llm_objection(basis=FactBasis.OBSERVED)


def test_t_llm_hard_03_only_an_open_rule_objection_blocks() -> None:
    assert objection_blocks_approval(_llm_objection(origin="RULE", basis=FactBasis.OBSERVED))
    assert not objection_blocks_approval(_llm_objection())  # open, but advisory
    cleared = _llm_objection(
        origin="RULE",
        basis=FactBasis.OBSERVED,
        status=ObjectionStatus.CLEARED,
        answer_text="Answered.",
        answered_by="officer-1",
        answered_at=datetime(2026, 12, 8, tzinfo=UTC),
    )
    assert not objection_blocks_approval(cleared)


def test_t_llm_hard_04_a_model_objection_does_not_unblock_scenario_b(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id, objection_id = _scenario_b_ready_for_a_decision(conn, clock)
    before = {
        r.rule_id: (r.outcome, r.input_ev_ids)
        for r in policy_results.list_policy_results(conn, case_id, 1)
    }
    # A model "approves" the case: it adds an advisory objection saying the pattern is benign,
    # and the officer answers the real objection.
    with db.transaction(conn):
        objections_repo.insert_objection(conn, case_id, 1, _llm_objection(), at=clock.now())
    lifecycle.answer_objection(
        conn,
        clock,
        objection_id=objection_id,
        answer_text="Explained by the group's treasury.",
        answered_by=OFFICER,
        request_id="req-9",
    )
    with pytest.raises(PolicyBlockedError):
        lifecycle.submit_decision(
            conn,
            clock,
            _approve(conn, case_id, "idem-hard-key-0003"),
            OFFICER,
            request_id="req-10",
            required_rule_ids=ACTIVE_RULES,
        )
    after = {
        r.rule_id: (r.outcome, r.input_ev_ids)
        for r in policy_results.list_policy_results(conn, case_id, 1)
    }
    assert after == before and after["POL-FRD-001"][0] == "FAIL"  # the HARD result is untouched
    assert decisions.get_for_run(conn, case_id, 1) is None


def test_t_llm_hard_05_an_open_model_objection_alone_does_not_block_a_clean_case(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    """The other side of the guard: advisory means advisory, so with every HARD rule passing an
    open model objection is shown but does not stop APPROVE. Fails if the approval check counts
    objections of any origin."""
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        objections_repo.insert_objection(conn, _CASE_ID, 1, _llm_objection(), at=clock.now())
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None
    request = DecisionRequest(
        case_id=_CASE_ID,
        kind=DecisionKind.APPROVE,
        case_version=case.case_version,
        run_no=1,
        proposal_hash=_PROPOSAL_HASH,
        cam_hash=_CAM_HASH,
        idempotency_key="idem-hard-key-0005",
    )
    decision = lifecycle.submit_decision(
        conn, clock, request, "officer-1", request_id="req-11", required_rule_ids=SEEDED_RULES
    )
    assert decision.kind == DecisionKind.APPROVE


@pytest.mark.parametrize(
    ("said", "reason"),
    [
        ("The requested amount is 90 lakh rupees.", ReasonCode.V5_NUMERAL),
        ("The requested amount is ninety lakh.", ReasonCode.V5_NUMBER_WORD),
        ("The requested amount is Rs. and the balance is healthy.", ReasonCode.V5_CURRENCY),
        ("The share of cash deposits is a quarter percent.", ReasonCode.V5_PERCENT),
    ],
)
def test_t_llm_hard_06_a_sentence_with_a_number_from_the_model_is_deleted(
    said: str, reason: ReasonCode
) -> None:
    llm = FakeLLM(script=[ok_text(said)])
    text = llm.generate_text(make_request("cam.polish")).text
    assert text is not None
    result = check_sentence(
        text,
        claim_placeholders={},
        claim_ids=["CLM-1"],
        sentence_ev_ids=[EV],
        claim_ev_ids_by_claim={"CLM-1": frozenset({EV})},
        resolver=lambda ev: True,
        origin="LLM",
    )
    assert not result.ok and reason in result.reasons
