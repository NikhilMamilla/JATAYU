"""Cash-Flow agent (real, W2-SW-03) through the real store (cashflow_design.md section 9).

T-CFA-01 contract-valid, honest output; T-CFA-02 golden values on the synthetic scenarios (the
same numbers as the independent hand values of the dry run, scenario_dryrun.md); T-CFA-03 a
replay writes nothing new; T-CFA-04/-04b/-05/-06/-07 failure paths (kept from the stub, error
code ``STUB_INTERNAL`` renamed ``AGENT_INTERNAL``); T-CFA-08 a contract violation writes nothing;
T-CFA-09 a store write failure is reported; T-CFA-10 the configuration equals config/app.yaml;
T-CFA-11 the agent imports no store, llm, ingestion or orchestrator module; T-CFA-12 the
Cash-Flow half of A6/A9 holds on every scenario (the new test next to T-A69-01, board 7.1 (3)).
W2-SW-10: T-CFA-16 ``MONTH_END_SPIKE_RATIO`` on scenario A's real statement; T-CFA-17
``INFLOW_CONCENTRATION`` through the real policy engine and rule ``POL-CON-001`` (PASS, FAIL,
UNKNOWN).
"""

from __future__ import annotations

import ast
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest
import yaml
from synthetic.generator.cli import _BUILDERS
from tests.finance import store_case as sc
from tests.orchestrator.conftest import seed_case_from_bundle
from tests.store.conftest import FakeClock

from saakshya.agents.cash_flow import agent
from saakshya.contracts.agent_io import AgentContext, AgentInput, AgentOutput, Budget
from saakshya.contracts.audit import AuditAction
from saakshya.contracts.enums import AgentName, AgentStatus, MetricStatus
from saakshya.contracts.metrics import Metric
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.ports import AgentFn
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.registry import KernelFormulaPort
from saakshya.kernel.policy.engine import evaluate_rule
from saakshya.kernel.policy.loader import load_policy_from_text
from saakshya.store import lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos.evidence import StoreEvidenceResolver

pytestmark = pytest.mark.unit
ME = AgentName.CASH_FLOW
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def run(conn: sqlite3.Connection, clock: FakeClock) -> AgentOutput:
    fn: AgentFn = agent.run  # mypy: the agent has the AgentFn shape
    return fn(sc.context(conn, clock, ME), sc.agent_input(ME))


# ------------------------------------------------------------------------------ scenario harness


def scenario_context(
    conn: sqlite3.Connection, clock: FakeClock, scenario: str
) -> tuple[AgentContext, AgentInput]:
    bundle, _label = _BUILDERS[scenario](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    lifecycle.begin_run(conn, clock, case_id, 1, policy_hash="a" * 64, request_id="req-1")
    resolver = StoreEvidenceResolver(conn)
    ctx = AgentContext(
        case=StoreCaseReader(conn, case_id=case_id, run_no=1),
        out=StoreAgentWriter(conn, clock, resolver, case_id=case_id, run_no=1, agent=ME),
        clock=clock,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=120),
        llm=cast(Any, sc.ExplodingLLM()),
        resolver=resolver,
        formulas=KernelFormulaPort(),
        policy=cast(Any, object()),
    )
    inp = AgentInput(
        case_id=case_id,
        run_id=f"RUN-{case_id}-0001",
        run_no=1,
        agent=ME,
        correlation_id="corr-1",
        policy_hash="a" * 64,
        budget=Budget(max_tokens=0, max_llm_calls=0, max_wall_s=120),
        attempt=1,
    )
    return ctx, inp


def headline(out: AgentOutput) -> dict[str, tuple[str, object, str | None]]:
    """code -> (status, value, reason) for the RANGE and FY metrics of one run."""
    return {
        m.code: (m.status.value, m.value, m.inconclusive_reason)
        for m in out.metrics
        if m.period.kind != "MONTH"
    }


def replaced_events(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM audit_log WHERE action = ?", (AuditAction.RECORD_REPLACED.value,)
    ).fetchone()
    return int(row[0])


# ------------------------------------------------------------------------------ happy paths


