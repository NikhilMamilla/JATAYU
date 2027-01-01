"""Agent 3: Fraud (W2-SW-07; recon_design.md sections 6, 7, 8.1, 8.3, 8.4 and 8.6).

Owner: Sathwik
Allowed imports: contracts, kernel, ports
Status: REAL (``IS_STUB = False``, 7 Dec 2026). No LLM: ``ctx.llm`` is never read.

One run reads the case once, builds every record in memory (``plan``, pure), and only then
writes. What it writes, in this order:

1. messages: ``REQUEST_RECHECK`` to Cash-Flow (``RECHECK_INFLOW_EXCLUDING``) and the integrity
   summary to the Challenger (``INTEGRITY_SUMMARY``);
2. the ``SUPERSEDED`` version of each of its own OPEN findings of this run that the run no longer
   raises (a later re-check round withdrew it);
3. its findings;
4. last, the run's one RANGE ``BANK_TO_GST_RATIO`` (decision A6). Invariant (recon_design.md 8.1):
   the ratio marks a finished Fraud run, so every completed run writes it, after everything else,
   with a deterministic id; a failed run or a write failing half-way leaves none.

Detectors (all in ``kernel.recon``, pure):

- GST against bank (``gst_bank``): ``GST_BANK_MISMATCH`` for each OUTSIDE window (MEDIUM up to 2x
  tolerance, HIGH beyond, one level higher with ``BANK_ABOVE_GST`` when flagged credits sit in the
  window); ``UNIT_ANOMALY`` instead of the mismatch (LOW); ``MISSING_FILING`` for each period with
  no filed return (MEDIUM, basis MISSING). ``params.ratio_bp`` is the measured gap
  ``|bank - gst| / max`` in bp, the number compared with ``params.tolerance_bp`` (also given as
  ``params.diff_bp``): it is defined even when the GST side is 0.
- Round-tripping (``round_trip``): ``ROUND_TRIPPING`` per reported party (MEDIUM, HIGH at 5 pairs
  or 1500 bp; a POSSIBLE link capped at MEDIUM) and ``POSSIBLE_SAME_PARTY`` (LOW) per POSSIBLE
  link, both citing transaction ids.
- Cycle search (``cycles``): ``CIRCULAR_TRADING`` per valid cycle, **CRITICAL for an EXACT cycle
  whatever its size** (decision Q2, grade cap E); ``CYCLE_SEARCH_TRUNCATED`` when a budget is hit
  and ``MULTIHOP_NOT_ASSESSABLE`` with one account holder (both MEDIUM, basis MISSING; never a
  clean bill: they also go into ``missing``).
- Window dressing (``window_dressing``, W2-SW-08): ``WINDOW_DRESSING`` per month whose last 3
  days hold at least 4000 bp of its credits and at least half of that went back to the same EXACT
  parties in the first 5 days of the next month (MEDIUM; HIGH when 3 or more months).
- Related party (``related_party``, W2-SW-08): ``RELATED_PARTY`` per party node a KYC pack names
  (related person's party key EXACT; a promoter or guarantor pack's name EXACT or POSSIBLE).
  INFO below 2500 bp of credits and of debits, LOW from 2500, MEDIUM from 5000, one level higher
  when the party is in a round-trip or cycle detection; POSSIBLE capped at MEDIUM.
- Reversal pattern (``reversals``, W2-SW-08): one ``REVERSAL_PATTERN`` when at least 3 credits are
  reversed, at least 500 bp of credits, at least half at a month end (MEDIUM; HIGH from 1500 bp).
  Its credits join the re-check set (8.6).

Re-check loop (8.6; decision 96 dropped the condition on the GST window). When the run flagged
applicant credits (round-trip pairs, a cycle's legs into the applicant, or reported reversals), it
asks Cash-Flow to re-check inflow excluding them, **only when the flagged set strictly grows**
over the credits it already asked about: the business credits Cash-Flow's ``TOTAL_INFLOW_ADJ``
of this run left out, plus, once Cash-Flow has answered (a RANGE ``TOTAL_INFLOW_ADJ`` of this
run in any status), the applicant credits cited by its own OPEN ``ROUND_TRIPPING``,
``CIRCULAR_TRADING`` and ``REVERSAL_PATTERN`` findings of this run (the message is written before
those findings, so a replay of a completed run or a later round that flags nothing new sends
nothing). Before an answer the own findings do not count (hardening 44): a worker killed between
the first pass and the re-check leaves the findings stored but the request unanswered, and the
replay must ask again. It sends the same message (deterministic id; the store keeps one). The
orchestrator's cap of 2 re-routes still applies on top.

Read-back (8.6; Nikhil's conditions, 7 Dec). Fraud uses Cash-Flow's ``TOTAL_INFLOW_ADJ`` only when
it answers this run's re-check: written by Cash-Flow in this run, RANGE, with a value that equals
the business credits minus the ones it left out, and those are exactly this run's flagged business
credits. Then, for each OUTSIDE window with ``BANK_ABOVE_GST`` only, the adjusted bank side is the
window's bank side minus the left-out credits in it. The mismatch is withdrawn (not raised, so the
store keeps its SUPERSEDED version) only when the metric is OK, the adjusted comparison is WITHIN
and the adjusted bank side is not below GST. Otherwise it stands with the raw severity and
``params.adjusted = true``, ``flagged_credits_paise``, ``adjusted_bank_paise`` and
``adjusted_diff_bp``. ``BANK_TO_GST_RATIO`` stays on the raw credits.

Integrity summary (section 6). Intake's ``HIDDEN_TEXT``, ``TAMPER_METADATA`` and ``BALANCE_BREAK``
findings are referenced by id in one message to the Challenger, with their evidence ids. They are
never re-detected and never copied as Fraud findings.

Ids are deterministic (case, run, code, key), so a replay writes nothing new and a re-check round
rewrites the same finding id. ``run`` never raises: input violations are ``FINANCE_INPUT``, a record
that breaks the contract ``RECORD_CONTRACT`` (both not retryable), a write failure ``STORE_WRITE``
and a read failure ``AGENT_INTERNAL`` (both retryable), a bug ``AGENT_INTERNAL`` (not retryable).
Error messages carry an exception class name only, never a narration, a name or an amount.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Final

from pydantic import ValidationError

from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    FactBasis,
    MessageKind,
    MetricStatus,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.findings import Finding, FindingParamValue
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.metrics import Metric
from saakshya.contracts.money import format_inr
from saakshya.contracts.parsed import BankStatement, GstReturn, KycPack
from saakshya.contracts.period import Period
from saakshya.contracts.ports import CaseReader
from saakshya.kernel.finance import contract_adapter
from saakshya.kernel.finance.applicant import ApplicantBank, applicant_bank
from saakshya.kernel.finance.cashflow import CreditClass
from saakshya.kernel.finance.numeric import BPS_PER_UNIT, FinanceInputError, Inconclusive
from saakshya.kernel.finance.numeric import div_round_half_even as _half_even
from saakshya.kernel.finance.rows import is_credit
from saakshya.kernel.recon import gst_bank, round_trip
from saakshya.kernel.recon.cycles import (
    CircularCycle,
    CycleLimits,
    CycleSearchResult,
    circular_trading_params,
    cycle_severity,
    multihop_params,
    other_sets_params,
    search_cycles,
    truncation_params,
)
from saakshya.kernel.recon.gst_bank import (
    DEFAULT_TOLERANCE_BP,
    DEFAULT_UNIT_ANOMALY_BAND_BP,
    Direction,
    GstBankResult,
    ReconStatus,
    reconcile_gst_bank,
)
from saakshya.kernel.recon.one_account import Pair, find_pairs
from saakshya.kernel.recon.related_party import RelatedParty, find_related_parties
from saakshya.kernel.recon.reversals import ReversalResult, find_reversal_pattern
from saakshya.kernel.recon.round_trip import RoundTripResult, find_round_trips
from saakshya.kernel.recon.window_dressing import (
    DEFAULT_INFLOW_SHARE_BP,
    DEFAULT_LAST_DAYS,
    WindowDressingResult,
    find_window_dressing,
)

IS_STUB: Final = False
AGENT: Final = AgentName.FRAUD
FORMULA_VERSION: Final = 1
RATIO_CODE: Final = "BANK_TO_GST_RATIO"
MISSING_STATEMENT: Final = "BANK_STATEMENT"
MISSING_GST: Final = "GST_RETURN"
MISSING_MULTIHOP: Final = "MULTIHOP_NOT_ASSESSABLE"
MISSING_CYCLE_SEARCH: Final = "CYCLE_SEARCH_TRUNCATED"
ERROR_FINANCE_INPUT: Final = "FINANCE_INPUT"
ERROR_CONTRACT: Final = "RECORD_CONTRACT"
ERROR_WRITE: Final = "STORE_WRITE"
ERROR_INTERNAL: Final = "AGENT_INTERNAL"
RECHECK_CODE: Final = "RECHECK_INFLOW_EXCLUDING"
ADJ_CODE: Final = "TOTAL_INFLOW_ADJ"
INTEGRITY_CODE: Final = "INTEGRITY_SUMMARY"
INTEGRITY_CODES: Final = frozenset({"HIDDEN_TEXT", "TAMPER_METADATA", "BALANCE_BREAK"})
FLAGGING_CODES: Final = frozenset({"ROUND_TRIPPING", "CIRCULAR_TRADING", "REVERSAL_PATTERN"})
GST_PAIR: Final = "GST_BANK"
GST_FORM: Final = "GSTR3B"
MESSAGE_EV_IDS_CAP: Final = 5000
FINDING_EV_IDS_CAP: Final = 60
PROMOTER_ROLES: Final = frozenset({"DIRECTOR", "PROMOTER", "PARTNER", "PROPRIETOR"})
"""KYC related-person roles whose money in is promoter capital (same as the Cash-Flow agent)."""
_SEVERITY_RANK: Final = {s: i for i, s in enumerate(Severity)}


@dataclass(frozen=True, slots=True)
class FraudConfig:
    """``config/app.yaml`` ``recon.*`` and ``graph.cycle_*`` (pinned by T-FRA-10; agents get no
    config port yet)."""

    tolerance_bp: int = DEFAULT_TOLERANCE_BP
    unit_anomaly_band_bp: int = DEFAULT_UNIT_ANOMALY_BAND_BP
    round_trip_window_days: int = round_trip.DEFAULT_WINDOW_DAYS
    round_trip_amount_tolerance_bp: int = round_trip.DEFAULT_AMOUNT_TOLERANCE_BP
    round_trip_min_pairs: int = round_trip.DEFAULT_MIN_PAIRS
    round_trip_min_share_bp: int = round_trip.DEFAULT_MIN_SHARE_BP
    cycle_limits: CycleLimits = field(default_factory=CycleLimits)
    window_dress_last_days: int = DEFAULT_LAST_DAYS
    window_dress_inflow_share_bp: int = DEFAULT_INFLOW_SHARE_BP


DEFAULT_CONFIG: Final = FraudConfig()


def _digest(*parts: object) -> str:
    return hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:40]


def metric_id(case_id: str, run_no: int, code: str, period: Period) -> str:
    """Deterministic id: a replay or a re-check round writes the same id (a store no-op)."""
    key = f"{case_id}|{run_no}|{code}|{period.label}|*|{code}|{FORMULA_VERSION}"
    return "MET-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:40]


def finding_id(case_id: str, run_no: int, code: str, key: str) -> str:
    """Deterministic: the same finding in a replay or a later round keeps its id."""
    return "FND-" + _digest(case_id, run_no, AGENT.value, code, key)


def message_id(case_id: str, run_no: int, code: str, key: str) -> str:
    return "MSG-" + _digest(case_id, run_no, AGENT.value, code, key)


@dataclass(frozen=True, slots=True)
class CaseInputs:
    """Everything the agent reads from the case, read once before any calculation."""

    statements: tuple[BankStatement, ...]
    gst_returns: tuple[GstReturn, ...]
    promoter_keys: frozenset[str]
    findings: tuple[Finding, ...] = ()
    """The run's findings as agents see them (SUPERSEDED hidden): Intake's for the integrity
    summary, Fraud's own from an earlier round for withdrawal and the re-check rule."""
    kyc_packs: tuple[KycPack, ...] = ()
    """For the related-party detector: related persons by party key, promoter and guarantor
    packs by name."""
    metrics: tuple[Metric, ...] = ()
    """The run's metrics: Cash-Flow's ``TOTAL_INFLOW_ADJ`` for the read-back (8.6)."""


