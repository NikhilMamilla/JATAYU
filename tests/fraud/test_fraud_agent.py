"""Fraud agent through the real store (T-FRA-01..16). In-memory SQLite, StoreCaseReader and
StoreAgentWriter, as in docs/architecture/agent_harness.md. The agent never raises and never uses
ctx.llm. Written as stub tests in W2-SW-04; since W2-SW-07 the agent is real (``IS_STUB = False``):
the detectors and their findings are tested in ``test_fraud_findings.py``.

Since W2-SW-04 it writes the run's one RANGE ``BANK_TO_GST_RATIO``. The invariant "the ratio
marks a finished Fraud run" (recon_design.md 8.1) is tested here: one ratio per completed run in
any status (T-FRA-01, -05, -07, -08, -09), written last (T-FRA-12), the same id on a replay
(T-FRA-07), and none on a failed run (T-FRA-02, -02b, -06, -12, -13, -14). Re-check rounds are
tested in ``test_fraud_findings.py``.
"""

from __future__ import annotations

import ast
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
import yaml
from synthetic.generator.cli import _BUILDERS
from tests.finance import store_case as sc
from tests.orchestrator.conftest import FakeClock as GraphClock
from tests.orchestrator.conftest import seed_case_from_bundle
from tests.store.conftest import FakeClock

from saakshya.agents.cash_flow import agent as cash_flow
from saakshya.agents.fraud import agent
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput, Budget
from saakshya.contracts.audit import AuditAction
from saakshya.contracts.enums import AgentName, AgentStatus, MetricStatus, Severity
from saakshya.contracts.metrics import Metric
from saakshya.contracts.parsed import GstReturn
from saakshya.contracts.ports import AgentFn
from saakshya.kernel.finance.applicant import applicant_bank
from saakshya.kernel.finance.registry import KernelFormulaPort
from saakshya.kernel.recon.gst_bank import ReconStatus, reconcile_gst_bank
from saakshya.store import lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit
ME = AgentName.FRAUD
REPO = Path(__file__).resolve().parents[2]
RATIO = "BANK_TO_GST_RATIO"


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def run(conn: sqlite3.Connection, clock: FakeClock) -> AgentOutput:
    fn: AgentFn = agent.run  # mypy: the stub has the AgentFn shape
    return fn(sc.context(conn, clock, ME), sc.agent_input(ME))


def ratios(metrics: tuple[Metric, ...]) -> list[Metric]:
    return [m for m in metrics if m.code == RATIO and m.period.kind == "RANGE"]


def gst_with(**update: Any) -> GstReturn:
    return GstReturn.model_validate(sc.gst_return().model_dump() | update)