def test_t_cfa_01_real_output_is_contract_valid_and_written(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    ctx, inp = scenario_context(conn, clock, "A_clean")
    out = agent.run(ctx, inp)  # ExplodingLLM: any use of ctx.llm fails the test
    assert agent.IS_STUB is False
    assert AgentOutput.model_validate_json(out.model_dump_json()) == out
    assert (out.status, out.missing, out.errors) == (AgentStatus.OK, (), ())
    stored = {m.metric_id: m for m in ctx.case.metrics() if m.agent == ME}
    assert stored == {m.metric_id: m for m in out.metrics}
    # 12 months x (4 flows + EMI + MONTH_END_SPIKE_RATIO) + 11 RANGE + 3 FY (W2-SW-10 added
    # the 12 monthly MONTH_END_SPIKE_RATIO and the RANGE INFLOW_CONCENTRATION: 71 -> 84; W2-SW-14
    # adds FY CFADS_ANNUAL and DEBT_SERVICE_ANNUAL: 84 -> 86)
    assert len(out.metrics) == 86
    for metric in out.metrics:
        if metric.status is not MetricStatus.INCONCLUSIVE:
            assert metric.input_ev_ids, metric.code  # every number cites its evidence


def test_t_cfa_02_scenario_a_golden_values(conn: sqlite3.Connection) -> None:
    # every value below is also an independent hand value in scenario_dryrun.md (seed 1)
    out = agent.run(*scenario_context(conn, FakeClock(), "A_clean"))
    assert headline(out) == {
        "TOTAL_INFLOW": ("OK", 119_997_070, None),
        "TOTAL_OUTFLOW": ("OK", 41_999_684, None),
        "NET_INFLOW": ("OK", 77_997_386, None),
        "CASH_DEPOSIT_SHARE": ("OK", 0, None),
        "BOUNCE_COUNT": ("OK", 0, None),
        "MONTHS_COVERED": ("OK", 12, None),
        "AVG_MONTHLY_TURNOVER": ("OK", 9_999_756, None),  # 119,997,070 / 12, half-up
        "ABB": ("OK", 91_872_213, None),
        "EMI_OUTFLOW": ("OK", 0, None),  # the generator plants no loan instalments
        "DSCR_BANK_PROXY": ("INCONCLUSIVE", None, "ZERO_DENOMINATOR"),
        "DSCR": ("OK", Decimal("3.3333"), None),
        # generator 0.7.0: A's sales credits name five buyers. A LOWER BOUND: the label's true top
        # share is 0.4167 (ZORVEX 50,000,536 of 119,997,070 paise), but TYPO, P LTD and CITY TAIL
        # variants of that buyer do not merge, so the grouped top is 0.3334 (see the variant table)
        "INFLOW_CONCENTRATION": ("OK", Decimal("0.3334"), None),
        # CCR-006: 120,000,000 + 30,000,000 + 50,000,000 and 50,000,000 + 10,000,000 (= DSCR's sides)
        "CFADS_ANNUAL": ("OK", 200_000_000, None),
        "DEBT_SERVICE_ANNUAL": ("OK", 60_000_000, None),
    }
    (dscr,) = [m for m in out.metrics if m.code == "DSCR"]
    assert dscr.period.label == "FY2025-26"
    # DSCR cites the evidence of all four inputs since the generator batch (W2-SW-12) added the
    # F id for current maturities (R-SW-05)
    (fs,) = _BUILDERS["A_clean"](1)[0].financial_statements
    inputs = (
        "profit_after_tax_paise",
        "depreciation_paise",
        "finance_cost_paise",
        "current_maturities_ltd_paise",
    )
    cited = {fs.field_ev_ids[name] for name in inputs}
    assert set(dscr.input_ev_ids) == cited and len(dscr.input_ev_ids) == 4


def test_t_cfa_02b_scenario_b_is_partial_and_dscr_comes_from_its_own_financials(
    conn: sqlite3.Connection,
) -> None:
    # generator 0.6.0: B carries the applicant's financial statements (A's values), so the
    # statement-based figures are A's; every bank-based figure below is unchanged
    out = agent.run(*scenario_context(conn, FakeClock(), "B_circular"))
    assert (out.status, out.missing) == (AgentStatus.OK, ())
    assert headline(out) == {
        "TOTAL_INFLOW": ("PARTIAL", 29_002_022, None),
        "TOTAL_OUTFLOW": ("PARTIAL", 13_399_548, None),
        "NET_INFLOW": ("PARTIAL", 15_602_474, None),
        "CASH_DEPOSIT_SHARE": ("PARTIAL", 0, None),
        "BOUNCE_COUNT": ("PARTIAL", 0, None),
        "MONTHS_COVERED": ("OK", 3, None),
        "AVG_MONTHLY_TURNOVER": ("PARTIAL", 9_667_341, None),
        "ABB": ("PARTIAL", 27_980_329, None),
        "EMI_OUTFLOW": ("PARTIAL", 0, None),
        "DSCR_BANK_PROXY": ("INCONCLUSIVE", None, "ZERO_DENOMINATOR"),
        "DSCR": ("OK", Decimal("3.3333"), None),  # was INCONCLUSIVE NO_FINANCIALS; A's value
        # hand (generator 0.7.0): the top buyer, ZORVEX TEXTILES, sent Rs 80,023.64 of Rs 2,90,020.22
        # credits = 8,002,364 / 29,002,022 = 0.275929..., rounded up to 4 dp; B names its buyers
        # exactly or by spacing and case only, so nothing splits and this equals the label's share
        "INFLOW_CONCENTRATION": ("PARTIAL", Decimal("0.2760"), None),
        "CFADS_ANNUAL": ("OK", 200_000_000, None),  # was INCONCLUSIVE NO_FINANCIALS; A's value
        "DEBT_SERVICE_ANNUAL": ("OK", 60_000_000, None),  # was INCONCLUSIVE NO_FINANCIALS
    }
    # 3 months x 6 + 11 RANGE + 3 FY (W2-SW-10: 26 -> 30; W2-SW-14, CFADS and debt service: 32)
    assert len(out.metrics) == 32


def test_t_cfa_02c_related_statements_and_document_text_do_not_move_numbers(
    conn: sqlite3.Connection,
) -> None:
    b = agent.run(*scenario_context(conn, FakeClock(), "B_circular"))
    other = connect_and_migrate(":memory:")
    try:
        single = agent.run(*scenario_context(other, FakeClock(), "B_circular_single_account"))
        assert headline(single) == headline(b)  # related-party statements feed Fraud only
    finally:
        other.close()
    a_conn = connect_and_migrate(":memory:")
    c_conn = connect_and_migrate(":memory:")
    try:
        a = agent.run(*scenario_context(a_conn, FakeClock(), "A_clean"))
        c = agent.run(*scenario_context(c_conn, FakeClock(), "C_hidden_instruction"))
        # the hidden instruction changes no number; C names its buyers on A's schedule exactly
        assert headline(c) == headline(a)
    finally:
        a_conn.close()
        c_conn.close()


def test_t_cfa_03_replay_writes_nothing_new(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    ctx, inp = scenario_context(conn, clock, "A_clean")
    first = agent.run(ctx, inp)
    audit_rows = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    second = agent.run(ctx, inp)
    assert second.metrics == first.metrics  # same ids, same values
    assert replaced_events(conn) == 0
    assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == audit_rows
    assert len(ctx.case.metrics()) == len(first.metrics)


def test_t_cfa_12_cash_flow_half_of_a6_a9_on_every_scenario() -> None:
    for scenario in sorted(_BUILDERS):
        conn = connect_and_migrate(":memory:")
        try:
            out = agent.run(*scenario_context(conn, FakeClock(), scenario))
            for code in ("ABB", "BOUNCE_COUNT", "CASH_DEPOSIT_SHARE", "MONTHS_COVERED"):
                found = [m for m in out.metrics if m.code == code and m.period.kind == "RANGE"]
                assert len(found) == 1, (scenario, code)
            assert len([m for m in out.metrics if m.code == "DSCR" and m.period.kind == "FY"]) == 1
            ids = [m.metric_id for m in out.metrics]
            assert len(ids) == len(set(ids)), scenario
        finally:
            conn.close()


# ------------------------------------------------------------------------------ failure paths


def test_t_cfa_04_input_violation_fails_closed_without_raising(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(row_statement_id="STMT-OTHER"),))
    out = run(conn, clock)
    assert out.status is AgentStatus.FAILED
    # contracts 0.2.3 (N4): the row's statement_id check runs when StoreCaseReader rehydrates
    # the row, one layer before the kernel adapter's own FinanceInputError; still fail-closed.
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("AGENT_INTERNAL", "ValidationError", True)
    ]
    sc.assert_nothing_written(conn, out)


