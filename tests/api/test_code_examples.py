"""Every small example of the "Idea and code" panel, worked out by the function it explains. The panel shows `goes_in` and
`comes_out`; here the real function gets that input, and what it gives back must read the same. All data is made up."""

from __future__ import annotations

import dataclasses
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, cast

import pytest
from tests.cam.test_claims import runs  # noqa: F401  (module fixture: the memo examples need a finished run)
from tests.challenger import test_checklist as checks
from tests.finance import test_bounces_balances_dedupe as bank
from tests.finance.test_cashflow_week2 import STMT, _flows, row
from tests.finance.test_dscr_metrics import LAKH, fs
from tests.ingestion.child.test_runner import FAST, FileCheckReport, hostile
from tests.ingestion.scan.test_hidden_rules import WHITE, rules
from tests.ingestion.scan.test_hidden_rules import text as pdf_text
from tests.policy.policy_builders import SHIPPED_POLICY
from tests.recon import test_cycles as rings
from tests.recon.test_window_dressing import detect, june_spike
from tests.scoring.helpers import real, strong_facts
from tests.store import test_decisions as dec
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES
from tests.structuring import planner_support as loan

from saakshya.agents.cam_writer import claims as cam_claims
from saakshya.agents.cam_writer import planner as cam_planner
from saakshya.agents.cam_writer import verifier
from saakshya.agents.cam_writer.claims import ClaimInputs, build_claims
from saakshya.agents.cam_writer.writer import build_cam
from saakshya.agents.challenger import agent as challenger
from saakshya.agents.challenger import checklist
from saakshya.agents.credit_risk import facts as risk_facts
from saakshya.agents.credit_risk.identity import check_gstin, compare_names
from saakshya.agents.policy.case_facts import build_proposal_facts
from saakshya.agents.structuring.planner import plan
from saakshya.agents.structuring.sanction import is_sanctionable
from saakshya.api.auth import LoginLimiter
from saakshya.api.code_ideas import IDEAS
from saakshya.contracts.agent_io import AgentContext, AgentInput
from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.cam import compute_cam_hash
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    DocType,
    FactBasis,
    MessageKind,
    ObjectionStatus,
    RuleKind,
    Severity,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.formulas import DscrEmiCapacityReq, DscrReq, FormulaResult
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.money import format_inr
from saakshya.contracts.objections import Objection
from saakshya.ingestion.classify.rules import Classification, decide
from saakshya.ingestion.normalize.amounts import parse_amount
from saakshya.ingestion.normalize.balance import BalanceRow, check_balances
from saakshya.ingestion.normalize.counterparty import _name_in
from saakshya.ingestion.parsers.bank.parse import _masked
from saakshya.kernel.finance import cashflow, registry
from saakshya.kernel.finance.amortisation import emi_amort, max_principal_for_emi
from saakshya.kernel.finance.bounces import bounce_events
from saakshya.kernel.finance.dedupe import dedupe_overlapping
from saakshya.kernel.finance.dscr import cfads_and_debt_service
from saakshya.kernel.policy import load_policy_from_text
from saakshya.kernel.policy.engine import blocking, evaluate_rule
from saakshya.kernel.policy.hash import policy_hash
from saakshya.kernel.policy.sector import sector_for_nic
from saakshya.kernel.recon import cycles
from saakshya.kernel.recon.gst_bank import compare
from saakshya.kernel.scoring import score
from saakshya.kernel.scoring.engine import grade_for_points
from saakshya.orchestrator import graph, guarded
from saakshya.store import audit_chain, db, jobs, lifecycle
from saakshya.store.agent_writer import ForeignAgentError, StoreAgentWriter
from saakshya.store.db import connect_and_migrate
from saakshya.store.decisions import finalize_decision
from saakshya.store.repos import cases, policy_results
from saakshya.store.repos import objections as objection_repo
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit

RS = 100
D = date(2026, 6, 1)
EXAMPLES: dict[str, Callable[[], str]] = {}


def example(idea_id: str) -> Callable[[Callable[[], str]], Callable[[], str]]:
    def keep(fn: Callable[[], str]) -> Callable[[], str]:
        EXAMPLES[idea_id] = fn
        return fn

    return keep


def inr(paise: object) -> str:
    """Rupees; paise are shown only where there are some."""
    assert isinstance(paise, int)
    return format_inr(paise).removesuffix(".00")