def scenario_context(
    conn: sqlite3.Connection, clock: GraphClock, scenario: str, agent_name: AgentName = ME
) -> tuple[AgentContext, AgentInput]:
    bundle, _label = _BUILDERS[scenario](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    lifecycle.begin_run(conn, clock, case_id, 1, policy_hash="a" * 64, request_id="req-1")
    resolver = StoreEvidenceResolver(conn)
    budget = Budget(max_tokens=0, max_llm_calls=0, max_wall_s=120)
    ctx = AgentContext(
        case=StoreCaseReader(conn, case_id=case_id, run_no=1),
        out=StoreAgentWriter(conn, clock, resolver, case_id=case_id, run_no=1, agent=agent_name),
        clock=clock,
        budget=budget,
        llm=cast(Any, sc.ExplodingLLM()),
        resolver=resolver,
        formulas=KernelFormulaPort(),
        policy=cast(Any, object()),
    )
    inp = AgentInput(
        case_id=case_id,
        run_id=f"RUN-{case_id}-0001",
        run_no=1,
        agent=agent_name,
        correlation_id="corr-1",
        policy_hash="a" * 64,
        budget=budget,
        attempt=1,
    )
    return ctx, inp


def replaced_events(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE action = ?", (AuditAction.RECORD_REPLACED.value,)
    ).fetchone()
    return int(row[0])


# ------------------------------------------------------------------------------ completed runs


def test_t_fra_01_output_is_contract_valid_and_honest(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(
        conn, clock, statements=(sc.statement(),), gst=(sc.gst_return(),), statement_evidence=True
    )
    out = run(conn, clock)
    assert agent.IS_STUB is False
    assert AgentOutput.model_validate_json(out.model_dump_json()) == out
    assert (out.case_id, out.run_id, out.agent) == (sc.CASE_ID, sc.RUN_ID, ME)
    # one statement holder: multi-hop money cannot be traced, so never a clean bill (section 7)
    assert (out.status, out.missing, out.errors) == (
        AgentStatus.INCONCLUSIVE,
        ("MULTIHOP_NOT_ASSESSABLE",),
        (),
    )
    # FakeClock ticks 1 s per read: start, two finding writes, the ratio write, the end
    assert out.duration_ms == 4000
    multihop, mismatch = out.findings
    assert (multihop.code, multihop.params["accounts_in_case"]) == ("MULTIHOP_NOT_ASSESSABLE", 1)
    # GST 1,000,000 against bank 123,457: (1,000,000 - 123,457) / 1,000,000 = 8765.43 -> 8765 bp,
    # beyond 2 x 1000 bp tolerance -> HIGH; the bank is below GST
    assert (mismatch.code, mismatch.severity, mismatch.params["ratio_bp"]) == (
        "GST_BANK_MISMATCH",
        Severity.HIGH,
        8765,
    )
    assert mismatch.params["direction"] == "BANK_BELOW_GST"
    assert out.messages == () and out.llm_calls == ()
    # one ratio over the April window: 123,457 / 1,000,000 = 0.123457 -> 0.1235 (half-even)
    (ratio,) = out.metrics
    assert (ratio.code, ratio.period.label, ratio.status, ratio.value, ratio.unit) == (
        RATIO,
        "2026-04-01..2026-04-30",
        MetricStatus.OK,
        Decimal("0.1235"),
        "RATIO",
    )
    assert ratio.agent is ME and ratio.formula_id == RATIO and ratio.input_ev_ids
    assert StoreCaseReader(conn, case_id=sc.CASE_ID, run_no=sc.RUN_NO).metrics() == (ratio,)


def test_t_fra_05_statement_without_gst_still_writes_the_ratio(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(),), statement_evidence=True)
    out = run(conn, clock)
    assert (out.status, out.missing) == (
        AgentStatus.INCONCLUSIVE,
        ("GST_RETURN", "MULTIHOP_NOT_ASSESSABLE"),
    )
    (ratio,) = ratios(out.metrics)
    assert (ratio.status, ratio.value, ratio.inconclusive_reason) == (
        MetricStatus.INCONCLUSIVE,
        None,
        "INSUFFICIENT_PERIOD",
    )
    assert ratio.input_ev_ids == (sc.statement().doc_ev_id,)  # the statement that shows it


def test_t_fra_07_every_scenario_writes_one_ratio_and_a_replay_writes_nothing() -> None:
    expected = {
        "A_clean": (MetricStatus.OK, Decimal("1.0169"), None),
        # W2-SW-13 (generator 0.4.0): B has its quarterly return; 29,002,022 / 23,600,000
        "B_circular": (MetricStatus.OK, Decimal("1.2289"), None),
        "B_circular_single_account": (MetricStatus.INCONCLUSIVE, None, "INSUFFICIENT_PERIOD"),
        "C_hidden_instruction": (MetricStatus.OK, Decimal("1.0169"), None),
    }
    assert set(expected) == set(_BUILDERS)  # a new scenario must be added here
    for scenario, want in expected.items():
        conn = connect_and_migrate(":memory:")
        try:
            ctx, inp = scenario_context(conn, GraphClock(), scenario)
            first = agent.run(ctx, inp)
            (ratio,) = ratios(first.metrics)
            assert (ratio.status, ratio.value, ratio.inconclusive_reason) == want, scenario
            bundle, _label = _BUILDERS[scenario](1)
            applicant = [s for s in bundle.bank_statements if s.holder_role == "APPLICANT"]
            window = (min(s.period_start for s in applicant), max(s.period_end for s in applicant))
            assert (ratio.period.start, ratio.period.end) == window, scenario
            audit_rows = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
            second = agent.run(ctx, inp)  # a replay (and, for the stub, a re-check round)
            assert second.metrics == first.metrics, scenario
            assert replaced_events(conn) == 0, scenario
            assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audit_rows
            assert ratios(ctx.case.metrics()) == [ratio], scenario
        finally:
            conn.close()


def test_t_fra_07b_bank_side_equals_cash_flow_monthly_turnover(conn: sqlite3.Connection) -> None:
    # board 7.1 (2): raw business credits. Scenario A's GST is one FY return covering all 12
    # full bank months, so the ratio's bank side is the sum of Cash-Flow's MONTHLY_TURNOVER.
    ctx, inp = scenario_context(conn, GraphClock(), "A_clean", AgentName.CASH_FLOW)
    cf = cash_flow.run(ctx, inp)
    turnover = sum(cast(int, m.value) for m in cf.metrics if m.code == "MONTHLY_TURNOVER")
    bundle, _label = _BUILDERS["A_clean"](1)
    (ret,) = bundle.gst_returns
    assert ret.taxable_outward_paise is not None and ret.cgst_paise and ret.sgst_paise
    gst = ret.taxable_outward_paise + ret.cgst_paise + ret.sgst_paise
    assert (turnover, gst) == (119_997_070, 118_000_000)
    fr = agent.plan(
        agent.CaseInputs(tuple(bundle.bank_statements), tuple(bundle.gst_returns), frozenset()),
        bundle.case_id,
        1,
    )
    assert fr.ratio is not None
    assert fr.ratio.value == (Decimal(turnover) / Decimal(gst)).quantize(Decimal("0.0001"))


def test_t_fra_08_gst_side_zero_is_inconclusive_not_zero(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    zero = gst_with(taxable_outward_paise=0, igst_paise=0, cgst_paise=0, sgst_paise=0)
    sc.seed(conn, clock, statements=(sc.statement(),), gst=(zero,), statement_evidence=True)
    (ratio,) = ratios(run(conn, clock).metrics)
    assert (ratio.status, ratio.value, ratio.inconclusive_reason) == (
        MetricStatus.INCONCLUSIVE,
        None,
        "ZERO_DENOMINATOR",
    )


def test_t_fra_09_unit_anomaly_still_writes_the_ratio(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    lakh_slip = gst_with(taxable_outward_paise=1_235)  # bank 123,457: about 100x, in the band
    sc.seed(conn, clock, statements=(sc.statement(),), gst=(lakh_slip,), statement_evidence=True)
    (ratio,) = ratios(run(conn, clock).metrics)
    assert (ratio.status, ratio.value) == (MetricStatus.OK, Decimal("99.9652"))
    bank = applicant_bank((sc.statement(),), frozenset())
    assert bank is not None
    result = reconcile_gst_bank(bank.months, bank.coverage.full_months, [lakh_slip], bank.window)
    assert result.ratio.comparison is not None
    assert result.ratio.comparison.status is ReconStatus.UNIT_ANOMALY


# ------------------------------------------------------------------------------ no ratio


def test_t_fra_02_input_violation_fails_closed_without_raising(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(row_statement_id="STMT-OTHER"),))
    out = run(conn, clock)
    assert out.status is AgentStatus.FAILED
    # contracts 0.2.3 (N4): the statement_id/account_holder_key cross-row check now also runs
    # when StoreCaseReader rehydrates the row, so this fails one layer earlier than the kernel
    # adapter's own FinanceInputError — still fail-closed, just a different code (follow-up
    # noted in docs/contracts/decisions/0.2.3-checklist.md).
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("AGENT_INTERNAL", "ValidationError", True)
    ]
    sc.assert_nothing_written(conn, out)


def test_t_fra_02b_case_level_violation_reaches_the_kernel_check(conn: sqlite3.Connection) -> None:
    # Added for contracts 0.2.3: since N4 the mismatched row above fails at the store read, so
    # this case (same row ev ids in two valid statements) keeps the kernel's own fail-closed path
    # (contract_adapter.case_rows -> FinanceInputError -> FINANCE_INPUT, not retryable) tested.
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(), sc.same_rows_other_statement()))
    out = run(conn, clock)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("FINANCE_INPUT", "FinanceInputError", False)
    ]
    sc.assert_nothing_written(conn, out)