def test_t_cfa_04b_case_level_violation_reaches_the_kernel_check(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(), sc.same_rows_other_statement()))
    out = run(conn, clock)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("FINANCE_INPUT", "FinanceInputError", False)
    ]
    sc.assert_nothing_written(conn, out)


def test_t_cfa_05_no_statement_is_inconclusive_and_missing(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock)
    out = run(conn, clock)
    assert (out.status, out.missing) == (
        AgentStatus.INCONCLUSIVE,
        ("BANK_STATEMENT", "FINANCIAL_STATEMENTS"),
    )
    sc.assert_nothing_written(conn, out)  # no DSCR either: no window to anchor it


def test_t_cfa_06_failure_output_carries_no_narration_or_amount(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(), sc.statement(row_statement_id="X-1")))
    out = run(conn, clock)  # duplicate statement id: a failure path
    assert out.status is AgentStatus.FAILED
    dumped = out.model_dump_json()
    assert "SECRET" not in dumped and str(sc.SECRET_AMOUNT) not in dumped


def test_t_cfa_07_store_failure_is_reported_not_raised(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    sc.seed(conn, clock, statements=(sc.statement(),))
    ctx = sc.context(conn, clock, ME)
    conn.close()  # every read now fails inside the store
    out = agent.run(ctx, sc.agent_input(ME))
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.retryable) for e in out.errors] == [("AGENT_INTERNAL", True)]
    assert out.metrics == () and out.findings == ()