def read_inputs(case: CaseReader) -> CaseInputs:
    """Read the case through the port (a read failure is the store's, reported as such)."""
    packs = case.kyc_packs()
    return CaseInputs(
        statements=case.bank_statements(),
        gst_returns=case.gst_returns(),
        promoter_keys=frozenset(
            person.party_key
            for pack in packs
            for person in pack.related_persons
            if person.role in PROMOTER_ROLES
        ),
        findings=case.findings(),
        kyc_packs=packs,
        metrics=case.metrics(),
    )


@dataclass(frozen=True, slots=True)
class Plan:
    """What one run will write, in write order: ``messages``, ``withdrawn``, ``findings``,
    ``records``, and ``ratio`` last (its presence means the rest of the run is stored)."""

    messages: tuple[AgentMessage, ...]
    withdrawn: tuple[Finding, ...]
    findings: tuple[Finding, ...]
    records: tuple[Metric, ...]
    ratio: Metric | None
    missing: tuple[str, ...]

    @property
    def metrics(self) -> tuple[Metric, ...]:
        return (*self.records, *(() if self.ratio is None else (self.ratio,)))

    @property
    def all_findings(self) -> tuple[Finding, ...]:
        return (*self.withdrawn, *self.findings)


# ------------------------------------------------------------------------------ ratio


