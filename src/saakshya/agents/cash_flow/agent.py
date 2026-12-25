"""Agent 2: Cash-Flow (real, Week 2, W2-SW-03). Design: docs/architecture/finance/cashflow_design.md.

Owner: Sathwik
Allowed imports: contracts, kernel, ports
Status: REAL (6 Dec 2026). Deterministic: every number comes from ``kernel/finance``; no LLM
(``ctx.llm`` is never touched).

One run, in this order (design note section 2):
1. read the case through ``ctx.case``: bank statements, financial statements, KYC packs and
   Intake's findings (``BALANCE_BREAK``, linked to ``ABB``);
2. the applicant's bank view (``kernel.finance.applicant``, shared with the Fraud agent so
   both use one business turnover): case-level checks (fail closed), APPLICANT rows only,
   overlapping statements of one account de-duplicated, credit classes (rules 1-6, then rule 7
   after bounce detection), coverage and monthly flows;
3. range flows, cash share, bounces, ABB, EMI series, the bank proxy and the FY ``DSCR``;
4. build every ``Metric`` in memory; only if all of them are contract-valid, write them
   through ``ctx.out`` (a contract violation writes nothing).

Metrics written (finance_design.md section 3). One each per run (A9): RANGE ``ABB``,
``BOUNCE_COUNT``, ``CASH_DEPOSIT_SHARE``, ``MONTHS_COVERED``, FY ``DSCR``. Also: MONTH and RANGE
``TOTAL_INFLOW``, ``TOTAL_OUTFLOW``, ``NET_INFLOW``; MONTH ``MONTHLY_TURNOVER``; MONTH (full
months) and RANGE ``EMI_OUTFLOW``; RANGE ``AVG_MONTHLY_TURNOVER`` and ``DSCR_BANK_PROXY``;
MONTH ``MONTH_END_SPIKE_RATIO`` (BPS, 2.14) and RANGE ``INFLOW_CONCENTRATION`` (RATIO, 2.16),
both W2-SW-10. FY ``CFADS_ANNUAL`` and ``DEBT_SERVICE_ANNUAL`` (PAISE, one each per run, CCR-006,
W2-SW-14): ``DSCR``'s two sides from the same statement, next to it. On a re-check only: RANGE
``TOTAL_INFLOW_ADJ`` (2.8, below).

Periods: ``ABB``, ``CASH_DEPOSIT_SHARE``, ``MONTHS_COVERED`` and the range flows use the
applicant statement window; ``AVG_MONTHLY_TURNOVER``, ``EMI_OUTFLOW`` and ``DSCR_BANK_PROXY`` the
full months covered (the window if there is none); ``BOUNCE_COUNT`` its look-back window.

Evidence: every bank metric cites the rows it was computed from plus the applicant statements'
``doc_ev_id`` (so a count of 0 or a month without rows still cites the statement that shows it).
``DSCR`` cites the financial-statement field ids.

Statuses: a RANGE bank metric is PARTIAL with fewer than ``required_months`` full months or a
gap month (``cashflow.coverage_status``); ``MONTHS_COVERED`` is a plain count and always OK. The
agent is ``inconclusive`` when there is no applicant statement, or when one of the five A9
metrics is INCONCLUSIVE (scenario B: no financial statements, so ``DSCR`` NO_FINANCIALS);
otherwise ``ok``. ``missing`` names ``BANK_STATEMENT`` and ``FINANCIAL_STATEMENTS`` when absent.

Re-check (design note section 7; R-SW-04): when the graph re-routes Fraud's ``REQUEST_RECHECK``,
``inputs_ref`` carries ``recheck_message_id`` and ``recheck_ev_ids`` (comma-separated). The run
then also writes one RANGE ``TOTAL_INFLOW_ADJ`` over the applicant window: business credits
minus exactly those ids (``cashflow.total_inflow_adjusted``), citing the business credits that
stay and the statements (a message id is not an evidence id, so it is not cited). Every other
metric is the same id and value as the first pass. Fail closed: an id that is not a credit of the
applicant's rows, or only one of the two keys, makes ``TOTAL_INFLOW_ADJ`` INCONCLUSIVE
(``MISSING_INPUT``; the contract has no ``RECHECK_BAD_EVIDENCE`` reason) with the ``AgentError``
``RECHECK_BAD_EVIDENCE``, and the agent INCONCLUSIVE; an id is never silently skipped.

Rows in doubt (decision 99): when Intake named rows that do not add up, ``inputs_ref`` carries
``doubt_message_id`` and ``doubt_ev_ids``. The run then also adds up the money in without those rows and
answers the Challenger in one message. No metric changes. Rows outside the applicant's own statement are said
and leave the total alone.

Config: the values below equal ``config/app.yaml`` ``cashflow.*`` and a test pins them (agents
get no config port yet).

``run`` never raises. Errors carry an exception class name only, never a narration, a name, an
amount or exception text (pydantic and sqlite messages can echo input values).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final, Literal

from pydantic import ValidationError

from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, MessageKind, MetricStatus, Severity
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric, MetricUnit
from saakshya.contracts.money import format_inr
from saakshya.contracts.parsed import BankStatement, FinancialStatements
from saakshya.contracts.period import Period
from saakshya.contracts.ports import CaseReader
from saakshya.kernel.finance import contract_adapter
from saakshya.kernel.finance.applicant import applicant_bank
from saakshya.kernel.finance.balances import average_daily_balance
from saakshya.kernel.finance.bounces import bounce_count
from saakshya.kernel.finance.cashflow import (
    CreditClass,
    avg_monthly_turnover,
    cash_deposit_share,
    coverage_status,
    inflow_concentration,
    is_cash,
    month_end_spikes,
    monthly_flows,
    range_flows,
    total_inflow_adjusted,
)
from saakshya.kernel.finance.dscr import (
    cfads_and_debt_service,
    dscr_bank_proxy,
    dscr_from_financials,
    fallback_fy_start,
)
from saakshya.kernel.finance.emi import detect_emi_series, emi_outflow
from saakshya.kernel.finance.numeric import FinanceInputError, Inconclusive, InconclusiveReason
from saakshya.kernel.finance.periods import range_period
from saakshya.kernel.recon.parties import resolve_parties

IS_STUB: Final = False
AGENT: Final = AgentName.CASH_FLOW
FORMULA_VERSION: Final = 1
MISSING_STATEMENT: Final = "BANK_STATEMENT"
MISSING_FINANCIALS: Final = "FINANCIAL_STATEMENTS"
ANSWER_CODE: Final = "RECHECK_ANSWER"
ERROR_FINANCE_INPUT: Final = "FINANCE_INPUT"
ERROR_CONTRACT: Final = "METRIC_CONTRACT"
ERROR_WRITE: Final = "STORE_WRITE"
ERROR_INTERNAL: Final = "AGENT_INTERNAL"
ERROR_MESSAGE: Final = "MESSAGE_NOT_WRITTEN"
ERROR_RECHECK: Final = "RECHECK_BAD_EVIDENCE"
RECHECK_MESSAGE_ID_KEY: Final = "recheck_message_id"
RECHECK_EV_IDS_KEY: Final = "recheck_ev_ids"
DOUBT_ANSWER_CODE: Final = "ROW_IN_DOUBT_ANSWER"
DOUBT_MESSAGE_ID_KEY: Final = "doubt_message_id"
DOUBT_EV_IDS_KEY: Final = "doubt_ev_ids"
"""``inputs_ref`` keys of a re-check and of rows in doubt (``orchestrator.loop``; agents may not import it, so a test
keeps them equal)."""
PROMOTER_ROLES: Final = frozenset({"DIRECTOR", "PROMOTER", "PARTNER", "PROPRIETOR"})
"""KYC related-person roles whose money in is promoter capital (design note 2.7 rule 6)."""
BALANCE_BREAK: Final = "BALANCE_BREAK"
A9_RANGE: Final = frozenset({"ABB", "BOUNCE_COUNT", "CASH_DEPOSIT_SHARE", "MONTHS_COVERED"})

KernelStatus = Literal["OK", "PARTIAL", "INCONCLUSIVE"]
Value = int | Decimal | Inconclusive


@dataclass(frozen=True, slots=True)
class CashFlowConfig:
    """``config/app.yaml`` ``cashflow.*`` (pinned by T-CFA-10)."""

    required_months: int = 12
    bounce_lookback_months: int = 6
    emi_min_occurrences: int = 3
    emi_day_tolerance_days: int = 3
    emi_amount_tolerance_bp: int = 200
    month_end_last_days: int = 3
    """``recon.window_dress_last_days`` (one value: the Fraud agent's window-dressing check
    reads the same last N days, finance design 2.14)."""


DEFAULT_CONFIG: Final = CashFlowConfig()


def metric_id(case_id: str, run_no: int, code: str, period: Period) -> str:
    """Deterministic id (design note 5): a replay writes the same id, so the store sees a no-op."""
    key = f"{case_id}|{run_no}|{code}|{period.label}|*|{code}|{FORMULA_VERSION}"
    return "MET-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:40]


def _unique(ev_ids: Iterable[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(ev_ids))


def _partial_if_any(*statuses: KernelStatus) -> KernelStatus:
    """PARTIAL if any status is PARTIAL. INCONCLUSIVE needs no rule here: ``_Metrics.add`` makes a
    metric INCONCLUSIVE whenever its value is an ``Inconclusive``, whatever status is passed."""
    return "PARTIAL" if "PARTIAL" in statuses else "OK"


class _Metrics:
    """Builds the run's metrics in memory (nothing is written here)."""

    def __init__(self, case_id: str, run_no: int) -> None:
        self.case_id = case_id
        self.run_no = run_no
        self.items: list[Metric] = []

    def add(
        self,
        code: str,
        unit: MetricUnit,
        period: Period,
        value: Value,
        status: KernelStatus,
        ev_ids: Iterable[str],
        related: Sequence[str] = (),
    ) -> Metric:
        if isinstance(value, Inconclusive):
            final = MetricStatus.INCONCLUSIVE
            stored: int | Decimal | None = None
            reason = contract_adapter.METRIC_REASON[value.reason]
        else:
            final = MetricStatus.PARTIAL if status == "PARTIAL" else MetricStatus.OK
            stored, reason = value, None
        metric = Metric(
            metric_id=metric_id(self.case_id, self.run_no, code, period),
            code=code,
            value=stored,
            unit=unit,
            formula_id=code,
            formula_version=FORMULA_VERSION,
            input_ev_ids=_unique(ev_ids),
            period=period,
            status=final,
            inconclusive_reason=reason,
            related_finding_ids=tuple(sorted(related)),
            agent=AGENT,
            run_no=self.run_no,
        )
        self.items.append(metric)
        return metric


