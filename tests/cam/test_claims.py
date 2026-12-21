"""T-CAM-120..: the CAM claim builders (W2-SK-05 part 1).

Scenarios A, B and C run through the real graph with the shipped SYNTHETIC policy; the claims are
built from what the real agents stored. Expected values come from the stored metrics and results
themselves (and from the formatters), not from pasted output. Nothing here calls a model."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import _bundle

from saakshya.agents.cam_writer.claims import (
    ClaimInputs,
    build_claims,
    percent_text,
    ratio_text,
)
from saakshya.contracts.cam import Claim
from saakshya.contracts.enums import FactBasis, MetricStatus
from saakshya.contracts.money import format_inr
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

SCENARIOS = {"A": "A_clean", "B": "B_circular", "C": "C_hidden_instruction"}


def _inputs_for(name: str) -> ClaimInputs:
    conn = connect_and_migrate(":memory:")
    clock = FakeClock()
    bundle, _label = _BUILDERS[SCENARIOS[name]](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=_bundle(),
    )
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    resolver = StoreEvidenceResolver(conn)
    return ClaimInputs(
        case_id=case_id,
        run_no=1,
        metrics=reader.metrics(),
        findings=reader.findings(),
        policy_results=reader.policy_results(),
        objections=reader.objections(),
        risk=reader.get_risk_assessment(case_id, 1),
        applications=reader.loan_applications(),
        proposals=reader.proposals(),
        resolves=lambda ev: resolver.exists(ev, case_id),
    )


@pytest.fixture(scope="module")
def runs() -> Iterator[dict[str, ClaimInputs]]:
    yield {name: _inputs_for(name) for name in SCENARIOS}


def _by_code(claims: tuple[Claim, ...], code: str) -> list[Claim]:
    return [c for c in claims if c.claim_code == code]


def _values(claim: Claim) -> dict[str, str]:
    return {k: v.value_text for k, v in claim.placeholders.items()}


def _metric_value(inp: ClaimInputs, code: str, kind: str) -> int | Decimal:
    m = next(m for m in inp.metrics if m.code == code and m.period.kind == kind)
    assert m.value is not None and not isinstance(m.value, bool)
    return m.value


def test_t_cam_120_scenario_a_every_claim_is_grounded_and_figures_are_code_formatted(
    runs: dict[str, ClaimInputs],
) -> None:
    inp = runs["A"]
    claims = build_claims(inp)
    (amount,) = _by_code(claims, "CLAIM_REQUESTED_AMOUNT")
    assert _values(amount) == {"AMOUNT": format_inr(200000000), "TENURE": "36"}
    (abb,) = _by_code(claims, "CLAIM_ABB")
    assert _values(abb) == {"ABB": format_inr(int(_metric_value(inp, "ABB", "RANGE")))}
    (turnover,) = _by_code(claims, "CLAIM_INFLOW_TREND")
    assert _values(turnover) == {
        "AVG_TURNOVER": format_inr(int(_metric_value(inp, "AVG_MONTHLY_TURNOVER", "RANGE")))
    }
    (cash,) = _by_code(claims, "CLAIM_CASH_SHARE")
    assert _values(cash) == {"CASH_SHARE": "0.00%"}  # stored as 0 BPS
    (bounces,) = _by_code(claims, "CLAIM_BOUNCES")
    assert _values(bounces) == {"BOUNCES": "0"}
    (dscr,) = _by_code(claims, "CLAIM_DSCR")
    assert _values(dscr) == {"DSCR": ratio_text(_metric_value(inp, "DSCR", "FY"))}
    (grade,) = _by_code(claims, "CLAIM_RISK_GRADE")
    assert _values(grade) == {"GRADE": "A"}
    for claim in claims:
        if claim.basis != FactBasis.MISSING:
            assert claim.ev_ids and all(inp.resolves(ev) for ev in claim.ev_ids)


def test_t_cam_121_a_and_c_state_the_three_low_possible_links_and_the_check_that_could_not_run(
    runs: dict[str, ClaimInputs],
) -> None:
    # Generator 0.7.0: three LOW POSSIBLE_SAME_PARTY findings on A and on C (T-FRA-23), so the memo
    # no longer says "no fraud signals"; each link is stated with its two credits as evidence.
    for name in ("A", "C"):
        inp = runs[name]
        claims = build_claims(inp)
        assert not _by_code(claims, "CLAIM_NO_FRAUD_SIGNALS")
        flags = _by_code(claims, "CLAIM_FRAUD_FLAG")
        assert sorted(_values(c)["CODE"] for c in flags) == ["POSSIBLE_SAME_PARTY"] * 3
        links = sorted(
            tuple(sorted(f.ev_ids)) for f in inp.findings if f.code == "POSSIBLE_SAME_PARTY"
        )
        assert sorted(c.ev_ids for c in flags) == links
        assert all(_values(c)["TXN_COUNT"] == "2" for c in flags)
        missing = {_values(c)["WHAT"] for c in _by_code(claims, "CLAIM_MISSING_EVIDENCE")}
        assert "MULTIHOP_NOT_ASSESSABLE" in missing  # a limit of the checks, stated


def test_t_cam_122_scenario_b_states_the_cycle_and_never_says_no_signals(
    runs: dict[str, ClaimInputs],
) -> None:
    inp = runs["B"]
    claims = build_claims(inp)
    assert not _by_code(claims, "CLAIM_NO_FRAUD_SIGNALS")
    flags = {_values(c)["CODE"]: c for c in _by_code(claims, "CLAIM_FRAUD_FLAG")}
    cycle = next(f for f in inp.findings if f.code == "CIRCULAR_TRADING")
    assert flags["CIRCULAR_TRADING"].ev_ids == tuple(sorted(cycle.ev_ids))
    assert _values(flags["CIRCULAR_TRADING"])["TXN_COUNT"] == str(len(cycle.ev_ids))
    assert flags["CIRCULAR_TRADING"].basis == FactBasis.RISK_INDICATOR


def test_t_cam_123_what_does_not_exist_is_stated_as_missing_not_invented(
    runs: dict[str, ClaimInputs],
) -> None:
    claims_b = build_claims(runs["B"])
    # B carries a loan application (same request as A), a risk grade and, since step 8, a proposal:
    # all are stated. What is not there is stated as missing: checked below by taking the proposal away.
    amount_b = _by_code(claims_b, "CLAIM_REQUESTED_AMOUNT")
    assert len(amount_b) == 1 and amount_b[0].ev_ids
    assert _values(amount_b[0])["TENURE"] == "36"
    grade_b = _by_code(claims_b, "CLAIM_RISK_GRADE")
    assert len(grade_b) == 1 and grade_b[0].ev_ids
    missing_b = {_values(c)["WHAT"] for c in _by_code(claims_b, "CLAIM_MISSING_EVIDENCE")}
    assert not {"the requested amount", "the risk grade", "the proposed structure"} & missing_b
    for name in ("A", "B", "C"):  # the real Structuring wrote one proposal per scenario
        claims = build_claims(runs[name])
        assert len(_by_code(claims, "CLAIM_PROPOSAL")) == 1
    # with the proposal taken away the structure is stated as missing, never invented
    bare = build_claims(replace(runs["B"], proposals=()))
    assert not _by_code(bare, "CLAIM_PROPOSAL")
    assert not _by_code(bare, "CLAIM_BINDING_CONSTRAINT")
    assert "the proposed structure" in {
        _values(c)["WHAT"] for c in _by_code(bare, "CLAIM_MISSING_EVIDENCE")
    }
    for claim in claims_b:
        if claim.claim_code == "CLAIM_MISSING_EVIDENCE":
            assert claim.basis == FactBasis.MISSING and not claim.ev_ids


def test_t_cam_124_an_unresolvable_evidence_id_gives_missing_never_a_figure(
    runs: dict[str, ClaimInputs],
) -> None:
    inp = replace(runs["A"], resolves=lambda ev: False)
    claims = build_claims(inp)
    assert all(c.basis == FactBasis.MISSING or not c.ev_ids for c in claims)
    for code in ("CLAIM_ABB", "CLAIM_INFLOW_TREND", "CLAIM_CASH_SHARE", "CLAIM_DSCR"):
        assert not _by_code(claims, code)
    assert not _by_code(claims, "CLAIM_REQUESTED_AMOUNT")
    assert not _by_code(claims, "CLAIM_NO_FRAUD_SIGNALS")


def test_t_cam_125_an_inconclusive_metric_is_not_stated(runs: dict[str, ClaimInputs]) -> None:
    inp = runs["A"]
    metrics = [
        m.model_copy(update={"value": None, "status": MetricStatus.INCONCLUSIVE})
        if m.code == "ABB"
        else m
        for m in inp.metrics
    ]
    claims = build_claims(replace(inp, metrics=metrics))
    assert not _by_code(claims, "CLAIM_ABB")
    assert "the average bank balance" in {
        _values(c)["WHAT"] for c in _by_code(claims, "CLAIM_MISSING_EVIDENCE")
    }


@pytest.mark.parametrize(
    ("bps", "text"),
    [(0, "0.00%"), (5, "0.05%"), (2500, "25.00%"), (4001, "40.01%"), (10000, "100.00%")],
)
def test_t_cam_126_basis_points_become_a_percent_exactly(bps: int, text: str) -> None:
    assert percent_text(bps) == text


def test_t_cam_127_ratio_text_rounds_half_up_without_a_float() -> None:
    assert ratio_text(Decimal("3.3333")) == "3.33"
    assert ratio_text(Decimal("1.005")) == "1.01"  # an exact tie goes up, not to even
    assert ratio_text(3) == "3.00"


def test_t_cam_128_same_facts_give_the_same_claims_and_ids(runs: dict[str, ClaimInputs]) -> None:
    inp = runs["B"]
    first, second = build_claims(inp), build_claims(inp)
    assert first == second
    assert len({c.claim_id for c in first}) == len(first)  # ids are unique within a CAM
    changed = [m.model_copy(update={"value": 1}) if m.code == "ABB" else m for m in inp.metrics]
    assert {c.claim_id for c in build_claims(replace(inp, metrics=changed))} != {
        c.claim_id for c in first
    }


def test_t_cam_129_policy_claims_cover_every_failed_and_unknown_rule(
    runs: dict[str, ClaimInputs],
) -> None:
    inp = runs["B"]
    claims = build_claims(inp)
    failed = {r.rule_id for r in inp.policy_results if r.outcome == "FAIL"}
    stated = {_values(c)["RULE"] for c in _by_code(claims, "CLAIM_POLICY_FAIL")}
    assert stated == failed and "POL-FRD-001" in stated
    unknown = {r.rule_id for r in inp.policy_results if r.outcome == "UNKNOWN"}
    missing = {_values(c)["WHAT"] for c in _by_code(claims, "CLAIM_MISSING_EVIDENCE")}
    assert {f"the input of rule {rule}" for rule in unknown} <= missing


def test_t_cam_129b_objections_of_one_code_are_one_claim(runs: dict[str, ClaimInputs]) -> None:
    for name in ("A", "B", "C"):
        inp = runs[name]
        claims = build_claims(inp)
        open_codes = sorted({o.code for o in inp.objections if o.status.value == "OPEN"})
        stated = sorted(_values(c)["CODE"] for c in _by_code(claims, "CLAIM_OBJECTION_OPEN"))
        assert stated == open_codes  # each open code once
    inp = runs["B"]
    missing_months = [o for o in inp.objections if o.code == "CHK_MISSING_MONTHS"]
    assert len(missing_months) > 1  # B really has several; they became one sentence