def _ratio_metric(bank: ApplicantBank, result: GstBankResult, case_id: str, run_no: int) -> Metric:
    ratio = result.ratio
    stored: Decimal | None
    if isinstance(ratio.value, Inconclusive):
        status, stored = MetricStatus.INCONCLUSIVE, None
        reason = contract_adapter.METRIC_REASON[ratio.value.reason]
    else:
        status = MetricStatus.PARTIAL if ratio.status == "PARTIAL" else MetricStatus.OK
        stored, reason = ratio.value, None
    return Metric(
        metric_id=metric_id(case_id, run_no, RATIO_CODE, ratio.period),
        code=RATIO_CODE,
        value=stored,
        unit="RATIO",
        formula_id=RATIO_CODE,
        formula_version=FORMULA_VERSION,
        input_ev_ids=tuple(dict.fromkeys((*ratio.ev_ids, *bank.doc_ev_ids))),
        period=ratio.period,
        status=status,
        inconclusive_reason=reason,
        agent=AGENT,
        run_no=run_no,
    )


# ------------------------------------------------------------------------------ findings


@dataclass(slots=True)
class _Builder:
    case_id: str
    run_no: int
    out: list[Finding] = field(default_factory=list)

    def add(
        self,
        code: str,
        key: str,
        severity: Severity,
        basis: FactBasis,
        summary: str,
        params: dict[str, FindingParamValue],
        ev_ids: Sequence[str] = (),
    ) -> None:
        self.out.append(
            Finding(
                finding_id=finding_id(self.case_id, self.run_no, code, key),
                code=code,
                severity=severity,
                basis=basis,
                agent=AGENT,
                run_no=self.run_no,
                summary=summary,
                params=params,
                ev_ids=tuple(dict.fromkeys(ev_ids))[:FINDING_EV_IDS_CAP],
            )
        )