def test_t_fra_03_nothing_uploaded(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock)
    out = run(conn, clock)
    assert (out.status, out.missing) == (
        AgentStatus.INCONCLUSIVE,
        ("BANK_STATEMENT", "GST_RETURN"),
    )
    sc.assert_nothing_written(conn, out)  # no window, so no RANGE ratio (invariant point 4)


def test_t_fra_04_output_carries_no_narration_or_amount(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(row_statement_id="X-1"),))
    dumped = run(conn, clock).model_dump_json()
    assert "SECRET" not in dumped and str(sc.SECRET_AMOUNT) not in dumped


def test_t_fra_06_store_failure_is_reported_not_raised(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(),))
    ctx = sc.context(conn, clock, ME)
    conn.close()  # every read now fails inside the store
    out = agent.run(ctx, sc.agent_input(ME))
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.retryable) for e in out.errors] == [("AGENT_INTERNAL", True)]
    assert out.findings == () and out.metrics == ()


class _FailingWriter:
    """Fails on the write after ``after`` successful ones; records the codes it wrote."""

    def __init__(self, inner: StoreAgentWriter, after: int) -> None:
        self.inner, self.left = inner, after
        self.written: list[str] = []

    def write_metric(self, metric: Metric) -> None:
        if self.left == 0:
            raise sqlite3.OperationalError("database is locked")
        self.left -= 1
        self.inner.write_metric(metric)
        self.written.append(metric.code)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