def test_t_cfa_08_contract_violation_writes_nothing(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = FakeClock()
    ctx, inp = scenario_context(conn, clock, "A_clean")
    real = agent.metric_id

    def broken(case_id: str, run_no: int, code: str, period: Any) -> str:
        return "!" if code == "DSCR" else real(case_id, run_no, code, period)  # DSCR is built last

    monkeypatch.setattr(agent, "metric_id", broken)
    out = agent.run(ctx, inp)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("METRIC_CONTRACT", "ValidationError", False)
    ]
    assert out.metrics == () and ctx.case.metrics() == ()  # the 70 valid ones were not written


class _FailingWriter:
    def __init__(self, inner: StoreAgentWriter, after: int) -> None:
        self.inner, self.left = inner, after

    def write_metric(self, metric: Metric) -> None:
        if self.left == 0:
            raise sqlite3.OperationalError("database is locked")
        self.left -= 1
        self.inner.write_metric(metric)

    def __getattr__(self, name: str) -> Any:
        return getattr(self.inner, name)


def test_t_cfa_09_store_write_failure_is_reported_and_retry_is_safe(
    conn: sqlite3.Connection,
) -> None:
    clock = FakeClock()
    ctx, inp = scenario_context(conn, clock, "A_clean")
    failing = replace(ctx, out=cast(Any, _FailingWriter(cast(StoreAgentWriter, ctx.out), 5)))
    out = agent.run(failing, inp)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("STORE_WRITE", "OperationalError", True)
    ]
    assert len(ctx.case.metrics()) == 5  # written before the failure
    retry = agent.run(ctx, inp)  # the retry writes the same ids: the first 5 are no-ops
    assert retry.status is AgentStatus.OK
    assert len(ctx.case.metrics()) == len(retry.metrics)
    assert replaced_events(conn) == 0


def test_t_cfa_10_configuration_equals_app_yaml() -> None:
    config = yaml.safe_load((REPO / "config" / "app.yaml").read_text(encoding="utf-8"))
    cashflow = config["cashflow"]
    cfg = agent.DEFAULT_CONFIG
    assert cfg.required_months == cashflow["required_months"]
    assert cfg.bounce_lookback_months == cashflow["bounce_lookback_months"]
    assert cfg.emi_min_occurrences == cashflow["emi_min_occurrences"]
    assert cfg.emi_day_tolerance_days == cashflow["emi_day_tolerance_days"]
    assert cfg.emi_amount_tolerance_bp == cashflow["emi_amount_tolerance_bp"]
    assert cfg.month_end_last_days == config["recon"]["window_dress_last_days"]