@dataclass(frozen=True, slots=True)
class _Applied:
    """Cash-Flow's ``TOTAL_INFLOW_ADJ`` of this run, checked against the bank rows (8.6)."""

    left_out: frozenset[str]
    """The business credits it left out: business credits it does not cite."""
    business: dict[str, int]
    """Every business credit of the applicant view, ev id to paise."""
    status: MetricStatus


def _recheck_answered(inputs: CaseInputs, run_no: int) -> bool:
    """Cash-Flow has answered a re-check of this run: it wrote a RANGE ``TOTAL_INFLOW_ADJ``, in any
    status (it always writes one when it handles a re-check, INCONCLUSIVE on bad ids)."""
    return any(
        m.code == ADJ_CODE
        and m.agent == AgentName.CASH_FLOW
        and m.run_no == run_no
        and m.period.kind == "RANGE"
        for m in inputs.metrics
    )


def _applied(inputs: CaseInputs, bank: ApplicantBank, run_no: int) -> _Applied | None:
    """This run's one valued ``TOTAL_INFLOW_ADJ`` by Cash-Flow, or None when there is none, more
    than one, or it does not add up with the bank rows (it cites a row that is not a business
    credit, or its value is not the business total minus what it left out): fail closed."""
    found = [
        m
        for m in inputs.metrics
        if m.code == ADJ_CODE
        and m.agent == AgentName.CASH_FLOW
        and m.run_no == run_no
        and m.period.kind == "RANGE"
    ]
    if len(found) != 1 or not isinstance(found[0].value, int):
        return None
    (metric,) = found
    business = {
        t.ev_id: t.amount_paise
        for t in bank.txns
        if is_credit(t) and bank.classes.get(t.ev_id) is CreditClass.BUSINESS
    }
    cited = set(metric.input_ev_ids) - set(bank.doc_ev_ids)
    if not cited <= business.keys():
        return None
    left_out = frozenset(business.keys() - cited)
    if metric.value != sum(business.values()) - sum(business[e] for e in left_out):
        return None
    return _Applied(left_out, business, metric.status)