OTHER_CODES = ("GST_TURNOVER", "ITR_TO_GST_RATIO", "FS_TO_GST_RATIO")


def _with_records() -> Any:
    """A ``plan`` that adds three other records before the ratio (as the real agent will)."""
    real = agent.plan

    def planned(inputs: agent.CaseInputs, case_id: str, run_no: int, **kw: Any) -> agent.Plan:
        built = real(inputs, case_id, run_no, **kw)
        assert built.ratio is not None
        records = tuple(
            built.ratio.model_copy(update={"metric_id": f"MET-TEST-{k}", "code": code})
            for k, code in enumerate(OTHER_CODES)
        )
        return replace(built, records=records)

    return planned


@pytest.mark.parametrize("after", [0, 1, 2, 3])
def test_t_fra_12_ratio_is_written_last_and_a_partial_write_leaves_none(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch, after: int
) -> None:
    clock = FakeClock()
    sc.seed(
        conn, clock, statements=(sc.statement(),), gst=(sc.gst_return(),), statement_evidence=True
    )
    monkeypatch.setattr(agent, "plan", _with_records())
    ctx = sc.context(conn, clock, ME)
    failing = _FailingWriter(cast(StoreAgentWriter, ctx.out), after)
    out = agent.run(replace(ctx, out=cast(Any, failing)), sc.agent_input(ME))
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("STORE_WRITE", "OperationalError", True)
    ]
    assert out.metrics == ()
    assert failing.written == list(OTHER_CODES[:after])
    assert ratios(ctx.case.metrics()) == []  # the run is not finished, so no ratio
    retry = agent.run(ctx, sc.agent_input(ME))  # the retry writes the same ids
    assert [m.code for m in retry.metrics] == [*OTHER_CODES, RATIO]
    assert len(ratios(ctx.case.metrics())) == 1
    assert replaced_events(conn) == 0


def test_t_fra_13_contract_violation_writes_nothing(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock()
    sc.seed(
        conn, clock, statements=(sc.statement(),), gst=(sc.gst_return(),), statement_evidence=True
    )
    monkeypatch.setattr(agent, "metric_id", lambda *_args: "!")
    out = run(conn, clock)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("RECORD_CONTRACT", "ValidationError", False)
    ]
    sc.assert_nothing_written(conn, out)