@dataclass(frozen=True, slots=True)
class Recheck:
    """Fraud's ``REQUEST_RECHECK`` as the graph passes it in ``inputs_ref``."""

    message_id: str
    ev_ids: tuple[str, ...]
    """The credits to leave out, as sent (a set for the calculation)."""
    complete: bool
    """Both keys present and the message id not empty."""


def read_recheck(inputs_ref: Mapping[str, str]) -> Recheck | None:
    """The re-check in ``inputs_ref``, or None on a first pass (neither key)."""
    message_id = inputs_ref.get(RECHECK_MESSAGE_ID_KEY)
    ev_ids = inputs_ref.get(RECHECK_EV_IDS_KEY)
    if message_id is None and ev_ids is None:
        return None
    return Recheck(
        message_id=message_id or "",
        ev_ids=tuple(ev_ids.split(",")) if ev_ids else (),
        complete=bool(message_id) and ev_ids is not None,
    )


@dataclass(frozen=True, slots=True)
class Plan:
    """What one run will write, and how the agent reports it."""

    metrics: tuple[Metric, ...]
    missing: tuple[str, ...]
    status: AgentStatus
    errors: tuple[AgentError, ...] = ()


@dataclass(frozen=True, slots=True)
class CaseInputs:
    """Everything the agent reads from the case, read once before any calculation."""

    statements: tuple[BankStatement, ...]
    financials: tuple[FinancialStatements, ...]
    promoter_keys: frozenset[str]
    balance_break_ids: tuple[str, ...]