def _gst_findings(
    b: _Builder,
    result: GstBankResult,
    flagged: frozenset[str],
    cfg: FraudConfig,
    answer: _Applied | None = None,
) -> None:
    """``answer``: Cash-Flow's metric when it answers this run's re-check (8.6 read-back)."""
    for window in result.windows:
        comparison = window.comparison
        gst, bank = window.gst.paise, window.bank_paise
        ev_ids = (*window.gst.ev_ids, *window.bank_ev_ids)  # the GST side first: few, kind F
        label = window.period.label
        if comparison.status is ReconStatus.OUTSIDE:
            assert comparison.direction is not None and isinstance(comparison.diff_bp, int)
            severity = gst_bank.severity(
                comparison,
                gst,
                bank,
                tolerance_bp=cfg.tolerance_bp,
                round_trip_on_same_credits=not flagged.isdisjoint(window.bank_ev_ids),
            )
            assert severity is not None
            params: dict[str, FindingParamValue] = {
                "period_label": label,
                "gst_paise": gst,
                "bank_paise": bank,
                "ratio_bp": comparison.diff_bp,
                "diff_bp": comparison.diff_bp,
                "tolerance_bp": cfg.tolerance_bp,
                "direction": comparison.direction.value,
                "adjusted": False,
            }
            if answer is not None and comparison.direction is Direction.BANK_ABOVE_GST:
                in_window = answer.left_out.intersection(window.bank_ev_ids)
                left_out = sum(answer.business[e] for e in in_window)
                after = gst_bank.compare(
                    gst,
                    bank - left_out,
                    tolerance_bp=cfg.tolerance_bp,
                    band_bp=cfg.unit_anomaly_band_bp,
                )
                if (
                    answer.status is MetricStatus.OK
                    and after.status is ReconStatus.WITHIN
                    and bank - left_out >= gst
                ):
                    continue  # the flagged credits explain the gap: withdrawn (SUPERSEDED)
                params.update(
                    adjusted=True,
                    flagged_credits_paise=left_out,
                    adjusted_bank_paise=bank - left_out,
                )
                if isinstance(after.diff_bp, int):  # both sides 0 after the adjustment: no gap
                    params["adjusted_diff_bp"] = after.diff_bp
            b.add(
                "GST_BANK_MISMATCH",
                label,
                severity,
                FactBasis.RISK_INDICATOR,
                f"GST against bank for {label}: {comparison.diff_bp} bp apart, "
                f"tolerance {cfg.tolerance_bp} bp ({comparison.direction.value}).",
                params,
                ev_ids,
            )
        elif comparison.status is ReconStatus.UNIT_ANOMALY:
            assert comparison.unit_factor is not None
            larger, smaller = max(gst, bank), min(gst, bank)
            b.add(
                "UNIT_ANOMALY",
                label,
                Severity.LOW,
                FactBasis.CONTRADICTION,
                f"GST and bank for {label} differ by about {comparison.unit_factor}x: "
                "a unit slip, so no mismatch is reported.",
                {
                    "pair": GST_PAIR,
                    "ratio_bp": _half_even(larger * BPS_PER_UNIT, smaller),
                    "suspected_factor": comparison.unit_factor,
                },
                ev_ids,
            )
    for gap in result.missing_filings:
        b.add(
            "MISSING_FILING",
            gap.period.label,
            Severity.MEDIUM,
            FactBasis.MISSING,
            f"No filed {GST_FORM} for {gap.period.label}, inside the bank statement months.",
            {
                "form": GST_FORM,
                "period_label": gap.period.label,
                "no_txn_reason": "MISSING_DOCUMENT",
            },
        )


def _round_trip_findings(b: _Builder, result: RoundTripResult, cfg: FraudConfig) -> None:
    for found in result.round_trips:
        assert found.severity is not None
        b.add(
            "ROUND_TRIPPING",
            found.party_key,
            found.severity,
            FactBasis.RISK_INDICATOR,
            f"{len(found.pairs)} round-trip pairs with one party within "
            f"{cfg.round_trip_window_days} days.",
            {
                "party_key": found.party_key,
                "pair_count": len(found.pairs),
                "total_paise": found.total_paise,
                "share_of_turnover_bp": found.share_of_turnover_bp or 0,
                "window_days": cfg.round_trip_window_days,
                "match_level": found.match_level.value,
            },
            found.ev_ids,
        )
    for link in result.parties.possible:
        b.add(
            "POSSIBLE_SAME_PARTY",
            f"{link.left}|{link.right}",
            Severity.LOW,
            FactBasis.RISK_INDICATOR,
            f"Two counterparty names may be one party (score {link.score_bp} bp); not merged.",
            {
                "left_key": link.left,
                "right_key": link.right,
                "score_bp": link.score_bp,
                "method": link.method,
                "match_level": "POSSIBLE",
            },
            (link.left_ev_id, link.right_ev_id),
        )


def _rooted(cycle: CircularCycle) -> str:
    keys = list(cycle.party_keys)
    start = keys.index(min(keys))
    return ">".join(keys[start:] + keys[:start])


def _pair_text(pair: Pair) -> str:
    """Dates and amounts only: the names are one click away, in the rows."""
    back = " in all" if len(pair.back) > 1 else ""
    return (
        f" {format_inr(pair.out.amount_paise)} went out on {pair.out.txn_date:%d %b %Y} and "
        f"{format_inr(pair.back_paise)}{back} came from somebody else by {pair.back[-1].txn_date:%d %b %Y}."
        " This may be a coincidence. Ask for the bank statements of both."
    )


def _cycle_findings(
    b: _Builder, result: CycleSearchResult, bank: ApplicantBank | None
) -> list[str]:
    missing: list[str] = []
    for cycle in result.cycles:
        params = circular_trading_params(cycle)
        b.add(
            "CIRCULAR_TRADING",
            _rooted(cycle),
            cycle_severity(cycle),
            FactBasis.RISK_INDICATOR,
            f"Money went round {len(cycle.party_keys)} parties and back within "
            f"{cycle.elapsed_days} days ({cycle.repeats} trip(s))."
            + (" Each party kept a part of it." if cycle.shrinks else ""),
            {**params, **other_sets_params(cycle)},
            cycle.ev_ids(FINDING_EV_IDS_CAP),
        )
    truncated = truncation_params(result)
    if truncated is not None:
        missing.append(MISSING_CYCLE_SEARCH)
        b.add(
            "CYCLE_SEARCH_TRUNCATED",
            "*",
            Severity.MEDIUM,
            FactBasis.MISSING,
            "The cycle search stopped at its budget: cycles beyond it were not searched.",
            {**truncated, "no_txn_reason": "SEARCH_BUDGET_EXHAUSTED"},
        )
    multihop = multihop_params(result)
    if multihop is not None:
        missing.append(MISSING_MULTIHOP)
        pairs = (
            find_pairs(bank.txns, frozenset(s.account_holder_key for s in bank.statements))
            if bank is not None
            else ()
        )
        b.add(
            "MULTIHOP_NOT_ASSESSABLE",
            "*",
            Severity.MEDIUM,
            FactBasis.MISSING,
            "Only one account holder's statements are in the case: money moving through "
            "other parties cannot be traced." + "".join(_pair_text(pair) for pair in pairs),
            {**multihop, "no_txn_reason": "SINGLE_ACCOUNT"},
            [e for pair in pairs for e in pair.ev_ids],
        )
    return missing


