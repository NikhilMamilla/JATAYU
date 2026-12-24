"""T-CHL-01..11: one test per `CHK_*` row (fires on its trigger, silent otherwise), plus id
stability and the store round trip (T-CHL-20..22).

Expected outcomes are written by hand from `challenger_design.md` section 2. The policy numbers
used here are SYNTHETIC (shipped policy v1: amount at most 500000000 paise, bureau at most 90
days)."""

from __future__ import annotations

import dataclasses
import sqlite3
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import pytest
from tests.orchestrator.conftest import FakeClock
from tests.policy.policy_builders import SHIPPED_POLICY
from tests.policy.test_policy_agent import RUN_NO, _setup

from saakshya.agents.challenger import agent as challenger_agent
from saakshya.agents.challenger.checklist import (
    CHECKLIST_CODES,
    ChecklistInputs,
    run_checklist,
)
from saakshya.agents.structuring.contract_adapter import build_proposal
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    BlockerClass,
    FactBasis,
    MetricStatus,
    ObjectionStatus,
    RuleKind,
    Severity,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.review import objection_blocks_approval
from saakshya.contracts.risk import RiskGrade
from saakshya.kernel.policy import PolicyBundle, load_policy_from_text
from saakshya.store.agent_writer import ConflictingWriteError, StoreAgentWriter
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

CASE = "CASE-CHL-0001"
EV_T = "ev:AAAAAA:T:p001:r001"
EV_T2 = "ev:AAAAAA:T:p001:r002"
EV_S = "ev:BBBBBB:S:p000:r001"
PERIOD = Period(kind="FY", start="2025-04-01", end="2026-03-31", label="FY2025-26")


def _bundle() -> PolicyBundle:
    return load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))


def _inputs(**kw: Any) -> ChecklistInputs:
    return ChecklistInputs(case_id=CASE, run_no=1, bundle=_bundle(), **kw)


def _result(
    rule_id: str, outcome: str, value: str, kind: RuleKind, ev: tuple[str, ...] = (EV_T,)
) -> PolicyResult:
    return PolicyResult(
        rule_id=rule_id,
        outcome=outcome,  # type: ignore[arg-type]
        kind=kind,
        input_ev_ids=ev,
        value_shown=value,
        threshold_shown="x",
        reason_code="PASS" if outcome == "PASS" else "FAIL_THRESHOLD",
        clause_ref="POL-1.1",
        stage="PRE_STRUCTURING",
    )


def _finding(
    fid: str,
    code: str,
    severity: Severity,
    basis: FactBasis = FactBasis.RISK_INDICATOR,
    agent: AgentName = AgentName.FRAUD,
    params: dict[str, Any] | None = None,
    ev: tuple[str, ...] = (EV_T,),
    status: ObjectionStatus = ObjectionStatus.OPEN,
) -> Finding:
    return Finding(
        finding_id=fid,
        code=code,
        severity=severity,
        basis=basis,
        agent=agent,
        run_no=1,
        summary="s",
        params=params or {},
        ev_ids=ev,
        status=status,
    )


def _metric(code: str, status: MetricStatus, agent: AgentName = AgentName.CASH_FLOW) -> Metric:
    inconclusive = status is MetricStatus.INCONCLUSIVE
    return Metric(
        metric_id=f"M-{code}",
        code=code,
        value=None if inconclusive else Decimal("1.5"),
        unit="RATIO",
        formula_id=None if inconclusive else "F",
        formula_version=None if inconclusive else 1,
        input_ev_ids=() if inconclusive else (EV_T,),
        period=PERIOD,
        status=status,
        inconclusive_reason="MISSING_INPUT" if inconclusive else None,
        agent=agent,
        run_no=1,
    )


def _only(objections: tuple[Any, ...], code: str) -> list[Any]:
    return [o for o in objections if o.code == code]


def test_the_checklist_has_the_12_rows() -> None:
    assert (
        len(CHECKLIST_CODES) == 12 and len(set(CHECKLIST_CODES)) == 12
    )  # 11 design rows + CCR-008