def read_inputs(case: CaseReader) -> CaseInputs:
    """Read the case through the port (a read failure is the store's, reported as such)."""
    return CaseInputs(
        statements=case.bank_statements(),
        financials=case.financial_statements(),
        promoter_keys=frozenset(
            person.party_key
            for pack in case.kyc_packs()
            for person in pack.related_persons
            if person.role in PROMOTER_ROLES
        ),
        balance_break_ids=tuple(
            sorted(f.finding_id for f in case.findings() if f.code == BALANCE_BREAK)
        ),
    )


def _bank_metrics(
    out: _Metrics, inputs: CaseInputs, cfg: CashFlowConfig, recheck: Recheck | None
) -> Period | None:
    """Every bank metric of the run; returns the applicant window (None: no applicant statement)."""
    bank = applicant_bank(inputs.statements, inputs.promoter_keys)
    if bank is None:
        return None
    txns, periods, docs, window = bank.txns, bank.periods, bank.doc_ev_ids, bank.window
    classes, months = bank.classes, bank.months
    full = bank.coverage.full_months
    full_range = range_period(full[0].start, full[-1].end) if full else window
    range_status = coverage_status(bank.coverage, cfg.required_months)
    for flows in months:
        st: KernelStatus = "OK" if flows.period in full else "PARTIAL"
        p = flows.period
        out.add("TOTAL_INFLOW", "PAISE", p, flows.total_inflow, st, (*flows.credit_ev_ids, *docs))
        out.add("TOTAL_OUTFLOW", "PAISE", p, flows.total_outflow, st, (*flows.debit_ev_ids, *docs))
        both = (*flows.credit_ev_ids, *flows.debit_ev_ids, *docs)
        out.add("NET_INFLOW", "PAISE", p, flows.net_inflow, st, both)
        turnover_ids = (*flows.business_ev_ids, *docs)
        out.add("MONTHLY_TURNOVER", "PAISE", p, flows.turnover, st, turnover_ids)
    whole = range_flows(months, window)
    out.add(
        "TOTAL_INFLOW",
        "PAISE",
        window,
        whole.total_inflow,
        range_status,
        (*whole.credit_ev_ids, *docs),
    )
    out.add(
        "TOTAL_OUTFLOW",
        "PAISE",
        window,
        whole.total_outflow,
        range_status,
        (*whole.debit_ev_ids, *docs),
    )
    out.add(
        "NET_INFLOW",
        "PAISE",
        window,
        whole.net_inflow,
        range_status,
        (*whole.credit_ev_ids, *whole.debit_ev_ids, *docs),
    )

    cash = cash_deposit_share(txns, classes)
    out.add(
        "CASH_DEPOSIT_SHARE",
        "BPS",
        window,
        cash.share,
        range_status,
        (*cash.business_ev_ids, *docs),
    )

    bounces = bounce_count(txns, periods, cfg.bounce_lookback_months)
    out.add(
        "BOUNCE_COUNT",
        "COUNT",
        bounces.window or window,
        bounces.count,
        bounces.status,
        (*(e for ev in bounces.events for e in ev.ev_ids), *docs),
    )

    out.add("MONTHS_COVERED", "MONTHS", window, len(full), "OK", docs)

    avg = avg_monthly_turnover(months, full)
    out.add(
        "AVG_MONTHLY_TURNOVER",
        "PAISE",
        full_range,
        avg.value,
        range_status,
        (*avg.business_ev_ids, *docs),
    )

    abb = average_daily_balance(bank.statements, txns)
    out.add(
        "ABB",
        "PAISE",
        window,
        abb.value,
        _partial_if_any(abb.status, range_status),
        (*(t.ev_id for t in txns), *docs),
        related=inputs.balance_break_ids,
    )

    series = detect_emi_series(
        txns,
        min_occurrences=cfg.emi_min_occurrences,
        day_tolerance_days=cfg.emi_day_tolerance_days,
        amount_tolerance_bp=cfg.emi_amount_tolerance_bp,
    )
    emi = emi_outflow(series, txns, full)
    for month in emi.monthly:
        out.add("EMI_OUTFLOW", "PAISE", month.period, month.emi_paise, "OK", (*month.ev_ids, *docs))
    out.add("EMI_OUTFLOW", "PAISE", full_range, emi.range_value, range_status, (*emi.ev_ids, *docs))

    # evidence: the numerator's rows first, then the denominator's, then the statements
    month_credits = {f.period: f.credit_ev_ids for f in months}
    for spike in month_end_spikes(txns, months, periods, cfg.month_end_last_days):
        spike_ids = (*spike.tail_ev_ids, *month_credits[spike.period], *docs)
        out.add("MONTH_END_SPIKE_RATIO", "BPS", spike.period, spike.share, spike.status, spike_ids)

    # INFLOW_CONCENTRATION (2.16): EXACT party nodes over the named, non-cash business credits.
    # POSSIBLE links never merge (parties.py), so the search for them is skipped here.
    named = [t for t in txns if classes.get(t.ev_id) is CreditClass.BUSINESS and not is_cash(t)]
    party_of = resolve_parties(named, max_nodes_for_possible=0).node_of
    conc = inflow_concentration(txns, classes, party_of)
    out.add(
        "INFLOW_CONCENTRATION",
        "RATIO",
        window,
        conc.value,
        range_status,
        (*conc.top_ev_ids, *conc.business_ev_ids, *docs),
    )

    proxy = dscr_bank_proxy(months, emi, full)
    out.add(
        "DSCR_BANK_PROXY",
        "RATIO",
        full_range,
        proxy.value,
        range_status,
        (*proxy.input_ev_ids, *docs),
    )

    if recheck is not None:  # design note section 7: the credits that stay, then the statements
        adjusted = total_inflow_adjusted(txns, classes, recheck.ev_ids)
        value: Value = adjusted.value
        if not recheck.complete:
            value = Inconclusive(InconclusiveReason.MISSING_INPUT, RECHECK_MESSAGE_ID_KEY)
        kept = (*adjusted.kept_ev_ids, *docs)
        out.add("TOTAL_INFLOW_ADJ", "PAISE", window, value, range_status, kept)
    return window