def _window_dressing_findings(b: _Builder, result: WindowDressingResult) -> None:
    for found in result.detections:
        label = found.period.label
        b.add(
            "WINDOW_DRESSING",
            label,
            found.severity,
            FactBasis.RISK_INDICATOR,
            f"In {label}, {found.spike_share_bp} bp of the month's credits came in its last "
            f"{found.last_days} days, and at least half went back to the same parties in the "
            f"first {found.payout_days} days of the next month.",
            {
                "period_label": label,
                "spike_share_bp": found.spike_share_bp,
                "spike_credit_paise": found.spike_credit_paise,
                "reversed_out_paise": found.payout_paise,
                "last_days": found.last_days,
                "payout_days": found.payout_days,
                "month_credit_paise": found.month_credit_paise,
                "party_count": len(found.party_keys),
                "match_level": "EXACT",
            },
            found.ev_ids,
        )


def _related_party_findings(b: _Builder, found: Sequence[RelatedParty]) -> None:
    for link in found:
        b.add(
            "RELATED_PARTY",
            link.party_key,
            link.severity,
            FactBasis.RISK_INDICATOR,
            f"Transactions with a party the KYC names as related ({link.role}): "
            f"{link.inflow_share_bp} bp of credits, {link.outflow_share_bp} bp of debits.",
            {
                "party_key": link.party_key,
                "role": link.role,
                "inflow_share_bp": link.inflow_share_bp,
                "outflow_share_bp": link.outflow_share_bp,
                "match_level": link.match_level.value,
                "inflow_paise": link.inflow_paise,
                "outflow_paise": link.outflow_paise,
                "in_round_trip_or_cycle": link.in_round_trip_or_cycle,
            },
            link.ev_ids,
        )


def _reversal_findings(b: _Builder, result: ReversalResult) -> None:
    pattern = result.pattern
    if pattern is None:
        return
    b.add(
        "REVERSAL_PATTERN",
        "*",
        pattern.severity,
        FactBasis.RISK_INDICATOR,
        f"{pattern.reversal_count} credits were reversed ({pattern.share_of_credits_bp} bp of "
        f"credits), {pattern.near_period_end_count} of them dated at a month end.",
        {
            "reversal_count": pattern.reversal_count,
            "reversed_paise": pattern.reversed_paise,
            "share_of_credits_bp": pattern.share_of_credits_bp,
            "near_period_end_count": pattern.near_period_end_count,
        },
        pattern.ev_ids,
    )


def _flagged_parties(
    trips: RoundTripResult | None, cycles: CycleSearchResult | None
) -> frozenset[str]:
    """Party keys in the run's round-trip and cycle detections (related-party escalation)."""
    keys = {k for r in (trips.round_trips if trips else ()) for k in r.party_key.split("|")}
    keys.update(k for c in (cycles.cycles if cycles else ()) for k in c.party_keys)
    return frozenset(keys)


# ------------------------------------------------------------------------------ messages


def _flagged_credits(
    bank: ApplicantBank | None,
    trips: RoundTripResult | None,
    cycles: CycleSearchResult | None,
    reversals: ReversalResult | None = None,
) -> frozenset[str]:
    """Applicant credits flagged this run: round-trip pairs, cycle legs into the applicant and
    the credits of a reported reversal pattern (recon note 8.6)."""
    if bank is None:
        return frozenset()
    credits = {t.ev_id for t in bank.txns if is_credit(t)}
    flagged = set(trips.recheck_credit_ev_ids if trips is not None else ())
    flagged.update(reversals.reversed_credit_ev_ids if reversals is not None else ())
    for cycle in cycles.cycles if cycles is not None else ():
        flagged.update(e for chain in cycle.chains for t in chain for e in t.ev_ids if e in credits)
    return frozenset(flagged & credits)