def test_t_chl_01_policy_hard_fail_and_unknown_fire_pass_and_soft_do_not() -> None:
    inp = _inputs(
        policy_results=(
            _result("POL-AMT-001", "FAIL", "600000000", RuleKind.HARD),
            _result("POL-DSCR-001", "UNKNOWN", "unknown", RuleKind.HARD, ev=()),
            _result("POL-TEN-001", "PASS", "36", RuleKind.HARD),
            _result("POL-BUR-002", "FAIL", "321", RuleKind.SOFT),
        )
    )
    found = _only(run_checklist(inp), "CHK_POLICY_HARD")
    assert sorted(o.summary.split()[3] for o in found) == ["POL-AMT-001", "POL-DSCR-001"]
    assert {(o.severity, o.blocker_class, o.owner_agent) for o in found} == {
        (Severity.CRITICAL, BlockerClass.HARD, AgentName.POLICY)
    }
    assert next(o for o in found if "AMT" in o.summary).ev_ids == (EV_T,)
    assert _only(run_checklist(_inputs()), "CHK_POLICY_HARD") == []


def test_t_chl_02_critical_finding_hard_for_tamper_overridable_otherwise() -> None:
    inp = _inputs(
        findings=(
            _finding(
                "F-TAMPER-1",
                "TAMPER_METADATA",
                Severity.CRITICAL,
                ev=(EV_S,),
                params={"signal_kind": "k", "signal_count": 1},
            ),
            _finding(
                "F-CYCLE-1",
                "REVERSAL_PATTERN",
                Severity.CRITICAL,
                params={
                    "reversal_count": 1,
                    "reversed_paise": 1,
                    "share_of_credits_bp": 1,
                    "near_period_end_count": 1,
                },
            ),
            _finding(
                "F-HIGH-1",
                "REVERSAL_PATTERN",
                Severity.HIGH,
                params={
                    "reversal_count": 1,
                    "reversed_paise": 1,
                    "share_of_credits_bp": 1,
                    "near_period_end_count": 1,
                },
            ),
            _finding(
                "F-DONE-1",
                "TAMPER_METADATA",
                Severity.CRITICAL,
                ev=(EV_S,),
                params={"signal_kind": "k", "signal_count": 1},
                status=ObjectionStatus.SUPERSEDED,
            ),
        )
    )
    found = _only(run_checklist(inp), "CHK_CRITICAL_FINDING")
    assert len(found) == 2  # the HIGH and the superseded ones are silent
    by_blocker = {o.blocker_class for o in found}
    assert by_blocker == {BlockerClass.HARD, BlockerClass.OVERRIDABLE}
    assert all(o.severity is Severity.CRITICAL and o.owner_agent is AgentName.FRAUD for o in found)


def test_t_chl_03_failed_agent_is_hard_and_cites_nothing() -> None:
    inp = _inputs(
        agent_statuses={
            AgentName.CASH_FLOW: AgentStatus.FAILED,
            AgentName.FRAUD: AgentStatus.OK,
            AgentName.INTAKE: AgentStatus.FAILED,
        }
    )
    found = _only(run_checklist(inp), "CHK_AGENT_FAILED")
    assert sorted(o.owner_agent.value for o in found) == ["cash_flow", "intake"]
    assert all(o.ev_ids == () and o.blocker_class is BlockerClass.HARD for o in found)
    assert len({o.objection_id for o in found}) == 2  # two agents, no evidence, two ids


def test_t_chl_04_inconclusive_mandatory_metric_only() -> None:
    inp = _inputs(
        metrics=(
            _metric("DSCR", MetricStatus.INCONCLUSIVE),
            _metric("ABB", MetricStatus.INCONCLUSIVE),  # not mandatory
            _metric("DSCR_PROFORMA", MetricStatus.OK),  # concluded
        )
    )
    found = _only(run_checklist(inp), "CHK_AGENT_INCONCLUSIVE")
    assert len(found) == 1 and "DSCR" in found[0].summary
    assert (found[0].severity, found[0].blocker_class) == (Severity.CRITICAL, BlockerClass.HARD)


def test_t_chl_04b_a_borrower_with_no_emis_gets_no_hard_blocker() -> None:
    """No EMIs means no debt service to divide by: the bank-proxy and pro-forma DSCR are
    INCONCLUSIVE (ZERO_DENOMINATOR). They are not mandatory, so nothing blocks."""
    inp = _inputs(
        metrics=(
            _metric("DSCR_BANK_PROXY", MetricStatus.INCONCLUSIVE).model_copy(
                update={"inconclusive_reason": "ZERO_DENOMINATOR"}
            ),
            _metric("DSCR_PROFORMA", MetricStatus.INCONCLUSIVE).model_copy(
                update={"inconclusive_reason": "ZERO_DENOMINATOR"}
            ),
        )
    )
    out = run_checklist(inp)
    assert _only(out, "CHK_AGENT_INCONCLUSIVE") == []
    assert not [o for o in out if o.blocker_class is BlockerClass.HARD]