# ---- intake


@example("slot")
def _() -> str:
    read = Classification(DocType.GST_RETURN_1, None, 95, 95, {DocType.GST_RETURN_1: 95}, True)
    out = decide(read, DocType.BANK_STATEMENT)
    assert out.uncertain
    return f"{out.reason}: a person has to look"


@example("sums")
def _() -> str:
    (found,) = check_balances(100 * RS, [BalanceRow("CR", 50 * RS, 160 * RS)]).breaks
    assert found.index == 0
    return f"Row 1 breaks: the sum is {inr(found.computed_paise)}, the paper says {inr(found.stated_paise)}"


@example("locked")
def _() -> str:
    outcome = hostile("loop_forever", FileCheckReport, limits=FAST)
    assert outcome.result is None
    return f"{outcome.error_code}: stopped, the server goes on"


@example("hidden")
def _() -> str:
    (rule,) = rules(pdf_text(fill=WHITE))
    return f"{rule}: reported to the officer"


@example("masked")
def _() -> str:
    return str(_masked("123456784321"))


@example("party")
def _() -> str:
    return str(_name_in("NEFT KAVYA AGENCIES 4455"))


@example("amount")
def _() -> str:
    value = parse_amount("₹1,25,000.50 Cr").value
    assert value is not None and value.sign_marker == "CR"
    return (
        f"{format_inr(value.magnitude_paise * 100).removesuffix('.00').lstrip('₹')} paise, money in"
    )


# ---- cash flow


@example("cover")
def _() -> str:
    req = DscrReq(
        profit_after_tax_paise=12 * LAKH, depreciation_paise=3 * LAKH, finance_cost_paise=5 * LAKH,
        principal_repayment_paise=10 * LAKH,
    )  # fmt: skip
    return f"{registry._dscr_value(req)} times"


@example("business")
def _() -> str:
    own = row(1, D, "CR", 5 * LAKH).model_copy(update={"party_key": "OWN-2"})
    kind = cashflow.classify_credits(
        [own], {STMT: (D, date(2026, 6, 30))}, frozenset({"OWN-2"}), frozenset()
    )
    return f"{kind[own.ev_id].name}: not counted as sales"


def _three_months() -> tuple[Any, Any]:
    rows = [row(m, date(2026, m + 3, 5), "CR", m * 10 * LAKH) for m in (1, 2, 3)]
    flows, covered, _classes = _flows(rows, date(2026, 4, 1), date(2026, 6, 30))
    return flows, covered.full_months


@example("average")
def _() -> str:
    return f"{inr(cashflow.avg_monthly_turnover(*_three_months()).value)} a month"


@example("free")
def _() -> str:
    cover = cfads_and_debt_service([fs()], None)
    assert cover is not None
    return f"Free cash {inr(cover.cfads.value)}, debt {inr(cover.debt_service.value)}"


@example("bounce")
def _() -> str:
    day = date(2026, 6, 5)
    rows = [
        bank.tx(day, "DR", 20_000 * RS, "NACH RTN INSUFF BAL"),
        bank.tx(day, "DR", 500 * RS, "NACH RTN CHARGES"),
    ]
    return f"{len(bounce_events(rows))} failed payment"


