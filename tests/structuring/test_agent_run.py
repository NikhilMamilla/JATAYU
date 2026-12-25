"""T-STR-30..: the Structuring agent run (Row 4, step 7), against the real in-memory store with
synthetic scenario A and a hand-made planner from `fake_planner.py`.

What is pinned here, and where it comes from:
- the agent builds `PlanInputs` from the case (loan application, `CFADS_ANNUAL` and
  `DEBT_SERVICE_ANNUAL` metrics, the risk grade) and from the policy bundle (pricing, structuring
  limits, the POL-AMT-001 and POL-DSCR-001 thresholds), and calls the planner only through the
  `Planner` port;
- every money number in the stored proposal is the planner's, unchanged (the agent does no money
  maths of its own);
- `DSCR_PROFORMA` is computed by the step 5 helper for the chosen scenario and stored as a metric;
  `sanctionable` is the step 6 answer (same engine as the Policy agent);
- no structure gives the NONE_FEASIBLE proposal (amount 0, EMI 0, not sanctionable) and status
  INCONCLUSIVE with the planner's reason codes in `missing`;
- the run never raises: a missing loan application, a planner that raises and a planner that
  returns a plan the mapping refuses all give INCONCLUSIVE;
- the planner is a required argument; the graph still runs the registry's stub until step 8 wires the
  real planner.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from decimal import Decimal
from typing import Any, cast

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.policy_builders import SHIPPED_POLICY
from tests.policy.test_risk_grade_fact import _assessment
from tests.structuring.fake_planner import FakePlanner

from saakshya.agents.structuring import agent as structuring_agent
from saakshya.agents.structuring.planner_port import Plan, PlannedScenario
from saakshya.contracts.agent_io import AgentContext, AgentInput, Budget
from saakshya.contracts.enums import AgentName, AgentStatus, MetricStatus
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.contracts.risk import RiskGrade
from saakshya.kernel.finance.registry import KernelFormulaPort
from saakshya.kernel.policy import PolicyBundle, load_policy_from_text
from saakshya.kernel.policy.contract_adapter import KernelPolicyEngine
from saakshya.store import db
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import metrics
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

RUN_NO = 1
STRONG_CFADS = 600_000_000  # far above any DSCR need for the amounts used here
WEAK_CFADS = 30_000_000  # far below 1.25 for the same amounts
CHOSEN_AMOUNT = 200_000_000
CHOSEN_EMI = 6_930_000


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


class _NoLLM:
    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the Structuring agent used ctx.llm.{name}")


def _bundle() -> PolicyBundle:
    return load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))


def _threshold(bundle: PolicyBundle, rule_id: str) -> object:
    return next(r.threshold for r in bundle.rules if r.rule_id == rule_id)


def _setup(
    conn: sqlite3.Connection,
    *,
    cfads: int | None = STRONG_CFADS,
    debt_service: int | None = 0,
    grade: RiskGrade | None = RiskGrade.C,
) -> tuple[AgentContext, AgentInput]:
    clock = FakeClock()
    bundle, _label = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    ev = bundle.bank_statements[0].transactions[0].ev_id
    period = Period(kind="FY", start="2025-04-01", end="2026-03-31", label="FY2025-26")
    for code, value in (("CFADS_ANNUAL", cfads), ("DEBT_SERVICE_ANNUAL", debt_service)):
        if value is None:
            continue
        metric = Metric(
            metric_id=f"METRIC-STR-{code}",
            code=code,
            value=value,
            unit="PAISE",
            formula_id="DSCR",
            formula_version=1,
            input_ev_ids=(ev,),
            period=period,
            status=MetricStatus.OK,
            agent=AgentName.CASH_FLOW,
            run_no=RUN_NO,
        )
        with db.transaction(conn):
            metrics.insert_metric(conn, case_id, metric, at=clock.now())
    resolver = StoreEvidenceResolver(conn)
    if grade is not None:
        StoreAgentWriter(
            conn, clock, resolver, case_id=case_id, run_no=RUN_NO, agent=AgentName.CREDIT_RISK
        ).write_risk_assessment(_assessment(case_id, ev, grade))
    budget = Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60)
    ctx = AgentContext(
        case=StoreCaseReader(conn, case_id=case_id, run_no=RUN_NO),
        out=StoreAgentWriter(
            conn, clock, resolver, case_id=case_id, run_no=RUN_NO, agent=AgentName.STRUCTURING
        ),
        clock=clock,
        budget=budget,
        llm=cast(Any, _NoLLM()),
        resolver=resolver,
        formulas=KernelFormulaPort(),
        policy=KernelPolicyEngine(_bundle()),
    )
    inp = AgentInput(
        case_id=case_id,
        run_id="RUN-STR-0001",
        run_no=RUN_NO,
        agent=AgentName.STRUCTURING,
        correlation_id="corr-str-1",
        policy_hash=_bundle().policy_hash,
        budget=budget,
        attempt=1,
    )
    return ctx, inp


def _chosen_plan() -> Plan:
    requested = PlannedScenario("REQUESTED", CHOSEN_AMOUNT, 36, CHOSEN_EMI, 1500, "REQUESTED")
    recommended = PlannedScenario("RECOMMENDED", CHOSEN_AMOUNT, 36, CHOSEN_EMI, 1500, "REQUESTED")
    return Plan(chosen=recommended, scenarios=(requested, recommended), reasons=())


def _no_structure_plan(reason: str = "CAPACITY_NOT_POSITIVE") -> Plan:
    requested = PlannedScenario("REQUESTED", CHOSEN_AMOUNT, 36, 0, 1500, "DSCR_CAPACITY")
    return Plan(chosen=None, scenarios=(requested,), reasons=(reason,))


def _run(ctx: AgentContext, inp: AgentInput, planner: Any) -> Any:
    return structuring_agent.make_run(_bundle(), planner=planner)(ctx, inp)


def _the_proforma(ctx: AgentContext) -> Metric:
    (found,) = [m for m in ctx.case.metrics() if m.code == "DSCR_PROFORMA"]
    return found


# ---------------------------------------------------------------- the chosen structure


def test_t_str_30_a_chosen_plan_becomes_one_proposal_with_the_planners_numbers(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _setup(conn)
    out = _run(ctx, inp, FakePlanner(_chosen_plan()))
    assert out.status is AgentStatus.OK
    assert out.agent is AgentName.STRUCTURING and out.errors == () and out.llm_calls == ()
    assert out.missing == ()
    (proposal,) = ctx.case.proposals()
    assert (proposal.amount_paise, proposal.tenure_months) == (CHOSEN_AMOUNT, 36)
    assert (proposal.emi_paise, proposal.rate_bps) == (CHOSEN_EMI, 1500)  # the planner's, unchanged
    assert proposal.binding_constraint == "REQUESTED"
    assert [s.label for s in proposal.scenarios] == ["REQUESTED", "RECOMMENDED"]


def test_t_str_31_sanctionable_follows_the_pro_forma_dscr_through_the_policy_engine(
    conn: sqlite3.Connection,
) -> None:
    strong_ctx, strong_inp = _setup(conn)
    _run(strong_ctx, strong_inp, FakePlanner(_chosen_plan()))
    assert _the_proforma(strong_ctx).status is MetricStatus.OK
    assert _the_proforma(strong_ctx).value >= Decimal("1.25")  # type: ignore[operator]
    assert strong_ctx.case.proposals()[0].sanctionable is True

    weak_conn = connect_and_migrate(":memory:")
    try:
        weak_ctx, weak_inp = _setup(weak_conn, cfads=WEAK_CFADS)
        out = _run(weak_ctx, weak_inp, FakePlanner(_chosen_plan()))
        assert out.status is AgentStatus.OK  # a proposal exists; it just is not sanctionable
        assert _the_proforma(weak_ctx).value < Decimal("1.25")  # type: ignore[operator]
        assert weak_ctx.case.proposals()[0].sanctionable is False
    finally:
        weak_conn.close()


def test_t_str_32_the_pro_forma_metric_cites_evidence_and_is_stored_for_the_policy_agent(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _setup(conn)
    _run(ctx, inp, FakePlanner(_chosen_plan()))
    metric = _the_proforma(ctx)
    assert metric.agent is AgentName.STRUCTURING and metric.unit == "RATIO"
    assert metric.formula_id == "DSCR_PROFORMA"
    assert metric.input_ev_ids  # Policy cites these for POL-DSCR-001
    # the Policy agent reads exactly this metric (case_facts.build_proposal_facts)
    from saakshya.agents.policy.case_facts import build_proposal_facts

    facts, ev = build_proposal_facts(ctx.case)
    assert facts["DSCR_PROFORMA"] == metric.value
    assert facts["PROPOSED_AMOUNT"] == CHOSEN_AMOUNT
    assert ev["DSCR_PROFORMA"] == tuple(metric.input_ev_ids)


def test_t_str_33_the_inputs_given_to_the_planner_come_from_the_case_and_the_bundle(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _setup(conn, debt_service=1_234_000)
    planner = FakePlanner(_chosen_plan())
    _run(ctx, inp, planner)
    (seen,) = planner.seen
    application = ctx.case.loan_applications()[0]
    bundle = _bundle()
    assert seen.requested_amount_paise == application.requested_amount_paise
    assert seen.requested_tenure_months == application.tenure_months
    assert (seen.cfads_annual_paise, seen.existing_debt_service_annual_paise) == (
        STRONG_CFADS,
        1_234_000,
    )
    assert seen.grade is RiskGrade.C
    assert dict(seen.pricing_bps) == dict(bundle.pricing)
    limits = bundle.structuring
    assert seen.min_ticket_paise == limits.min_ticket_paise
    assert seen.rounding_unit_paise == limits.rounding_unit_paise
    assert seen.max_scenarios == limits.max_scenarios
    assert seen.tenure_options_months == limits.tenure_options_months
    assert seen.policy_max_amount_paise == _threshold(bundle, "POL-AMT-001")  # never copied here
    assert seen.min_dscr == Decimal(str(_threshold(bundle, "POL-DSCR-001")))


def test_t_str_34_missing_inputs_reach_the_planner_as_none_not_as_a_guess(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _setup(conn, cfads=None, debt_service=None, grade=None)
    planner = FakePlanner(_no_structure_plan("RISK_INCONCLUSIVE"))
    _run(ctx, inp, planner)
    (seen,) = planner.seen
    assert seen.cfads_annual_paise is None
    assert seen.existing_debt_service_annual_paise is None
    assert seen.grade is None


# --------------------------------------------------------------------- no structure


def test_t_str_35_no_structure_is_a_none_feasible_proposal_and_inconclusive_with_the_reasons(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _setup(conn)
    out = _run(ctx, inp, FakePlanner(_no_structure_plan("CAPACITY_NOT_POSITIVE")))
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("CAPACITY_NOT_POSITIVE",)
    (proposal,) = ctx.case.proposals()
    assert proposal.binding_constraint == "NONE_FEASIBLE"
    assert (proposal.amount_paise, proposal.emi_paise, proposal.sanctionable) == (0, 0, False)
    assert [s.label for s in proposal.scenarios] == ["REQUESTED"]
    assert not [m for m in ctx.case.metrics() if m.code == "DSCR_PROFORMA"]  # nothing to measure


# ------------------------------------------------------------------ never raises


def test_t_str_36_a_missing_loan_application_is_inconclusive_and_the_planner_is_not_called(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _setup(conn)
    empty = cast(Any, ctx.case)
    original = empty.loan_applications
    empty.loan_applications = lambda: ()
    try:
        planner = FakePlanner(_chosen_plan())
        out = _run(ctx, inp, planner)
    finally:
        empty.loan_applications = original
    assert out.status is AgentStatus.INCONCLUSIVE and out.missing
    assert planner.seen == []
    assert ctx.case.proposals() == ()


def test_t_str_37_a_planner_that_raises_is_inconclusive_with_one_error_and_no_proposal(
    conn: sqlite3.Connection,
) -> None:
    class Broken:
        def __call__(self, inputs: object, formulas: object) -> Plan:
            raise RuntimeError("the planner failed")

    ctx, inp = _setup(conn)
    out = _run(ctx, inp, Broken())
    assert out.status is AgentStatus.INCONCLUSIVE
    assert len(out.errors) == 1 and out.errors[0].code
    assert ctx.case.proposals() == ()


def test_t_str_38_a_plan_the_mapping_refuses_is_inconclusive_not_an_exception(
    conn: sqlite3.Connection,
) -> None:
    # a chosen scenario that also has reasons: `proposal_from_plan` raises ValueError
    bad = Plan(chosen=_chosen_plan().chosen, scenarios=_chosen_plan().scenarios, reasons=("X",))
    ctx, inp = _setup(conn)
    out = _run(ctx, inp, FakePlanner(bad))
    assert out.status is AgentStatus.INCONCLUSIVE
    assert ctx.case.proposals() == ()


def test_t_str_39_the_agent_never_reads_the_llm_and_is_deterministic(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _setup(conn)
    first = _run(ctx, inp, FakePlanner(_chosen_plan()))  # `_NoLLM` raises on any use
    second = _run(ctx, inp, FakePlanner(_chosen_plan()))  # same proposal id and hash: no change
    assert first.status is second.status is AgentStatus.OK
    assert len(ctx.case.proposals()) == 1


# ------------------------------------------------------------------ the planner is required


def test_t_str_40_the_planner_is_a_required_argument() -> None:
    with pytest.raises(TypeError):
        structuring_agent.make_run(_bundle())  # type: ignore[call-arg]


def test_t_str_41_a_proposal_write_that_raises_is_inconclusive_and_the_pro_forma_stays(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each store write is its own transaction (agent_writer.py), so the DSCR_PROFORMA metric written
    before the proposal survives a failing proposal write. The agent does not raise: the run goes on,
    INCONCLUSIVE, with no proposal in the store, so nothing exists that an officer could approve."""
    ctx, inp = _setup(conn)

    def boom(_proposal: object) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(ctx.out, "write_proposal", boom)
    out = _run(ctx, inp, FakePlanner(_chosen_plan()))
    assert out.status is AgentStatus.INCONCLUSIVE
    assert len(out.errors) == 1 and out.errors[0].code == "STRUCTURING_FAILED"
    assert _the_proforma(ctx).status is MetricStatus.OK  # the metric stays
    assert ctx.case.proposals() == ()