def _recheck_message(
    inputs: CaseInputs,
    result: GstBankResult | None,
    flagged: frozenset[str],
    bank: ApplicantBank | None,
    case_id: str,
    run_no: int,
    run_id: str,
    applied: frozenset[str] = frozenset(),
    *,
    answered: bool = False,
) -> AgentMessage | None:
    """``answered``: this run's re-check has been answered (a Cash-Flow RANGE ``TOTAL_INFLOW_ADJ``
    exists, any status). Only then do Fraud's own stored findings count as already asked
    (hardening 44)."""
    if result is None or bank is None or not flagged:
        return None
    above = [
        w
        for w in result.windows
        if w.comparison.status is ReconStatus.OUTSIDE
        and w.comparison.direction is Direction.BANK_ABOVE_GST
    ]
    credits = {t.ev_id for t in bank.txns if is_credit(t)}
    asked = {
        e
        for f in (inputs.findings if answered else ())
        if f.agent == AGENT
        and f.run_no == run_no
        and f.status == ObjectionStatus.OPEN
        and f.code in FLAGGING_CODES
        for e in f.ev_ids
        if e in credits
    } | applied
    if not (flagged > asked):  # only a strictly larger set is a new request
        return None
    ids = tuple(sorted(flagged))
    return AgentMessage(
        msg_id=message_id(case_id, run_no, RECHECK_CODE, ",".join(ids)),
        run_id=run_id,
        frm=AGENT,
        to=AgentName.CASH_FLOW,
        kind=MessageKind.REQUEST_RECHECK,
        severity=Severity.HIGH,
        code=RECHECK_CODE,
        text=f"Count the money in again without {len(ids)} {'payment' if len(ids) == 1 else 'payments'}. "
        + (
            "With that money the bank shows more sales than the GST return."
            if above
            else "That money came back from the applicant's own payments."
        ),
        ev_ids=ids[:MESSAGE_EV_IDS_CAP],
    )


def _integrity_message(
    inputs: CaseInputs, case_id: str, run_no: int, run_id: str
) -> AgentMessage | None:
    intake = sorted(
        (
            f
            for f in inputs.findings
            if f.agent == AgentName.INTAKE
            and f.code in INTEGRITY_CODES
            and f.status == ObjectionStatus.OPEN
        ),
        key=lambda f: f.finding_id,
    )
    if not intake:
        return None
    ids = [f.finding_id for f in intake]
    return AgentMessage(
        msg_id=message_id(case_id, run_no, INTEGRITY_CODE, ",".join(ids)),
        run_id=run_id,
        frm=AGENT,
        to=AgentName.CHALLENGER,
        kind=MessageKind.FINDING,
        severity=max((f.severity for f in intake), key=_SEVERITY_RANK.__getitem__),
        code=INTEGRITY_CODE,
        text="Intake integrity findings (not re-detected): " + ", ".join(ids),
        ev_ids=tuple(dict.fromkeys(e for f in intake for e in f.ev_ids))[:MESSAGE_EV_IDS_CAP],
    )


def _withdrawn(inputs: CaseInputs, run_no: int, kept: Iterable[Finding]) -> tuple[Finding, ...]:
    keep = {f.finding_id for f in kept}
    return tuple(
        f.model_copy(update={"status": ObjectionStatus.SUPERSEDED})
        for f in sorted(inputs.findings, key=lambda f: f.finding_id)
        if f.agent == AGENT
        and f.run_no == run_no
        and f.status == ObjectionStatus.OPEN
        and f.finding_id not in keep
    )


# ------------------------------------------------------------------------------ plan