@example("recount")
def _() -> str:
    rows = [row(1, D, "CR", 5 * LAKH), row(2, D, "CR", 5 * LAKH // 2)]
    _all, _covered, classes = _flows(rows, D, date(2026, 6, 30))
    return f"{inr(cashflow.total_inflow_adjusted(rows, classes, [rows[1].ev_id]).value)} is left"


@example("overlap")
def _() -> str:
    papers, rows = bank._overlap_case()
    june = [r.model_copy(update={"amount_paise": 300 * RS}) for r in rows if r.txn_date.month == 6]
    out = dedupe_overlapping(papers, june)
    return f"{len(out.kept)} payment is kept, {len(out.dropped)} is left out"


# ---- fraud


@example("circle")
def _() -> str:
    (found,) = cycles.search_cycles(rings.triangle()).cycles
    first, *_mid, last = found.chains[0]
    days = (last.txn_date - first.txn_date).days
    return f"1 circle of {len(found.party_keys)} companies, {days} days"


@example("graph")
def _() -> str:
    ((payment,),) = cycles.build_graph(
        rings.case([rings.Move("A", "B", rings.LEG, 1)], holders=["A", "B"])
    ).edges.values()
    return f"1 arrow with {len(payment.ev_ids)} rows as proof"


@example("pieces")
def _() -> str:
    parts = tuple(
        cycles.Transfer("A", "B", paise, D + timedelta(days=i), f"ev:{i}", None)
        for i, paise in enumerate((LAKH, 3 * LAKH // 2))
    )
    (joined,) = [o for o in cycles._options(parts) if o.parts]
    return f"Also tried as one payment of {inr(joined.amount_paise)}"


@example("shrinks")
def _() -> str:
    moves = [
        rings.Move("A", "B", LAKH, 1),
        rings.Move("B", "C", 90_000 * RS, 6),
        rings.Move("C", "A", 81_000 * RS, 11),
    ]
    (found,) = cycles.search_cycles(rings.case(moves)).cycles
    assert found.shrinks
    return f"Found, with severity {cycles.cycle_severity(found).value} and not CRITICAL"


@example("month_end")
def _() -> str:
    (found,) = detect(june_spike()).detections
    assert (found.spike_credit_paise, found.payout_paise) == (5 * LAKH, 3 * LAKH)
    return f"1 finding, severity {found.severity.value}"


@example("gst")
def _() -> str:
    out = compare(10 * LAKH, 12 * LAKH)
    assert isinstance(out.diff_bp, int) and out.direction == "BANK_ABOVE_GST"
    return f"{Decimal(out.diff_bp) / 100}% apart: {out.status.value}"


@example("close")
def _() -> str:
    amounts = (2_50_000 * RS, 2_47_500 * RS)
    assert not cycles._within_tolerance((amounts[0], amounts[1] - 1), 100)
    return "Yes, exactly at the limit" if cycles._within_tolerance(amounts, 100) else "No"


@example("proof")
def _() -> str:
    with pytest.raises(ValueError, match="evidence id"):
        Finding(
            finding_id="FND-EX-1", code="CIRCULAR_TRADING", severity=Severity.CRITICAL, basis=FactBasis.RISK_INDICATOR,
            agent=AgentName.FRAUD, run_no=1, summary="money in a circle", ev_ids=(),
            params={"cycle_len": 3, "cycle_party_keys": "A,B,C", "cycle_total_paise": 1, "amount_spread_bp": 0,
                    "elapsed_days": 1, "match_level": "EXACT"},
        )  # fmt: skip
    return "Refused: the finding does not exist"


# ---- credit risk


@example("points")
def _() -> str:
    (factor,) = [
        f for f in score(real(), strong_facts(BUREAU_SCORE=760)).factors if f.fact == "BUREAU_SCORE"
    ]
    return f"{factor.points} of {factor.max_points} points"


@example("cap")
def _() -> str:
    out = score(real(), strong_facts(FRAUD_CRITICAL_COUNT=1))
    return f"{out.raw_grade} becomes {out.grade}"


@example("missing")
def _() -> str:
    source = risk_facts.MetricSource("ABB", AgentName.CASH_FLOW, "RANGE")
    facts: dict[str, Any] = {}
    missing: set[str] = set()
    risk_facts._metric_fact(source, 1, (), facts, missing)
    assert facts == {}
    return f"{missing.pop()}, and no points for it"


@example("nograde")
def _() -> str:
    out = score(real(), {})
    return f"{out.grade}: {out.inconclusive_reason}"


@example("grade")
def _() -> str:
    card = real().scorecard
    return f"{grade_for_points(card, 95)} and {grade_for_points(card, 0)}"


@example("names")
def _() -> str:
    out = compare_names("KAVYA AGENCIES", "KAVIA AGENCIES")
    return ": ".join(str(v) for v in dataclasses.astuple(out)[:2])


@example("gstin")
def _() -> str:
    return check_gstin("29ABCPK1234F1ZQ", applicant_pan="ABCFS1234K").reason


# ---- policy

BUNDLE = load_policy_from_text(SHIPPED_POLICY.read_text(encoding="utf-8"))
COVER = next(r for r in BUNDLE.rules if r.fact_code == "DSCR_PROFORMA")


def _cover(value: str) -> str:
    return str(evaluate_rule(COVER, {"DSCR_PROFORMA": Decimal(value)}, {}).outcome)


@example("rule")
def _() -> str:
    return _cover("1.10")


@example("block")
def _() -> str:
    return f"{len(blocking([evaluate_rule(COVER, {}, {})]))} result that stops the loan"


@example("exact")
def _() -> str:
    return f"{_cover('1.25')} and {_cover('1.2499')}"


@example("second")
def _() -> str:
    proposal = SimpleNamespace(amount_paise=20 * LAKH, tenure_months=36)
    facts, _ev = build_proposal_facts(
        cast(Any, SimpleNamespace(proposals=lambda: (proposal,), metrics=lambda: ()))
    )
    assert facts == {"PROPOSED_AMOUNT": 20 * LAKH, "PROPOSED_TENURE_MONTHS": 36}
    assert blocking([evaluate_rule(COVER, facts, {})])
    return "Two facts. The cover stays unknown, and that stops the loan"


@example("hash")
def _() -> str:
    changed = BUNDLE.model_copy(update={"rules": BUNDLE.rules[1:]})
    same = policy_hash(BUNDLE) == policy_hash(BUNDLE)
    return f"{'Same' if same else 'Different'}, then {'same' if policy_hash(changed) == policy_hash(BUNDLE) else 'different'}"


@example("file")
def _() -> str:
    text = SHIPPED_POLICY.read_text(encoding="utf-8")
    line = next(x for x in text.splitlines() if x.startswith("version:"))
    with pytest.raises(Exception, match="ConstructorError"):
        load_policy_from_text(text.replace(line, f"{line}\n{line}", 1))
    return "Refused"


@example("sector")
def _() -> str:
    return str(sector_for_nic({"13": "TEXTILES"}, "13121"))


# ---- structuring


@example("binding")
def _() -> str:
    chosen = plan(loan.inputs(), loan.PORT).chosen
    assert chosen is not None
    return f"{inr(chosen.amount_paise)}, decided by {chosen.binding_constraint}"


@example("emi")
def _() -> str:
    return f"{inr(emi_amort(20 * LAKH, 1100, 36))} each month"


@example("capacity")
def _() -> str:
    req = DscrEmiCapacityReq(
        cfads_annual_paise=20 * LAKH, existing_debt_service_annual_paise=6 * LAKH, min_dscr=Decimal("1.25")
    )  # fmt: skip
    return f"{inr(registry._emi_capacity(req))} each month"


@example("principal")
def _() -> str:
    return f"A loan of {inr(max_principal_for_emi(12_120 * RS, 1200, 1))}"


@example("noloan")
def _() -> str:
    out = plan(loan.inputs(cfads_annual_paise=None), loan.PORT)
    assert out.chosen is None
    return f"No loan: {out.reasons[0]}"


@example("careful")
def _() -> str:
    other = next(s for s in plan(loan.inputs(), loan.PORT).scenarios if s.label == "CONSERVATIVE")
    return f"Also shown: {inr(other.amount_paise)} over {other.tenure_months} months"


@example("sanction")
def _() -> str:
    cover = FormulaResult(
        formula_id="DSCR_PROFORMA", formula_version=1, status="OK", value_text="1.10", unit="RATIO"
    )
    ok = is_sanctionable(BUNDLE, amount_paise=20 * LAKH, tenure_months=36, dscr_proforma=cover)
    return "Yes" if ok else "No"


# ---- challenger


def _failed_rule() -> Any:
    return checks._inputs(
        policy_results=(checks._result("POL-FRD-001", "FAIL", "1", RuleKind.HARD),)
    )


@example("list")
def _() -> str:
    found = checklist.run_checklist(_failed_rule())
    return f"{len(found)} objection: {found[0].code}"


@example("hard")
def _() -> str:
    (found,) = checklist._policy_hard(_failed_rule())
    return f"{found.blocker_class.value}: only new papers and a new run can change it"


@example("row")
def _() -> str:
    gap = SimpleNamespace(
        finding_id="FND-1", code="BANK_GST_MISMATCH", basis=FactBasis.CONTRADICTION, params={}, ev_ids=(checks.EV_T,),
        status=ObjectionStatus.OPEN, agent=AgentName.FRAUD,
    )  # fmt: skip
    (found,) = checklist._contradiction(checks._inputs(findings=(cast(Any, gap),)))
    return f"{found.blocker_class.value}: the officer may explain it"


@example("near")
def _() -> str:
    close = checklist._is_near(Decimal("1.31"), Decimal("1.25"), "GTE", 10)
    return "Yes, that is close" if close else "No"


@example("question")
def _() -> str:
    passed = checks._result(challenger.COVER_RULE, "PASS", "1.31", RuleKind.HARD)
    inp = cast(AgentInput, SimpleNamespace(inputs_ref={challenger.ROUND_KEY: "1"}, run_id="RUN-1"))
    asked = challenger.stress_question(inp, BUNDLE, (passed,), 10)
    assert asked is not None and asked.to is AgentName.STRUCTURING
    return "One question to Structuring"


@example("rounds")
def _() -> str:
    route = graph._route_after_challenger("memo")
    ask = SimpleNamespace(target=AgentName.STRUCTURING)
    first = route(cast(Any, {"challenge": ask, "challenger_rounds": 1}))
    assert first == graph.ANSWER_NODE[AgentName.STRUCTURING]
    second = route(cast(Any, {"challenge": ask, "challenger_rounds": 2}))
    return f"First to Structuring, then on to the {second}"


@example("stale")
def _() -> str:
    (old,) = checklist.run_checklist(_failed_rule())
    (gone,) = challenger.stale_objections((old,), ())
    return gone.status.value


# ---- memo (the ones without a finished run)

AVERAGE = "On average, {{AVG_TURNOVER}} comes in each month."


def _reasons(text: str, ev: tuple[str, ...] = ("ev:1",)) -> str:
    out = verifier.check_sentence(
        text, {}, ["C1"], ev, {"C1": frozenset({"ev:1"})}, lambda _e: True
    )
    return ", ".join(r.value for r in out.reasons)


@example("gap")
def _() -> str:
    return verifier.render(AVERAGE, {"AVG_TURNOVER": format_inr(4_99_987_79)})


@example("numbers")
def _() -> str:
    found = verifier._check_numbers("About 5 lakh comes in.")
    return f"{', '.join(r.value for r in found)}: thrown away"


@example("evidence")
def _() -> str:
    return f"{_reasons('Sales are steady.', ())}: thrown away"


@example("decides")
def _() -> str:
    return f"{_reasons('We approve this loan.')}: thrown away"


# ---- the officer


@contextmanager
def _case(ready: bool = True, **who: Any) -> Iterator[tuple[sqlite3.Connection, FakeClock]]:
    conn, clock = connect_and_migrate(":memory:"), FakeClock()
    try:
        if ready:
            dec._seed_ready_case(conn, clock, **who)
        yield conn, clock
    finally:
        conn.close()


def _refusal(conn: sqlite3.Connection, clock: FakeClock, who: str = "officer-1", **req: Any) -> str:
    with pytest.raises(Exception) as caught:
        finalize_decision(
            conn,
            clock,
            dec._request(**req),
            actor_user_id=who,
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    assert conn.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 0
    code = conn.execute("SELECT error_code FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()[0]
    assert caught.value is not None
    return str(code)


@example("gate")
def _() -> str:
    with _case() as (conn, clock):
        failed = checks._result("POL-FRD-001", "FAIL", "1", RuleKind.HARD)
        with db.transaction(conn):
            policy_results.insert_policy_result(conn, dec._CASE_ID, 1, failed, at=clock.now())
        return f"{_refusal(conn, clock)}: refused"


@example("changed")
def _() -> str:
    with _case() as (conn, clock):
        return f"{_refusal(conn, clock, case_version=99)}: refused, nothing is stored"


@example("once")
def _() -> str:
    with _case() as (conn, clock):
        for _again in range(2):
            finalize_decision(
                conn,
                clock,
                dec._request(),
                actor_user_id="officer-1",
                request_id="req-1",
                required_rule_ids=SEEDED_RULES,
            )
        return f"{conn.execute('SELECT COUNT(*) FROM decisions').fetchone()[0]} decision"


@example("who")
def _() -> str:
    with _case(officer_id="analyst-1", role=dec.Role.ANALYST) as (conn, clock):
        return f"{_refusal(conn, clock, 'analyst-1')}: refused"


def _objection(clock: FakeClock, **over: Any) -> Objection:
    fields: dict[str, Any] = {
        "objection_id": "OBJ-EX1", "code": "AGENT_FAILED", "severity": Severity.MEDIUM,
        "blocker_class": BlockerClass.OVERRIDABLE, "owner_agent": AgentName.FRAUD, "raised_by": AgentName.CHALLENGER,
        "summary": "made up", "status": ObjectionStatus.CLEARED, "answer_text": "seen", "answered_by": "officer-1",
        "answered_at": clock.now(),
    }  # fmt: skip
    return Objection(**{**fields, **over})


@example("reason")
def _() -> str:
    with _case() as (conn, clock):
        with db.transaction(conn):
            objection_repo.insert_objection(
                conn, dec._CASE_ID, 1, _objection(clock), at=clock.now()
            )
        return f"{_refusal(conn, clock)}: refused"


@example("together")
def _() -> str:
    with _case() as (conn, clock):
        finalize_decision(
            conn,
            clock,
            dec._request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
        count = [
            conn.execute(sql).fetchone()[0]
            for sql in (
                "SELECT COUNT(*) FROM decisions",
                "SELECT COUNT(*) FROM ledger_drafts",
                "SELECT COUNT(*) FROM audit_log WHERE action = 'DECISION_ACCEPTED'",
            )
        ]
        return f"{count[0]} decision, {count[1]} entry, {count[2]} line in the audit trail"


@example("answer")
def _() -> str:
    with _case() as (conn, clock):
        hard = _objection(
            clock, blocker_class=BlockerClass.HARD, severity=Severity.CRITICAL, status=ObjectionStatus.OPEN,
            answer_text=None, answered_by=None, answered_at=None,
        )  # fmt: skip
        with db.transaction(conn):
            objection_repo.insert_objection(conn, dec._CASE_ID, 1, hard, at=clock.now())
        with pytest.raises(Exception, match="HARD"):
            lifecycle.answer_objection(
                conn, clock, objection_id="OBJ-EX1", answer_text="please", answered_by="officer-1", request_id="req-2"
            )  # fmt: skip
        after = objection_repo.get_objection(conn, "OBJ-EX1")
        assert after is not None and after.status is ObjectionStatus.OPEN
    return "Refused, it stays open"


# ---- the system


def _lines(conn: sqlite3.Connection, clock: FakeClock, count: int) -> list[Any]:
    with db.transaction(conn):
        for i in range(count):
            audit_chain.append_event(
                conn, action=AuditAction.CASE_CREATED, actor_kind=ActorKind.USER, actor_user_id=f"user-{i}",
                request_id=f"req-{i}", at=clock.now(),
            )  # fmt: skip
    return conn.execute("SELECT seq, prev_hash, hash FROM audit_log ORDER BY seq").fetchall()


@example("chain")
def _() -> str:
    with _case(ready=False) as (conn, clock):
        one, two, three = _lines(conn, clock, 3)
        assert (two["prev_hash"], three["prev_hash"]) == (one["hash"], two["hash"])
    return "Each line carries the fingerprint of the one before"


@example("check")
def _() -> str:
    with _case(ready=False) as (conn, clock):
        _lines(conn, clock, 5)
        for trigger in conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'audit_log'"
        ).fetchall():
            conn.execute(f"DROP TRIGGER {trigger['name']}")
        conn.execute("UPDATE audit_log SET actor_user_id = 'somebody' WHERE seq = 3")
        return f"Found at line {audit_chain.verify_chain(conn)}"


@example("message")
def _() -> str:
    with _case() as (conn, clock):
        writer = StoreAgentWriter(
            conn, clock, StoreEvidenceResolver(conn), case_id=dec._CASE_ID, run_no=1, agent=AgentName.FRAUD
        )  # fmt: skip
        with pytest.raises(ForeignAgentError):
            writer.write_message(
                AgentMessage(
                    msg_id="MSG-EX1", run_id="RUN-1", frm=AgentName.POLICY, to=AgentName.STRUCTURING,
                    kind=MessageKind.FINDING, severity=Severity.INFO, code="NOTE", text="hi",
                )
            )  # fmt: skip
    return "Refused"


def _queued(conn: sqlite3.Connection, clock: FakeClock) -> None:
    with db.transaction(conn):
        cases.insert_case(
            conn, case_id="CASE-EX1", applicant_name="Made up", created_by="u", synthetic=True, at=clock.now()
        )  # fmt: skip
        jobs.enqueue(conn, case_id="CASE-EX1", run_no=1, max_attempts=5, at=clock.now())


@example("once_job")
def _() -> str:
    with _case(ready=False) as (conn, clock):
        _queued(conn, clock)
        with db.transaction(conn):
            first = jobs.claim_next(conn, worker_id="one", at=clock.now())
            second = jobs.claim_next(conn, worker_id="two", at=clock.now())
        assert first is not None and second is None
    return "The first gets it, the second gets nothing"


@example("crash")
def _() -> str:
    with _case(ready=False) as (conn, clock):
        _queued(conn, clock)
        with db.transaction(conn):
            jobs.claim_next(conn, worker_id="one", at=clock.now())
            clock.advance(600)
            jobs.sweep_abandoned(conn, at=clock.now(), abandoned_after_s=60, max_attempts=5)
        job = conn.execute("SELECT status, attempt FROM jobs").fetchone()
        assert job["status"] == "QUEUED"
        return f"The job waits again, attempt {job['attempt']}"


@example("lock")
def _() -> str:
    limiter = LoginLimiter(5, timedelta(minutes=15), FakeClock())
    key = LoginLimiter.key("Officer", "10.0.0.1")
    locked = [limiter.record_failure(key) for _try in range(5)]
    assert locked == [False, False, False, False, True]
    return "Locked at the fifth"


@example("undo")
def _() -> str:
    with _case(ready=False) as (conn, clock):
        with pytest.raises(RuntimeError), db.transaction(conn):
            cases.insert_case(
                conn, case_id="CASE-EX1", applicant_name="Made up", created_by="u", synthetic=True, at=clock.now()
            )  # fmt: skip
            raise RuntimeError("in the same step")
        return f"{conn.execute('SELECT COUNT(*) FROM cases').fetchone()[0]} cases are stored"


@example("calm")
def _() -> str:
    def broken(_ctx: AgentContext, _inp: AgentInput) -> Any:
        return 1 // 0

    from tests.architecture.test_failure_modes import _agent_input, _ctx

    with _case(ready=False) as (conn, clock):
        out = guarded.call_agent(broken, _ctx(conn, clock), _agent_input(clock))
    assert "ZeroDivisionError" in str(out)
    return f"{out.status.value}: ZeroDivisionError"


# ---- the memo examples that need a finished run


def _of_a_run(done: ClaimInputs) -> dict[str, str]:
    claims = build_claims(done)
    bad = next(c for c in claims if c.claim_code == "CLAIM_ABB")
    planned = cam_planner.plan_sentences(
        case_id=done.case_id, run_no=1, claims=[bad], resolves=done.resolves, templates={"CLAIM_ABB": "About 5 lakh."}
    )  # fmt: skip
    memo = build_cam(done, ()).version
    first = memo.sentences[0]
    other = memo.model_copy(
        update={"sentences": (first.model_copy(update={"rendered_text": "x"}), *memo.sentences[1:])}
    )
    same = compute_cam_hash(memo) == compute_cam_hash(memo)
    claim = cam_claims._no_fraud_signals(replace(done, metrics=(), findings=()))
    return {
        "thrown": f"{len(planned.sentences)} kept, {len(planned.deleted)} deleted",
        "seal": f"{'Same' if same else 'Different'}, then {'same' if compute_cam_hash(other) == compute_cam_hash(memo) else 'different'}",
        "nofraud": "No sentence about fraud" if claim is None else "A sentence",
    }


OF_A_RUN = {"thrown", "seal", "nofraud"}


def test_every_piece_has_an_example_and_no_example_is_left_over() -> None:
    assert set(EXAMPLES) | OF_A_RUN == {i.idea_id for i in IDEAS}


@pytest.mark.parametrize(
    "idea", [i for i in IDEAS if i.idea_id in EXAMPLES], ids=lambda i: i.idea_id
)
def test_the_example_is_what_the_function_gives(idea: Any) -> None:
    assert EXAMPLES[idea.idea_id]() == idea.comes_out


def test_the_memo_examples_are_what_the_functions_give(runs: dict[str, ClaimInputs]) -> None:  # noqa: F811
    assert _of_a_run(runs["A"]) == {i.idea_id: i.comes_out for i in IDEAS if i.idea_id in OF_A_RUN}