def test_t_chl_05_gst_missing_on_either_trigger_and_one_objection_for_both() -> None:
    filing = _finding(
        "F-FILING-1",
        "MISSING_FILING",
        Severity.HIGH,
        FactBasis.MISSING,
        params={"form": "GSTR-3B", "period_label": "2026-03", "no_txn_reason": "NOT_FILED"},
    )
    gap = _finding(
        "F-GAP-1",
        "PERIOD_GAP",
        Severity.MEDIUM,
        FactBasis.MISSING,
        AgentName.INTAKE,
        params={
            "doc_type": "GST_3B",
            "from_label": "2026-01",
            "to_label": "2026-02",
            "no_txn_reason": "GAP",
        },
        ev=(EV_T2,),
    )
    bank_gap = gap.model_copy(
        update={"finding_id": "F-GAP-2", "params": {**gap.params, "doc_type": "BANK_STATEMENT"}}
    )
    one_filing = _only(run_checklist(_inputs(findings=(filing,))), "CHK_GST_MISSING")
    one_gap = _only(run_checklist(_inputs(findings=(gap,))), "CHK_GST_MISSING")
    both = _only(run_checklist(_inputs(findings=(filing, gap))), "CHK_GST_MISSING")
    assert len(one_filing) == 1 and one_filing[0].owner_agent is AgentName.FRAUD
    assert len(one_gap) == 1 and one_gap[0].owner_agent is AgentName.INTAKE
    assert len(both) == 1  # the officer sees one objection either way
    assert set(both[0].ev_ids) == {EV_T, EV_T2}
    assert (both[0].severity, both[0].blocker_class) == (
        Severity.CRITICAL,
        BlockerClass.OVERRIDABLE,
    )
    assert _only(run_checklist(_inputs(findings=(bank_gap,))), "CHK_GST_MISSING") == []
    # the id does not move when more GST evidence turns up in a later round
    assert one_filing[0].objection_id == both[0].objection_id


def test_t_chl_06_fallback_used_is_low_visible_and_overridable() -> None:
    inp = _inputs(
        agent_statuses={AgentName.CASH_FLOW: AgentStatus.FALLBACK, AgentName.FRAUD: AgentStatus.OK}
    )
    found = _only(run_checklist(inp), "CHK_FALLBACK_USED")
    assert len(found) == 1 and found[0].owner_agent is AgentName.CASH_FLOW
    assert (found[0].severity, found[0].blocker_class) == (Severity.LOW, BlockerClass.OVERRIDABLE)
    assert (
        _only(
            run_checklist(_inputs(agent_statuses={AgentName.FRAUD: AgentStatus.OK})),
            "CHK_FALLBACK_USED",
        )
        == []
    )


def test_t_chl_07_partial_metric_is_missing_months() -> None:
    inp = _inputs(
        metrics=(_metric("ABB", MetricStatus.PARTIAL), _metric("TOTAL_INFLOW", MetricStatus.OK))
    )
    found = _only(run_checklist(inp), "CHK_MISSING_MONTHS")
    assert len(found) == 1 and found[0].ev_ids == (EV_T,)
    assert (found[0].severity, found[0].owner_agent) == (Severity.MEDIUM, AgentName.CASH_FLOW)


def test_t_chl_07b_ten_partial_monthly_metrics_of_one_code_give_one_objection() -> None:
    def month(i: int) -> Metric:
        ev = f"ev:AAAAAA:T:p001:r{i + 1:03d}"
        return _metric("ABB", MetricStatus.PARTIAL).model_copy(
            update={"metric_id": f"M-ABB-{i}", "input_ev_ids": (ev,)}
        )

    ten = tuple(month(i) for i in range(10))
    found = _only(run_checklist(_inputs(metrics=ten)), "CHK_MISSING_MONTHS")
    assert len(found) == 1
    assert len(found[0].ev_ids) == 10  # the evidence of every month, merged
    # the id does not move when a month is recovered, so round 2 re-raises the same objection
    fewer = _only(run_checklist(_inputs(metrics=ten[:7])), "CHK_MISSING_MONTHS")
    assert [o.objection_id for o in fewer] == [found[0].objection_id]
    # another metric code is another objection
    other = (ten[0], _metric("BOUNCE_COUNT", MetricStatus.PARTIAL))
    assert len(_only(run_checklist(_inputs(metrics=other)), "CHK_MISSING_MONTHS")) == 2