def plan(
    inputs: CaseInputs,
    case_id: str,
    run_no: int,
    cfg: FraudConfig = DEFAULT_CONFIG,
    *,
    run_id: str | None = None,
) -> Plan:
    """Build the run's records in memory. Raises ``FinanceInputError`` on a case-level input
    violation and pydantic ``ValidationError`` on a record that breaks the contract; writes
    nothing. ``run_id`` stamps the messages (``run`` passes the real one)."""
    run_id = run_id or f"RUN-{case_id}-{run_no:04d}"
    bank = applicant_bank(inputs.statements, inputs.promoter_keys)
    builder = _Builder(case_id, run_no)
    missing: list[str] = []
    recon: GstBankResult | None = None
    trips: RoundTripResult | None = None
    cycles: CycleSearchResult | None = None
    reversals: ReversalResult | None = None
    ratio: Metric | None = None

    if inputs.statements:
        cycles = search_cycles(inputs.statements, cfg.cycle_limits)
        missing.extend(_cycle_findings(builder, cycles, bank))
    if bank is not None:
        recon = reconcile_gst_bank(
            bank.months,
            bank.coverage.full_months,
            inputs.gst_returns,
            bank.window,
            tolerance_bp=cfg.tolerance_bp,
            band_bp=cfg.unit_anomaly_band_bp,
        )
        trips = find_round_trips(
            bank.txns,
            bank.classes,
            sum(f.turnover for f in bank.months),
            own_keys=frozenset(s.account_holder_key for s in bank.statements),
            window_days=cfg.round_trip_window_days,
            amount_tolerance_bp=cfg.round_trip_amount_tolerance_bp,
            min_pairs=cfg.round_trip_min_pairs,
            min_share_bp=cfg.round_trip_min_share_bp,
            known_distinct=frozenset(s.account_holder_key for s in inputs.statements),
        )
        _round_trip_findings(builder, trips, cfg)
        holders = frozenset(s.account_holder_key for s in inputs.statements)
        dressing = find_window_dressing(
            bank.txns,
            bank.months,
            bank.periods,
            last_days=cfg.window_dress_last_days,
            inflow_share_bp=cfg.window_dress_inflow_share_bp,
            known_distinct=holders,
        )
        _window_dressing_findings(builder, dressing)
        related = find_related_parties(
            bank.txns,
            inputs.kyc_packs,
            flagged_party_keys=_flagged_parties(trips, cycles),
            known_distinct=holders,
        )
        _related_party_findings(builder, related)
        reversals = find_reversal_pattern(bank.txns)
        _reversal_findings(builder, reversals)
        ratio = _ratio_metric(bank, recon, case_id, run_no)
    flagged = _flagged_credits(bank, trips, cycles, reversals)
    applied = _applied(inputs, bank, run_no) if bank is not None else None
    answer = (
        applied
        if applied is not None and flagged and applied.left_out == flagged & applied.business.keys()
        else None
    )
    if recon is not None:
        _gst_findings(builder, recon, flagged, cfg, answer)

    messages = tuple(
        m
        for m in (
            _recheck_message(
                inputs,
                recon,
                flagged,
                bank,
                case_id,
                run_no,
                run_id,
                applied.left_out if applied is not None else frozenset(),
                answered=_recheck_answered(inputs, run_no),
            ),
            _integrity_message(inputs, case_id, run_no, run_id),
        )
        if m is not None
    )
    findings = tuple(builder.out)
    head = [
        name
        for name, absent in (
            (MISSING_STATEMENT, bank is None),
            (MISSING_GST, not inputs.gst_returns),
        )
        if absent
    ]
    return Plan(
        messages=messages,
        withdrawn=_withdrawn(inputs, run_no, findings),
        findings=findings,
        records=(),
        ratio=ratio,
        missing=(*head, *missing),
    )


# ------------------------------------------------------------------------------ run


def _error(code: str, exc: Exception, *, retryable: bool) -> AgentError:
    return AgentError(code=code, message=type(exc).__name__, retryable=retryable)


def _write(ctx: AgentContext, built: Plan) -> None:
    for message in built.messages:
        ctx.out.write_message(message)
    for finding in built.all_findings:
        ctx.out.write_finding(finding)
    for record in built.records:
        ctx.out.write_metric(record)
    if built.ratio is not None:  # last: the ratio marks a finished run
        ctx.out.write_metric(built.ratio)


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """``AgentFn`` for the Fraud agent (contracts.ports.AgentFn)."""
    started: datetime | None = None
    try:
        started = ctx.clock.now()  # inside the try: a failing clock must not make run raise
        inputs = read_inputs(ctx.case)
    except Exception as exc:  # e.g. a store read failure, or the clock: never raised
        return _output(ctx, inp, started, None, (_error(ERROR_INTERNAL, exc, retryable=True),))
    try:
        built = plan(inputs, inp.case_id, inp.run_no, run_id=inp.run_id)
    except FinanceInputError as exc:
        return _output(
            ctx, inp, started, None, (_error(ERROR_FINANCE_INPUT, exc, retryable=False),)
        )
    except ValidationError as exc:
        return _output(ctx, inp, started, None, (_error(ERROR_CONTRACT, exc, retryable=False),))
    except Exception as exc:  # a programmer error in the agent: never raised to the graph
        return _output(ctx, inp, started, None, (_error(ERROR_INTERNAL, exc, retryable=False),))
    try:
        _write(ctx, built)
    except Exception as exc:  # a replay rewrites the same ids, so a retry is safe
        return _output(ctx, inp, started, None, (_error(ERROR_WRITE, exc, retryable=True),))
    return _output(ctx, inp, started, built, ())


def _output(
    ctx: AgentContext,
    inp: AgentInput,
    started: datetime | None,
    built: Plan | None,
    errors: tuple[AgentError, ...],
) -> AgentOutput:
    elapsed = 0
    if started is not None:
        try:
            elapsed = (ctx.clock.now() - started) // timedelta(milliseconds=1)
        except Exception:  # a clock failing at the end never hides the run's real outcome
            elapsed = 0
    if built is None:
        status = AgentStatus.FAILED
    else:
        status = AgentStatus.INCONCLUSIVE if built.missing else AgentStatus.OK
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        findings=() if built is None else built.all_findings,
        metrics=() if built is None else built.metrics,
        messages=() if built is None else built.messages,
        missing=() if built is None else built.missing,
        errors=errors,
        duration_ms=max(0, elapsed),
    )