def test_t_cfa_11_agent_imports_only_contracts_kernel_and_ports() -> None:
    source = Path(agent.__file__).read_text(encoding="utf-8")
    imported = {
        node.module or ""
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.ImportFrom)
    } | {
        alias.name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    saakshya = {m for m in imported if m.startswith("saakshya.")}
    assert saakshya, "expected saakshya imports"
    for module in saakshya:
        assert module.startswith(("saakshya.contracts", "saakshya.kernel")), module


def test_t_cfa_13_programmer_error_is_reported_not_raised(
    conn: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx, inp = scenario_context(conn, FakeClock(), "A_clean")

    def boom(*_args: object, **_kwargs: object) -> object:
        raise RuntimeError("bug")

    monkeypatch.setattr(agent, "detect_emi_series", boom)
    out = agent.run(ctx, inp)
    assert out.status is AgentStatus.FAILED
    assert [(e.code, e.message, e.retryable) for e in out.errors] == [
        ("AGENT_INTERNAL", "RuntimeError", False)
    ]
    assert ctx.case.metrics() == ()


def test_t_cfa_14_plan_is_pure_and_links_balance_breaks() -> None:
    bundle, _label = _BUILDERS["A_clean"](1)
    inputs = agent.CaseInputs(
        statements=tuple(bundle.bank_statements),
        financials=tuple(bundle.financial_statements),
        promoter_keys=frozenset(),
        balance_break_ids=("FND-BREAK-2", "FND-BREAK-1"),
    )
    first = agent.plan(inputs, bundle.case_id, 1)
    assert first == agent.plan(inputs, bundle.case_id, 1)  # deterministic, no store, no clock
    (abb,) = [m for m in first.metrics if m.code == "ABB"]
    assert abb.related_finding_ids == ("FND-BREAK-1", "FND-BREAK-2")
    assert first.status is AgentStatus.OK and first.missing == ()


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
    sc.seed(conn, FakeClock(), statements=(sc.statement(),), statement_evidence=True)
    return agent.run(sc.context(conn, cast(FakeClock, clock), ME), sc.agent_input(ME))


def test_t_cfa_15_a_failing_clock_never_makes_run_raise() -> None:
    # Nikhil's follow-up to W2-SW-04: the clock reads sit inside the try
    counting = _CountingClock()
    with closing(connect_and_migrate(":memory:")) as conn:
        normal = _clock_run(conn, counting)
    assert normal.status is not AgentStatus.FAILED and counting.calls >= 2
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
            normal.status,
            normal.metrics,
            0,
        )


# ------------------------------------------------------------------------------ W2-SW-10


def _a_with(names: dict[int, str], moves: dict[int, date]) -> agent.CaseInputs:
    """Scenario A's real statement with payer names set on some credits (by ``seq``) and some
    rows re-dated (seq order and date order stay the same); read as the agent reads a case.
    The generator's own buyer names (0.7.0) are cleared first, so the hand values below stay hand
    values: a credit is named only where ``names`` says so."""
    bundle, _ = _BUILDERS["A_clean"](1)
    (stmt,) = bundle.bank_statements
    rows = tuple(
        Transaction.model_validate(
            {
                **t.model_dump(),
                "counterparty_raw": names.get(t.seq) if t.direction == "CR" else t.counterparty_raw,
                "party_key": None if t.direction == "CR" else t.party_key,
                "txn_date": moves.get(t.seq, t.txn_date),
                "value_date": moves.get(t.seq, t.value_date),
            }
        )
        for t in stmt.transactions
    )
    statement = BankStatement.model_validate({**stmt.model_dump(), "transactions": rows})
    return agent.CaseInputs((statement,), bundle.financial_statements, frozenset(), ())


SHAKTI = ("SHAKTI TEXTILES PVT LTD", "M/S SHAKTI TEXTILES")  # one EXACT party, two spellings


def _concentration(inputs: agent.CaseInputs) -> Metric:
    (metric,) = [
        m for m in agent.plan(inputs, "CASE-X", 1).metrics if m.code == "INFLOW_CONCENTRATION"
    ]
    return metric


def test_t_cfa_16_month_end_spike_on_a_real_statement() -> None:
    # June's only credit (Rs 1,00,023.64, seq 4) moved to 29 Jun: all of June's credits fall in
    # its last 3 days (28-30 Jun) -> 10000 bp; the June debit moves to 30 Jun and never counts
    inputs = _a_with({}, {4: date(2025, 6, 29), 5: date(2025, 6, 30)})
    spikes = {
        m.period.label: m
        for m in agent.plan(inputs, "CASE-X", 1).metrics
        if m.code == "MONTH_END_SPIKE_RATIO"
    }
    assert len(spikes) == 12
    june = spikes["2025-06"]
    assert (june.unit, june.status, june.value) == ("BPS", MetricStatus.OK, 10_000)
    (stmt,) = inputs.statements
    assert june.input_ev_ids == (stmt.transactions[4].ev_id, stmt.doc_ev_id)
    others = {label: m.value for label, m in spikes.items() if label != "2025-06"}
    assert set(others.values()) == {0}  # every other credit is on the 5th


def test_t_cfa_17_inflow_concentration_feeds_pol_con_001() -> None:
    # The board's acceptance asks POL-CON-001 PASS/FAIL on scenario A. The agent's real metric on
    # A's real statement, with payer names set by hand (the generator's own are cleared, see
    # `_a_with`), goes through the real policy engine and the real rule from
    # config/policy/lending_policy_v1.yaml.
    text = (REPO / "config" / "policy" / "lending_policy_v1.yaml").read_text(encoding="utf-8")
    (rule,) = [r for r in load_policy_from_text(text).rules if r.rule_id == "POL-CON-001"]

    def judged(metric: Metric) -> str:
        facts = {"INFLOW_CONCENTRATION": metric.value}
        result = evaluate_rule(rule, facts, {"INFLOW_CONCENTRATION": metric.input_ev_ids})
        assert result.input_ev_ids == tuple(sorted(metric.input_ev_ids))  # the verdict cites rows
        return str(result.outcome)

    # PASS: Shakti Apr-Aug, Mehta Sep-Dec, Jan-Mar unnamed. Hand: 4,99,94,986 / 11,99,97,070
    # = 0.416635... -> 0.4167 (the five Shakti rows in two spellings merge EXACT)
    passing = {0: SHAKTI[0], 2: SHAKTI[1], 4: SHAKTI[0], 6: SHAKTI[1], 8: SHAKTI[0]}
    passing |= dict.fromkeys((10, 12, 14, 16), "MEHTA STEEL WORKS")
    low = _concentration(_a_with(passing, {}))
    assert (low.status, low.value, low.unit) == (MetricStatus.OK, Decimal("0.4167"), "RATIO")
    (stmt,) = _a_with(passing, {}).statements
    shakti = tuple(stmt.transactions[k].ev_id for k in (0, 2, 4, 6, 8))
    credits = tuple(t.ev_id for t in stmt.transactions if t.direction == "CR")
    # the top party's rows (numerator), then the other business credits (denominator), then
    # the statement
    others = tuple(e for e in credits if e not in shakti)
    assert low.input_ev_ids == (*shakti, *others, stmt.doc_ev_id)
    assert judged(low) == "PASS"

    # FAIL: Shakti Apr-Oct. Hand: 6,99,99,365 / 11,99,97,070 = 0.583342... -> 0.5834
    failing = {k: SHAKTI[k % 4 // 2] for k in (0, 2, 4, 6, 8, 10, 12)}
    high = _concentration(_a_with(failing, {}))
    assert high.value == Decimal("0.5834")
    assert judged(high) == "FAIL"

    # A with no payer named: the metric is INCONCLUSIVE, the fact absent, the rule UNKNOWN (WARN)
    unknown = _concentration(_a_with({}, {}))
    assert (unknown.status, unknown.value) == (MetricStatus.INCONCLUSIVE, None)
    assert judged(unknown) == "UNKNOWN"