def plan(
    inputs: CaseInputs,
    case_id: str,
    run_no: int,
    cfg: CashFlowConfig = DEFAULT_CONFIG,
    recheck: Recheck | None = None,
) -> Plan:
    """Build every metric in memory from what was read (and the re-check, if the graph passed
    one). Raises ``FinanceInputError`` on a case-level input violation and pydantic
    ``ValidationError`` on a metric that breaks the contract; writes nothing."""
    out = _Metrics(case_id, run_no)
    window = _bank_metrics(out, inputs, cfg, recheck)
    financials = inputs.financials
    fallback = None if window is None else fallback_fy_start(window.start, window.end)
    dscr = dscr_from_financials(financials, fallback)
    if dscr is not None:
        out.add("DSCR", "RATIO", dscr.period, dscr.value, dscr.status, dscr.input_ev_ids)
    cover = cfads_and_debt_service(financials, fallback)  # None exactly when dscr is None
    if cover is not None:
        for code, side in (
            ("CFADS_ANNUAL", cover.cfads),
            ("DEBT_SERVICE_ANNUAL", cover.debt_service),
        ):
            out.add(code, "PAISE", side.period, side.value, side.status, side.input_ev_ids)
    missing = tuple(
        name
        for name, absent in (
            (MISSING_STATEMENT, window is None),
            (MISSING_FINANCIALS, not financials),
        )
        if absent
    )
    a9 = [
        m
        for m in out.items
        if (m.code in A9_RANGE and m.period.kind == "RANGE") or (m.code == "DSCR")
    ]
    # a re-check that could not be applied (bad id, one key, no applicant statement) is an error
    recheck_failed = recheck is not None and not any(
        m.code == "TOTAL_INFLOW_ADJ" and m.status is not MetricStatus.INCONCLUSIVE
        for m in out.items
    )
    errors = (
        (AgentError(code=ERROR_RECHECK, message="re-check ids not applied", retryable=False),)
        if recheck_failed
        else ()
    )
    inconclusive = (
        window is None or recheck_failed or any(m.status is MetricStatus.INCONCLUSIVE for m in a9)
    )
    status = AgentStatus.INCONCLUSIVE if inconclusive else AgentStatus.OK
    return Plan(tuple(out.items), missing, status, errors)


