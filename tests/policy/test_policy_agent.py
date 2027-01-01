"""T-PAG-01..: the Policy agent against the real store (in-memory SQLite), with synthetic
scenario A. Expected outcomes are worked out by hand from the shipped SYNTHETIC policy v1 and the
scenario's own data:
- business commenced 2015-06-01; the fake clock says 2026-12-02 -> 11 years 6 months = 138 months
  (rule POL-VIN-001 needs >= 24: PASS);
- bureau score 760 (POL-BUR-001 needs >= 650: PASS); bureau report dated 2026-11-20 (generator
  0.5.0; it was 2026-01-15, 321 days old, so the demo showed a stale-bureau warning on A and C)
  -> 12 days old on the fake clock's day (POL-BUR-002 needs <= 90: PASS, a SOFT rule; the stale
  case, FAIL, is pinned by T-PAG-17b with a later clock);
- nothing has computed metrics yet, so bounce, KYC and Udyam are unknown and block (HARD); the sector
  is read from the Udyam NIC code (generator 0.6.0: 10611 maps to MANUFACTURING) and passes;
- no risk assessment exists, so POL-RSK-001 (HARD, must be true) fails.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from typing import Any, cast

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.policy_builders import SHIPPED_POLICY

from saakshya.agents.policy import agent as policy_agent
from saakshya.contracts.agent_io import AgentContext, AgentInput, Budget
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    ExtractionSource,
    FactBasis,
    MetricStatus,
)
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.kernel.finance.registry import KernelFormulaPort
from saakshya.kernel.policy import PolicyBundle, load_policy_from_text
from saakshya.kernel.policy.contract_adapter import KernelPolicyEngine
from saakshya.kernel.policy.schema import Outcome, PolicyRule, PolicyStage, ReasonCode
from saakshya.kernel.policy.schema import PolicyResult as KernelResult
from saakshya.store import db
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import evidence as evidence_repo
from saakshya.store.repos import metrics, policy_results
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

RUN_NO = 1


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


class _NoLLM:
    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the Policy agent used ctx.llm.{name}")


def _bundle() -> PolicyBundle:
    return load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))


def _setup(conn: sqlite3.Connection, clock: FakeClock) -> tuple[AgentContext, AgentInput, Any]:
    bundle, _label = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    resolver = StoreEvidenceResolver(conn)
    ctx = AgentContext(
        case=StoreCaseReader(conn, case_id=case_id, run_no=RUN_NO),
        out=StoreAgentWriter(
            conn, clock, resolver, case_id=case_id, run_no=RUN_NO, agent=AgentName.POLICY
        ),
        clock=clock,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        llm=cast(Any, _NoLLM()),
        resolver=resolver,
        formulas=KernelFormulaPort(),
        policy=KernelPolicyEngine(_bundle()),
    )
    inp = AgentInput(
        case_id=case_id,
        run_id="RUN-PAG-0001",
        run_no=RUN_NO,
        agent=AgentName.POLICY,
        correlation_id="corr-pag-1",
        policy_hash=_bundle().policy_hash,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=60),
        attempt=1,
    )
    return ctx, inp, bundle


def _stored(conn: sqlite3.Connection, case_id: str) -> dict[str, tuple[str, str]]:
    rows = policy_results.list_policy_results(conn, case_id, RUN_NO)
    return {r.rule_id: (r.outcome, r.value_shown) for r in rows}


def test_t_pag_01_scenario_a_pre_structuring_results(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, _ = _setup(conn, clock)
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert out.status is AgentStatus.OK
    assert out.agent is AgentName.POLICY and out.errors == () and out.llm_calls == ()
    assert out.missing == ("PROPOSAL_STAGE_RULES",)
    stored = _stored(conn, inp.case_id)
    assert len(stored) == 12  # 15 rules minus the 3 PROPOSAL-stage rules
    assert stored["POL-VIN-001"] == ("PASS", "138")
    assert stored["POL-BUR-001"] == ("PASS", "760")
    assert stored["POL-BUR-002"] == ("PASS", "12")  # 2026-11-20 to 2026-12-02
    assert stored["POL-RSK-001"] == ("FAIL", "false")
    for rule in ("POL-BNC-001", "POL-KYC-001", "POL-UDY-001"):
        assert stored[rule][0] == "UNKNOWN", rule  # HARD unknown: blocks, never passes
    for rule in ("POL-AMT-001", "POL-TEN-001", "POL-DSCR-001"):
        assert rule not in stored  # PROPOSAL stage: not judged before Structuring


def test_t_pag_02_metrics_make_hard_rules_pass(conn: sqlite3.Connection, clock: FakeClock) -> None:
    ctx, inp, bundle = _setup(conn, clock)
    ev = bundle.bank_statements[0].transactions[0].ev_id
    period = Period(kind="MONTH", start="2026-04-01", end="2026-04-30", label="2026-04")

    def metric(code: str, value: int, unit: str, mid: str) -> Metric:
        return Metric(
            metric_id=mid,
            code=code,
            value=value,
            unit=unit,  # type: ignore[arg-type]
            formula_id="test.formula",
            formula_version=1,
            input_ev_ids=(ev,),
            period=period,
            status=MetricStatus.OK,
            agent=AgentName.CASH_FLOW,
            run_no=RUN_NO,
        )

    with db.transaction(conn):
        for mid, code, value, unit in (
            ("METRIC-PAG-1", "BOUNCE_COUNT", 2, "COUNT"),
            ("METRIC-PAG-2", "KYC_MATCH", 1, "BOOL"),
            ("METRIC-PAG-3", "UDYAM_VALID", 1, "BOOL"),
        ):
            metrics.insert_metric(conn, inp.case_id, metric(code, value, unit, mid), at=clock.now())
    policy_agent.make_run(_bundle())(ctx, inp)
    stored = _stored(conn, inp.case_id)
    assert stored["POL-BNC-001"] == ("PASS", "2")
    assert stored["POL-KYC-001"] == ("PASS", "true")
    assert stored["POL-UDY-001"] == ("PASS", "true")
    assert stored["POL-SEC-001"][0] == "PASS"  # the Udyam NIC code is read (W3-NK-03)


def test_t_pag_03_ambiguous_metric_is_not_a_fact(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, bundle = _setup(conn, clock)
    ev = bundle.bank_statements[0].transactions[0].ev_id
    with db.transaction(conn):
        for i, (label, last_day) in enumerate((("2026-03", 31), ("2026-04", 30))):
            period = Period(
                kind="MONTH", start=f"{label}-01", end=f"{label}-{last_day}", label=label
            )
            metrics.insert_metric(
                conn,
                inp.case_id,
                Metric(
                    metric_id=f"METRIC-PAG-B{i}",
                    code="BOUNCE_COUNT",
                    value=0,
                    unit="COUNT",
                    formula_id="test.formula",
                    formula_version=1,
                    input_ev_ids=(ev,),
                    period=period,
                    status=MetricStatus.OK,
                    agent=AgentName.CASH_FLOW,
                    run_no=RUN_NO,
                ),
                at=clock.now(),
            )
    policy_agent.make_run(_bundle())(ctx, inp)
    assert _stored(conn, inp.case_id)["POL-BNC-001"][0] == "UNKNOWN"  # two periods: ambiguous


def test_t_pag_04_wrong_policy_hash_fails_closed_and_writes_nothing(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, _ = _setup(conn, clock)
    wrong = inp.model_copy(update={"policy_hash": "c" * 64})
    out = policy_agent.make_run(_bundle())(ctx, wrong)
    assert out.status is AgentStatus.FAILED
    assert out.errors[0].code == "POLICY_HASH_MISMATCH" and not out.errors[0].retryable
    assert _stored(conn, inp.case_id) == {}


def test_t_pag_05_store_failure_is_failed_not_raised(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, _ = _setup(conn, clock)
    conn.close()  # every store call now raises
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert out.status is AgentStatus.FAILED
    assert out.errors[0].code == "POLICY_INTERNAL" and out.errors[0].retryable
    assert out.errors[0].message == "ProgrammingError"  # class name only, no values


def test_t_pag_06_rerun_is_idempotent(conn: sqlite3.Connection, clock: FakeClock) -> None:
    ctx, inp, _ = _setup(conn, clock)
    run = policy_agent.make_run(_bundle())
    run(ctx, inp)
    first = _stored(conn, inp.case_id)
    run(ctx, inp)
    assert _stored(conn, inp.case_id) == first


def test_t_pag_07_default_run_is_an_honest_stub(conn: sqlite3.Connection, clock: FakeClock) -> None:
    ctx, inp, _ = _setup(conn, clock)
    out = policy_agent.run(ctx, inp)
    assert policy_agent.IS_STUB is True
    assert out.status is AgentStatus.INCONCLUSIVE
    assert out.missing == ("POLICY_BUNDLE_NOT_WIRED",)
    assert _stored(conn, inp.case_id) == {}


# ---- a rule that points at more than 60 payments (Sathwik's case H4: a shop with ~800 small credits)

_BNC_FAIL_COUNT = 4  # POL-BNC-001 allows at most 3
_MANY = 798


def _many_t_ids(conn: sqlite3.Connection, case_id: str, bundle: Any, n: int) -> tuple[str, ...]:
    """`n` different kind-T evidence rows of the case, stored for real (the writer checks them)."""
    doc = bundle.documents[0]
    ids: list[str] = []
    with db.transaction(conn):
        for k in range(n):
            ev_id = make_ev_id(doc.sha256, "T", 101 + k // 999, 1 + k % 999)
            evidence_repo.insert_evidence(
                conn,
                Evidence(
                    ev_id=ev_id,
                    case_id=case_id,
                    doc_id=doc.doc_id,
                    page=101 + k // 999,  # past the seeded pages: an id is saved once
                    row=1 + k % 999,
                    kind="T",
                    extraction_source=ExtractionSource.PDF_TEXT,
                    text_excerpt="UPI CR",
                    created_run_no=RUN_NO,
                ),
            )
            ids.append(ev_id)
    return tuple(ids)


def test_t_pag_20_a_failed_rule_with_798_transactions_finishes_with_a_finding_of_60(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    ctx, inp, bundle = _setup(conn, clock)
    ids = _many_t_ids(conn, inp.case_id, bundle, _MANY)
    period = Period(
        kind="RANGE", start="2026-01-01", end="2026-06-30", label="2026-01-01..2026-06-30"
    )
    metric = Metric(
        metric_id="METRIC-PAG-20",
        code="BOUNCE_COUNT",
        value=_BNC_FAIL_COUNT,
        unit="COUNT",
        formula_id="test.formula",
        formula_version=1,
        input_ev_ids=ids,
        period=period,
        status=MetricStatus.OK,
        agent=AgentName.CASH_FLOW,
        run_no=RUN_NO,
    )
    with db.transaction(conn):
        metrics.insert_metric(conn, inp.case_id, metric, at=clock.now())
    out = policy_agent.make_run(_bundle())(ctx, inp)
    assert out.status is AgentStatus.OK and out.errors == ()
    (finding,) = [f for f in out.findings if f.finding_id == _bnc_finding_id(inp)]
    assert finding.code == "POLICY_HARD_FAIL" and finding.basis is FactBasis.CONTRADICTION
    assert len(finding.ev_ids) == 60 and set(finding.ev_ids) <= set(ids)
    stored = next(
        r
        for r in policy_results.list_policy_results(conn, inp.case_id, RUN_NO)
        if r.rule_id == "POL-BNC-001"
    )
    assert len(stored.input_ev_ids) == _MANY  # the stored result keeps every id


def _bnc_finding_id(inp: AgentInput) -> str:
    return policy_agent._finding_id(inp.case_id, inp.run_no, "RULE|POL-BNC-001")


def _failed_bnc(ev_ids: tuple[str, ...]) -> tuple[KernelResult, PolicyRule]:
    rule = next(r for r in _bundle().rules if r.rule_id == "POL-BNC-001")
    result = KernelResult(
        rule_id=rule.rule_id,
        kind=rule.kind,
        stage=PolicyStage.PRE_STRUCTURING,
        outcome=Outcome.FAIL,
        reason_code=ReasonCode.FAIL_THRESHOLD,
        observed_value_text="4",
        threshold_text="LTE 3",
        clause_ref=rule.clause_ref,
        input_ev_ids=ev_ids,
    )
    return result, rule


_DOC = "a" * 64


def _ids(kind: str, n: int, first: int = 1) -> tuple[str, ...]:
    return tuple(make_ev_id(_DOC, kind, first + k, 0 if kind == "P" else 1) for k in range(n))


def test_t_pag_21_a_transaction_id_listed_last_is_still_in_the_finding_of_60() -> None:
    pages = _ids("P", 100)  # 100 ids of another kind first
    (last,) = _ids("T", 1, first=500)
    result, rule = _failed_bnc((*pages, last))
    finding = policy_agent._policy_finding(result, rule, "CASE-1", 1)
    assert finding is not None
    assert len(finding.ev_ids) == 60 and last in finding.ev_ids
    assert finding.basis is FactBasis.CONTRADICTION
    assert finding.ev_ids == (*pages[:59], last)  # the order of the input is kept


def test_t_pag_22_the_same_input_gives_the_same_finding() -> None:
    ids = (*_ids("P", 100), *_ids("T", 300, first=100), *_ids("T", 40, first=100))  # with doubles
    result, rule = _failed_bnc(ids)
    one = policy_agent._policy_finding(result, rule, "CASE-1", 1)
    two = policy_agent._policy_finding(result, rule, "CASE-1", 1)
    assert one is not None and one == two
    assert len(one.ev_ids) == 60 and len(set(one.ev_ids)) == 60  # no doubles


def test_t_pag_23_sixty_ids_or_fewer_are_in_the_finding_exactly_as_given() -> None:
    for n in (1, 59, 60):
        ids = _ids("T", n)
        result, rule = _failed_bnc(ids)
        finding = policy_agent._policy_finding(result, rule, "CASE-1", 1)
        assert finding is not None and finding.ev_ids == ids, n


def test_t_pag_24_without_a_t_or_f_id_the_finding_says_missing_and_carries_none() -> None:
    result, rule = _failed_bnc(_ids("P", 100))
    finding = policy_agent._policy_finding(result, rule, "CASE-1", 1)
    assert finding is not None and finding.basis is FactBasis.MISSING and finding.ev_ids == ()