def test_t_chl_08_stale_bureau_follows_the_policy_rule_only() -> None:
    stale = _inputs(policy_results=(_result("POL-BUR-002", "FAIL", "321", RuleKind.SOFT),))
    fresh = _inputs(policy_results=(_result("POL-BUR-002", "PASS", "30", RuleKind.SOFT),))
    unknown = _inputs(
        policy_results=(_result("POL-BUR-002", "UNKNOWN", "unknown", RuleKind.SOFT, ev=()),)
    )
    found = _only(run_checklist(stale), "CHK_STALE_BUREAU")
    assert len(found) == 1 and found[0].owner_agent is AgentName.INTAKE
    assert (found[0].severity, found[0].blocker_class) == (
        Severity.MEDIUM,
        BlockerClass.OVERRIDABLE,
    )
    assert _only(run_checklist(fresh), "CHK_STALE_BUREAU") == []
    assert _only(run_checklist(unknown), "CHK_STALE_BUREAU") == []


@pytest.mark.parametrize(
    ("value", "near"),
    [
        ("450000000", True),  # exactly 10 percent below the 500000000 cap
        ("449999999", False),  # one paisa further away
        ("500000000", True),  # on the limit, still passing
    ],
)
def test_t_chl_09_near_limit_boundary_in_integer_maths(value: str, near: bool) -> None:
    inp = _inputs(policy_results=(_result("POL-AMT-001", "PASS", value, RuleKind.HARD),))
    found = _only(run_checklist(inp), "CHK_NEAR_LIMIT")
    assert bool(found) is near
    if near:
        assert (found[0].severity, found[0].blocker_class) == (
            Severity.MEDIUM,
            BlockerClass.OVERRIDABLE,
        )


def test_t_chl_09b_near_limit_ignores_failed_soft_and_non_numeric() -> None:
    inp = _inputs(
        policy_results=(
            _result(
                "POL-AMT-001", "FAIL", "499999999", RuleKind.HARD
            ),  # failed: CHK_POLICY_HARD's job
            _result("POL-BUR-002", "PASS", "89", RuleKind.SOFT),  # SOFT rule
            _result("POL-KYC-001", "PASS", "true", RuleKind.HARD),  # not a number
        )
    )
    assert _only(run_checklist(inp), "CHK_NEAR_LIMIT") == []


def test_t_chl_10_contradiction_finding_only() -> None:
    inp = _inputs(
        findings=(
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
                "F-OTH-1",
                "REVERSAL_PATTERN",
                Severity.HIGH,
                params={
                    "reversal_count": 1,
                    "reversed_paise": 1,
                    "share_of_credits_bp": 1,
                    "near_period_end_count": 1,
                },
            ),
        )
    )
    found = _only(run_checklist(inp), "CHK_CONTRADICTION")
    assert len(found) == 1 and (found[0].severity, found[0].blocker_class) == (
        Severity.HIGH,
        BlockerClass.OVERRIDABLE,
    )


def _proposal(binding: str, amount: int = 200_000_000, sanctionable: bool = True) -> Any:
    return build_proposal(
        case_id=CASE,
        run_no=1,
        amount_paise=amount,
        tenure_months=36,
        emi_paise=0 if amount == 0 else 6_000_000,
        rate_bps=1100,
        binding_constraint=binding,
        risk_grade=RiskGrade.A,
        sanctionable=sanctionable,
        rounding_unit_paise=1_000_000,
    )


def test_t_chl_11_binding_not_requested() -> None:
    capped = run_checklist(_inputs(proposals=(_proposal("POLICY_CAP"),)))
    requested = run_checklist(_inputs(proposals=(_proposal("REQUESTED"),)))
    found = _only(capped, "CHK_BINDING_NOT_REQUESTED")
    assert len(found) == 1 and found[0].ev_ids == ()  # a proposal id is not an evidence id
    assert (found[0].severity, found[0].blocker_class) == (Severity.INFO, BlockerClass.OVERRIDABLE)
    assert _only(requested, "CHK_BINDING_NOT_REQUESTED") == []
    assert _only(run_checklist(_inputs()), "CHK_BINDING_NOT_REQUESTED") == []