def _error(code: str, exc: Exception, *, retryable: bool) -> AgentError:
    return AgentError(code=code, message=type(exc).__name__, retryable=retryable)


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """``AgentFn`` for the Cash-Flow agent (contracts.ports.AgentFn)."""
    started: datetime | None = None
    status = AgentStatus.FAILED
    metrics: tuple[Metric, ...] = ()
    missing: tuple[str, ...] = ()
    errors: tuple[AgentError, ...] = ()
    messages: tuple[AgentMessage, ...] = ()
    recheck = read_recheck(inp.inputs_ref)
    try:
        started = ctx.clock.now()  # inside the try: a failing clock must not make run raise
        inputs = read_inputs(ctx.case)
    except (
        Exception
    ) as exc:  # run never raises (design note 6); e.g. a store read failure; or the clock
        errors = (_error(ERROR_INTERNAL, exc, retryable=True),)
        return _output(ctx, inp, started, AgentStatus.FAILED, (), (), errors)
    try:
        built = plan(inputs, inp.case_id, inp.run_no, recheck=recheck)
    except FinanceInputError as exc:
        errors = (_error(ERROR_FINANCE_INPUT, exc, retryable=False),)
    except ValidationError as exc:
        errors = (_error(ERROR_CONTRACT, exc, retryable=False),)
    except Exception as exc:  # a programmer error in the agent: never raised to the graph
        errors = (_error(ERROR_INTERNAL, exc, retryable=False),)
    else:
        try:
            for metric in built.metrics:
                ctx.out.write_metric(metric)
            answer = recheck_answer(built.metrics, recheck, inp)
            if answer is not None:
                ctx.out.write_message(answer)
                messages = (answer,)
        except Exception as exc:  # a replay rewrites the same ids, so a retry is safe
            errors = (_error(ERROR_WRITE, exc, retryable=True),)
        else:
            status, metrics, missing = built.status, built.metrics, built.missing
            errors = built.errors
            try:  # an answer that can't be built or stored never fails the agent; nobody is asked to read it then
                said = row_doubt_answer(inputs, inp)
                if said is not None:
                    ctx.out.write_message(said)
                    messages = (*messages, said)
            except Exception as exc:
                errors = (*errors, _error(ERROR_MESSAGE, exc, retryable=True))
    return _output(ctx, inp, started, status, metrics, missing, errors, messages)