# ------------------------------------------------------------- the Challenger's stress question


def _ask(inp: AgentInput) -> AgentInput:
    return inp.model_copy(update={"inputs_ref": {"challenge_message_id": "MSG-Q"}})


def test_t_str_60_without_a_question_there_is_no_answer(conn: sqlite3.Connection) -> None:
    ctx, inp = _setup(conn)
    assert _run(ctx, inp, FakePlanner(_chosen_plan())).messages == ()


def test_t_str_61_the_answer_says_that_the_cover_still_holds(conn: sqlite3.Connection) -> None:
    """120,000,000 of cash less 10% is 108,000,000; the instalments are 12 x 6,930,xxx: 1.29."""
    ctx, inp = _setup(conn, cfads=120_000_000)
    (answer,) = _run(ctx, _ask(inp), FakePlanner(_chosen_plan())).messages
    assert "₹10,80,000.00" in answer.text and "₹12,00,000.00" in answer.text
    assert "1.29" in answer.text and "1.25" in answer.text and "still holds" in answer.text


@pytest.mark.parametrize("missing", ["cfads", "debt_service"])
def test_t_str_62_a_figure_that_cannot_be_worked_out_is_said_and_never_guessed(
    conn: sqlite3.Connection, missing: str
) -> None:
    ctx, inp = _setup(conn, **{missing: None})  # type: ignore[arg-type]
    out = _run(ctx, _ask(inp), FakePlanner(_chosen_plan()))
    (answer,) = out.messages
    assert "could not be worked out" in answer.text
    assert not any(ch.isdigit() for ch in answer.text.replace("10%", ""))
    assert out.errors == ()


def test_t_str_63_a_planner_that_raises_still_leaves_an_honest_answer(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp = _setup(conn)

    def broken(*args: Any) -> Plan:
        raise RuntimeError("SECRET TEXT")

    out = _run(ctx, _ask(inp), broken)
    assert out.status is AgentStatus.INCONCLUSIVE
    assert "could not be worked out" in out.messages[0].text


def test_t_str_64_asking_twice_stores_one_answer(conn: sqlite3.Connection) -> None:
    ctx, inp = _setup(conn)
    first = _run(ctx, _ask(inp), FakePlanner(_chosen_plan())).messages
    assert _run(ctx, _ask(inp), FakePlanner(_chosen_plan())).messages == first
    assert conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 1