def test_t_chl_12_the_policys_own_findings_are_not_raised_twice() -> None:
    inp = _inputs(
        findings=(
            _finding(
                "F-POL-1",
                "POLICY_HARD_FAIL",
                Severity.CRITICAL,
                FactBasis.CONTRADICTION,
                AgentName.POLICY,
                params={"rule_id": "POL-AMT-001", "clause_ref": "POL-4.1"},
            ),
        ),
    )
    codes = {o.code for o in run_checklist(inp)}
    assert not codes & {"CHK_CRITICAL_FINDING", "CHK_CONTRADICTION"}


def test_t_chl_13_every_objection_blocks_approval_so_critical_is_a_floor() -> None:
    inp = _inputs(
        policy_results=(_result("POL-AMT-001", "FAIL", "600000000", RuleKind.HARD),),
        agent_statuses={AgentName.FRAUD: AgentStatus.FALLBACK},
        proposals=(_proposal("POLICY_CAP"),),
    )
    out = run_checklist(inp)
    assert {o.severity for o in out} >= {Severity.CRITICAL, Severity.LOW, Severity.INFO}
    assert all(o.origin == "RULE" and o.status is ObjectionStatus.OPEN for o in out)
    assert all(objection_blocks_approval(o) for o in out)  # the severity word never switches it off


def test_t_chl_14_same_inputs_give_identical_objections_in_any_order() -> None:
    results = (
        _result("POL-AMT-001", "FAIL", "600000000", RuleKind.HARD),
        _result("POL-TEN-001", "FAIL", "61", RuleKind.HARD),
    )
    a = run_checklist(_inputs(policy_results=results))
    b = run_checklist(_inputs(policy_results=tuple(reversed(results))))
    assert {o.objection_id: o for o in a} == {o.objection_id: o for o in b}
    assert len({o.objection_id for o in a}) == 2


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


class _Reader:
    """A case reader that returns fixed tuples; the writer is the real store."""

    def __init__(self, **kw: Any) -> None:
        self._kw = kw

    def __getattr__(self, name: str) -> Any:
        values = self._kw.get(name, ())
        return lambda: values


def _challenger_ctx(
    conn: sqlite3.Connection, clock: FakeClock, reader: Any
) -> tuple[Any, Any, str]:
    ctx, inp, bundle = _setup(conn, clock)
    ev = bundle.bank_statements[0].transactions[0].ev_id
    writer = StoreAgentWriter(
        conn,
        clock,
        StoreEvidenceResolver(conn),
        case_id=inp.case_id,
        run_no=RUN_NO,
        agent=AgentName.CHALLENGER,
    )
    return (
        dataclasses.replace(ctx, case=reader, out=writer, llm=None),
        inp.model_copy(update={"agent": AgentName.CHALLENGER}),
        ev,
    )


def _stored_objections(conn: sqlite3.Connection) -> list[tuple[str, str]]:
    rows = conn.execute("SELECT objection_id, payload_json FROM objections").fetchall()
    return [(r[0], r[1]) for r in rows]


def test_t_chl_20_round_2_raises_the_same_objections_and_the_store_keeps_one_row(
    conn: sqlite3.Connection,
) -> None:
    clock = FakeClock()
    reader = _Reader()
    ctx, inp, ev = _challenger_ctx(conn, clock, reader)
    reader._kw["policy_results"] = (
        _result("POL-AMT-001", "FAIL", "600000000", RuleKind.HARD, ev=(ev,)),
    )
    inp = inp.model_copy(update={"inputs_ref": {"agent_statuses": "CASH_FLOW=FAILED"}})
    run = challenger_agent.make_run(_bundle())
    first = run(ctx, inp)
    second = run(ctx, inp)
    assert first.status is AgentStatus.OK and first.missing == ()
    assert [o.objection_id for o in first.objections] == [o.objection_id for o in second.objections]
    assert len(first.objections) == 2  # one policy, one failed agent
    assert len(_stored_objections(conn)) == 2  # the second round was a no-op