def recheck_answer(
    metrics: Sequence[Metric], recheck: Recheck | None, inp: AgentInput
) -> AgentMessage | None:
    """The answer to Fraud's re-check: what came in with and without the credits it named. None on a first pass,
    and when the figure could not be worked out (the error says that). Its id is fixed, so a replay adds nothing."""
    if recheck is None:
        return None
    found = {
        m.code: m.value
        for m in metrics
        if m.period.kind == "RANGE"
        and m.code in ("TOTAL_INFLOW", "TOTAL_INFLOW_ADJ")
        and m.status is not MetricStatus.INCONCLUSIVE
    }
    with_it, without = found.get("TOTAL_INFLOW"), found.get("TOTAL_INFLOW_ADJ")
    if not isinstance(with_it, int) or not isinstance(without, int):
        return None
    digest = hashlib.sha256(f"{inp.run_id}|{ANSWER_CODE}|{recheck.message_id}".encode()).hexdigest()
    return AgentMessage(
        msg_id=f"MSG-{digest[:40]}",
        run_id=inp.run_id,
        frm=AGENT,
        to=AgentName.FRAUD,
        kind=MessageKind.ANSWER,
        severity=Severity.INFO,
        code=ANSWER_CODE,
        text=f"Counted again. Without that money {format_inr(without)} came in, not {format_inr(with_it)}.",
        ev_ids=tuple(sorted(set(recheck.ev_ids))),
    )