def test_t_fra_14_programmer_error_is_reported_not_raised(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock()
    sc.seed(
        conn, clock, statements=(sc.statement(),), gst=(sc.gst_return(),), statement_evidence=True
    )

    def boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("bug")

    monkeypatch.setattr(agent, "reconcile_gst_bank", boom)
    out = run(conn, clock)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("AGENT_INTERNAL", "RuntimeError", False)
    ]
    sc.assert_nothing_written(conn, out)


# ------------------------------------------------------------------------------ static checks


def test_t_fra_10_configuration_equals_app_yaml() -> None:
    config = yaml.safe_load((REPO / "config" / "app.yaml").read_text(encoding="utf-8"))
    recon = config["recon"]
    assert agent.DEFAULT_CONFIG.tolerance_bp == recon["tolerance_bp"]
    assert agent.DEFAULT_CONFIG.unit_anomaly_band_bp == recon["unit_anomaly_band_bp"]
    assert agent.DEFAULT_CONFIG.window_dress_last_days == recon["window_dress_last_days"]
    assert (
        agent.DEFAULT_CONFIG.window_dress_inflow_share_bp == recon["window_dress_inflow_share_bp"]
    )


def test_t_fra_11_agent_imports_only_contracts_kernel_and_ports() -> None:
    tree = ast.parse(Path(agent.__file__).read_text(encoding="utf-8"))
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        alias.name for n in ast.walk(tree) if isinstance(n, ast.Import) for alias in n.names
    }
    saakshya = {m for m in imported if m.startswith("saakshya.")}
    assert saakshya, "expected saakshya imports"
    for module in saakshya:
        assert module.startswith(("saakshya.contracts", "saakshya.kernel")), module


def test_t_fra_15_plan_is_pure() -> None:
    bundle, _label = _BUILDERS["A_clean"](1)
    inputs = agent.CaseInputs(
        tuple(bundle.bank_statements), tuple(reversed(bundle.gst_returns)), frozenset()
    )
    first = agent.plan(inputs, bundle.case_id, 1)
    assert first == agent.plan(inputs, bundle.case_id, 1)  # deterministic, no store, no clock
    assert first.metrics == (first.ratio,) and first.records == ()


class _CountingClock:
    """FakeClock that raises on the calls listed in ``fail_on`` (1-based) and counts calls."""

    def __init__(self, fail_on: frozenset[int] = frozenset()) -> None:
        self.inner, self.fail_on, self.calls = FakeClock(), fail_on, 0

    def now(self) -> Any:
        self.calls += 1
        if self.calls in self.fail_on:
            raise RuntimeError("clock")
        return self.inner.now()


def _clock_run(conn: sqlite3.Connection, clock: _CountingClock) -> AgentOutput:
    sc.seed(
        conn,
        FakeClock(),
        statements=(sc.statement(),),
        gst=(sc.gst_return(),),
        statement_evidence=True,
    )
    ctx = sc.context(conn, cast(FakeClock, clock), ME)
    return agent.run(ctx, sc.agent_input(ME))


def test_t_fra_16_a_failing_clock_never_makes_run_raise() -> None:
    # Nikhil's follow-up to W2-SW-04: the clock reads sit inside the try
    counting = _CountingClock()
    with closing(connect_and_migrate(":memory:")) as conn:
        normal = _clock_run(conn, counting)
    assert normal.status is AgentStatus.INCONCLUSIVE and counting.calls >= 2
    with closing(connect_and_migrate(":memory:")) as conn:
        at_start = _clock_run(conn, _CountingClock(frozenset({1})))
        assert at_start.status is AgentStatus.FAILED
        assert [(e.code, e.message, e.retryable) for e in at_start.errors] == [
            ("AGENT_INTERNAL", "RuntimeError", True)
        ]
        sc.assert_nothing_written(conn, at_start)
    with closing(connect_and_migrate(":memory:")) as conn:
        at_end = _clock_run(conn, _CountingClock(frozenset({counting.calls})))
        assert (at_end.status, at_end.metrics, at_end.duration_ms) == (
            AgentStatus.INCONCLUSIVE,
            normal.metrics,
            0,
        )