def test_t_chl_21_a_changed_severity_on_the_same_id_is_refused(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    ctx, _inp, _ev = _challenger_ctx(conn, clock, _Reader())
    first = run_checklist(_inputs(agent_statuses={AgentName.FRAUD: AgentStatus.FAILED}))[0]
    ctx.out.write_objection(first)
    ctx.out.write_objection(first)  # identical: no-op
    with pytest.raises(ConflictingWriteError):
        ctx.out.write_objection(first.model_copy(update={"severity": Severity.HIGH}))


def test_t_chl_22_without_the_agent_statuses_key_the_output_says_two_rows_cannot_fire(
    conn: sqlite3.Connection,
) -> None:
    clock = FakeClock()
    ctx, inp, _ = _challenger_ctx(conn, clock, _Reader())
    out = challenger_agent.make_run(_bundle())(ctx, inp)
    assert out.status is AgentStatus.OK and out.missing == (challenger_agent.MISSING_STATUS_SOURCE,)


def test_t_chl_23_a_writer_failure_gives_failed_not_a_raise(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    ctx, inp, _ = _challenger_ctx(
        conn,
        clock,
        _Reader(
            policy_results=(
                _result("POL-AMT-001", "FAIL", "6", RuleKind.HARD, ev=("ev:FFFFFF:T:p001:r001",)),
            )
        ),
    )
    out = challenger_agent.make_run(_bundle())(ctx, inp)
    assert (
        out.status is AgentStatus.FAILED and out.errors[0].code == challenger_agent.ERROR_INTERNAL
    )


# ---------------------------------------------- a changed row in the applicant's bank statement


def _break(kind: str = "ROW", ev: str = EV_T, fid: str = "F-BRK") -> Finding:
    return _finding(
        fid,
        "BALANCE_BREAK",
        Severity.HIGH,
        FactBasis.CONTRADICTION,
        AgentName.INTAKE,
        params={"break_kind": kind, "stated_paise": 5, "computed_paise": 4, "diff_paise": 1},
        ev=(ev,),
    )


def _not_read(stage: str, page: int) -> Finding:
    return _finding(
        f"F-NR-{stage}-{page}",
        "EXTRACTION_FAILED",
        Severity.LOW if stage == "OPENING" else Severity.HIGH,
        FactBasis.MISSING,
        AgentName.INTAKE,
        params={"stage": stage, "error_code": "E-ING-008", "no_txn_reason": "EXTRACTION_FAILED"},
        ev=(f"ev:AAAAAA:P:p{page:03d}:r000",),
    )


def _blocker(*findings: Finding, rows: frozenset[str] = frozenset({EV_T})) -> BlockerClass:
    found = run_checklist(_inputs(findings=findings, applicant_rows=rows))
    (only,) = _only(found, "CHK_CONTRADICTION")
    assert only.severity is Severity.HIGH
    return only.blocker_class


def test_t_chl_30_a_changed_row_of_the_applicants_statement_is_hard() -> None:
    assert _blocker(_break()) is BlockerClass.HARD


@pytest.mark.parametrize("kind", ["OPENING", "CLOSING", "TOTAL_DEBITS", "TOTAL_CREDITS"])
def test_t_chl_31_a_break_that_names_no_row_can_still_be_answered(kind: str) -> None:
    assert _blocker(_break(kind)) is BlockerClass.OVERRIDABLE


def test_t_chl_32_a_row_of_another_companys_statement_can_still_be_answered() -> None:
    assert _blocker(_break(), rows=frozenset({EV_T2})) is BlockerClass.OVERRIDABLE


def test_t_chl_33_a_break_next_to_a_row_that_could_not_be_read_does_not_block() -> None:
    """The balance breaks on the row AFTER one that was hard to read: same page, or the top of the next."""
    next_page = "ev:AAAAAA:T:p002:r001"
    rows = frozenset({EV_T, next_page})
    assert _blocker(_break(), _not_read("TABLE", 1), rows=rows) is BlockerClass.OVERRIDABLE
    after = _blocker(_break(ev=next_page), _not_read("TABLE", 1), rows=rows)
    assert after is BlockerClass.OVERRIDABLE
    # the control: a row that was hard to read on a later page explains nothing here
    assert _blocker(_break(), _not_read("TABLE", 2), rows=rows) is BlockerClass.HARD


def test_t_chl_34_a_missing_opening_balance_raises_nothing_and_excuses_nothing() -> None:
    alone = run_checklist(_inputs(findings=(_not_read("OPENING", 1),), applicant_rows={EV_T}))
    assert all(o.blocker_class is not BlockerClass.HARD for o in alone)
    assert _only(alone, "CHK_CONTRADICTION") == []
    assert _blocker(_break(), _not_read("OPENING", 1)) is BlockerClass.HARD