def row_doubt_answer(inputs: CaseInputs, inp: AgentInput) -> AgentMessage | None:
    """The answer about the rows Intake doubts: the money in with and without them, for the Challenger. None when
    Intake named no row. Its id is fixed, so a replay adds nothing."""
    question_id = inp.inputs_ref.get(DOUBT_MESSAGE_ID_KEY)
    rows = {e for e in inp.inputs_ref.get(DOUBT_EV_IDS_KEY, "").split(",") if e}
    if not question_id or not rows:
        return None
    bank = applicant_bank(inputs.statements, inputs.promoter_keys)
    own = {t.ev_id for s in bank.statements for t in s.transactions} if bank is not None else set()
    mine, other = len(rows & own), len(rows - own)
    said: list[str] = []
    total = range_flows(bank.months, bank.window).total_inflow if bank is not None else 0
    if bank is not None and mine:
        kept = [t for t in bank.txns if t.ev_id not in rows]
        months = monthly_flows(kept, bank.periods, bank.classes)
        without = range_flows(months, bank.window).total_inflow
        named = "the row in doubt" if mine == 1 else f"the {mine} rows in doubt"
        said.append(
            f"Without {named}, {format_inr(without)} came in, not {format_inr(total)}."
            if without != total
            else f"Leaving out {named} changes nothing: {format_inr(total)} came in, with or without."
        )
    if other:
        named = "One row in doubt is" if other == 1 else f"{other} rows in doubt are"
        said.append(
            f"{named} not in the applicant's own statement, so nothing was taken out for {'it' if other == 1 else 'them'}."
        )
        if bank is not None and not mine:
            said.append(f"The total stays {format_inr(total)}.")
    digest = hashlib.sha256(f"{inp.run_id}|{DOUBT_ANSWER_CODE}|{question_id}".encode()).hexdigest()
    return AgentMessage(
        msg_id=f"MSG-{digest[:40]}",
        run_id=inp.run_id,
        frm=AGENT,
        to=AgentName.CHALLENGER,
        kind=MessageKind.ANSWER,
        severity=Severity.INFO,
        code=DOUBT_ANSWER_CODE,
        text=" ".join(said),
        ev_ids=tuple(sorted(rows)),
    )


def _output(
    ctx: AgentContext,
    inp: AgentInput,
    started: datetime | None,
    status: AgentStatus,
    metrics: tuple[Metric, ...],
    missing: tuple[str, ...],
    errors: tuple[AgentError, ...],
    messages: tuple[AgentMessage, ...] = (),
) -> AgentOutput:
    elapsed = 0
    if started is not None:
        try:
            elapsed = (ctx.clock.now() - started) // timedelta(milliseconds=1)
        except Exception:  # a clock failing at the end never hides the run's real outcome
            elapsed = 0
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        metrics=metrics,
        missing=missing,
        errors=errors,
        messages=messages,
        duration_ms=max(0, elapsed),
    )
