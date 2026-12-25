"""Challenger layer 1: the deterministic checklist (11 rows, `challenger_design.md` section 2).

Owner: Saket. Allowed imports: contracts, kernel. Pure: no store, no clock, no LLM, no I/O.
Status: IMPLEMENTED (W2-SK-03).

Every row is a plain function of the inputs, so the same inputs give the same objections with the
same ids and the same material fields (severity, blocker class, origin, status, phase). That is
what lets a round 2 re-raise an objection as a no-op in the store. Summaries are built from fixed
text plus ids only, never from an observed value, so they do not change either.

Decisions taken here (they follow the design table; flagged in the PR):
- One objection per trigger (rule, finding, agent, metric), except `CHK_GST_MISSING`, which gathers
  every GST finding into one objection (board 7.1) and so has an id that ignores its evidence.
- Policy's own findings (`agent == POLICY`) are skipped by `CHK_CRITICAL_FINDING` and
  `CHK_CONTRADICTION`: the same fact is already raised by `CHK_POLICY_HARD`.
- `CHK_FALLBACK_USED` and `CHK_BINDING_NOT_REQUESTED` have no evidence ids: LLM call ids and a
  proposal id are not evidence ids. They are structural for the entry-43 test (W2-SK-04).
- CRITICAL is a floor: the severity word never decides whether an objection blocks. Only
  `objection_blocks_approval` does (OPEN and RULE origin).
- `CHK_STALE_BUREAU` fires when the policy rule on `BUREAU_AGE_DAYS` failed. The limit lives in the
  policy file, once (`app.yaml`, CCR-002 item 11); this module never repeats it.
- `CHK_CONTRADICTION` is HARD in one case: a `BALANCE_BREAK` that names a changed row of the applicant's own bank
  statement. A break without a row, a row of another company, or a break right after a row that could not be read
  stays overridable.
- `CHK_NEAR_LIMIT` uses `Decimal` only. A HARD rule that passed and sits within `near_limit_pct`
  percent of its threshold is flagged.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Final

from saakshya.agents.challenger.contract_adapter import build_objection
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
from saakshya.contracts.ids import CaseId, parse_ev_id
from saakshya.contracts.metrics import Metric
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal
from saakshya.kernel.policy import PolicyBundle

CHECKLIST_CODES: Final[tuple[str, ...]] = (
    "CHK_POLICY_HARD",
    "CHK_CRITICAL_FINDING",
    "CHK_AGENT_FAILED",
    "CHK_AGENT_INCONCLUSIVE",
    "CHK_GST_MISSING",
    "CHK_FALLBACK_USED",
    "CHK_MISSING_MONTHS",
    "CHK_STALE_BUREAU",
    "CHK_NEAR_LIMIT",
    "CHK_CONTRADICTION",
    "CHK_BINDING_NOT_REQUESTED",
    "CHK_SCAN_SIGNAL",
)

# Findings that are tamper or identity signals: a CRITICAL one is HARD, any other is overridable.
HARD_FINDING_CODES: Final = frozenset(
    {
        "TAMPER_METADATA",
        "HIDDEN_TEXT",
        "ACTIVE_CONTENT",
        "INJECTION_PHRASE",
        "KYC_IDENTITY_MISMATCH",
    }
)
# Mandatory metrics: an INCONCLUSIVE one is a HARD objection (design 1(c)); Nikhil, 7 Dec: only
# these three. DSCR_BANK_PROXY and DSCR_PROFORMA are not mandatory: a borrower with no EMIs has no
# debt service to divide by, and that must not block.
MANDATORY_METRIC_CODES: Final = frozenset({"DSCR", "BANK_TO_GST_RATIO", "GST_TURNOVER"})
GST_FINDING_CODES: Final = frozenset({"MISSING_FILING", "PERIOD_GAP"})
BUREAU_AGE_FACT: Final = "BUREAU_AGE_DAYS"
DEFAULT_NEAR_LIMIT_PCT: Final = 10


@dataclass(frozen=True)
class ChecklistInputs:
    """Everything the checklist reads. Statuses come from the run, not from the store."""

    case_id: CaseId
    run_no: int
    policy_results: Sequence[PolicyResult] = ()
    findings: Sequence[Finding] = ()
    metrics: Sequence[Metric] = ()
    proposals: Sequence[LoanProposal] = ()
    agent_statuses: Mapping[AgentName, AgentStatus] = field(default_factory=dict)
    bundle: PolicyBundle | None = None
    near_limit_pct: int = DEFAULT_NEAR_LIMIT_PCT
    applicant_rows: Set[str] = frozenset()
    """Evidence ids of the rows of the applicant's own bank statements."""


def _obj(
    inp: ChecklistInputs,
    code: str,
    severity: Severity,
    blocker: BlockerClass,
    owner: AgentName,
    summary: str,
    ev_ids: Iterable[str],
    *,
    discriminator: str,
    id_from_evidence: bool = True,
) -> Objection:
    evidence = tuple(dict.fromkeys(ev_ids))
    return build_objection(
        case_id=inp.case_id,
        run_no=inp.run_no,
        code=code,
        severity=severity,
        blocker_class=blocker,
        owner_agent=owner,
        summary=summary,
        ev_ids=evidence,
        phase="PRE_CAM",
        discriminator=discriminator,
        id_from_evidence=id_from_evidence,
        checklist_item_id=code,
    )


def _policy_hard(inp: ChecklistInputs) -> list[Objection]:
    return [
        _obj(
            inp,
            "CHK_POLICY_HARD",
            Severity.CRITICAL,
            BlockerClass.HARD,
            AgentName.POLICY,
            f"HARD policy rule {r.rule_id} ({r.clause_ref}) did not pass.",
            r.input_ev_ids,
            discriminator=r.rule_id,
        )
        for r in inp.policy_results
        if r.kind is RuleKind.HARD and r.outcome in ("FAIL", "UNKNOWN")
    ]


def _open_non_policy(findings: Sequence[Finding]) -> list[Finding]:
    return [
        f for f in findings if f.status is ObjectionStatus.OPEN and f.agent is not AgentName.POLICY
    ]


def _critical_finding(inp: ChecklistInputs) -> list[Objection]:
    out = []
    for f in _open_non_policy(inp.findings):
        if f.severity is not Severity.CRITICAL:
            continue
        blocker = BlockerClass.HARD if f.code in HARD_FINDING_CODES else BlockerClass.OVERRIDABLE
        out.append(
            _obj(
                inp,
                "CHK_CRITICAL_FINDING",
                Severity.CRITICAL,
                blocker,
                AgentName.FRAUD,
                f"An open CRITICAL finding {f.code} needs an officer's attention.",
                f.ev_ids,
                discriminator=f.finding_id,
            )
        )
    return out


# CCR-008: scanner finding codes that raise an overridable objection at MEDIUM or HIGH. A CRITICAL
# one stays `CHK_CRITICAL_FINDING` (HARD for these codes), so one finding never raises two objections.
SCAN_FINDING_CODES: Final = frozenset(
    {"HIDDEN_TEXT", "TAMPER_METADATA", "ACTIVE_CONTENT", "INJECTION_PHRASE"}
)
SCAN_STAGE: Final = "SCAN"
"""`params["stage"]` of an Intake `EXTRACTION_FAILED` finding that came from a failed or incomplete
scan. Ingestion must set it (CCR-008 addendum); a parse failure uses TEXT or TABLE and is not decided."""
_SCAN_SEVERITIES: Final = frozenset({Severity.MEDIUM, Severity.HIGH})
SCAN_SIGNAL_TEXT: Final = (
    "A document scan found {code}; an officer must review the document before approval."
)
SCAN_FAILED_TEXT: Final = (
    "A document scan did not finish; an officer must review the document before approval."
)


def _scan_signal(inp: ChecklistInputs) -> list[Objection]:
    """CCR-008: one OVERRIDABLE objection per OPEN Intake scanner finding at MEDIUM or HIGH, and per
    OPEN Intake scan failure. The text is fixed (the finding's code is a registered enum value, never
    document text). LOW, INFO and CRITICAL raise nothing here."""
    out = []
    for f in _open_non_policy(inp.findings):
        if f.agent is not AgentName.INTAKE:
            continue
        if f.code in SCAN_FINDING_CODES and f.severity in _SCAN_SEVERITIES:
            text = SCAN_SIGNAL_TEXT.format(code=f.code)
        elif f.code == "EXTRACTION_FAILED" and f.params.get("stage") == SCAN_STAGE:
            text = SCAN_FAILED_TEXT
        else:
            continue
        out.append(
            _obj(
                inp,
                "CHK_SCAN_SIGNAL",
                f.severity,
                BlockerClass.OVERRIDABLE,
                AgentName.INTAKE,
                text,
                f.ev_ids,
                discriminator=f.finding_id,
            )
        )
    return out


def _agent_failed(inp: ChecklistInputs) -> list[Objection]:
    return [
        _obj(
            inp,
            "CHK_AGENT_FAILED",
            Severity.CRITICAL,
            BlockerClass.HARD,
            agent,
            f"Agent {agent.value} failed, so its part of the analysis is missing.",
            (),
            discriminator=agent.value,
        )
        for agent, status in sorted(inp.agent_statuses.items(), key=lambda kv: kv[0].value)
        if status is AgentStatus.FAILED
    ]


def _agent_inconclusive(inp: ChecklistInputs) -> list[Objection]:
    return [
        _obj(
            inp,
            "CHK_AGENT_INCONCLUSIVE",
            Severity.CRITICAL,
            BlockerClass.HARD,
            m.agent,
            f"Mandatory metric {m.code} could not be concluded.",
            m.input_ev_ids,
            discriminator=f"{m.agent.value}|{m.code}",
        )
        for m in inp.metrics
        if m.status is MetricStatus.INCONCLUSIVE and m.code in MANDATORY_METRIC_CODES
    ]


def _is_gst_gap(f: Finding) -> bool:
    if f.code == "MISSING_FILING":
        return True
    return f.code == "PERIOD_GAP" and str(f.params.get("doc_type", "")).upper().startswith("GST")


def _gst_missing(inp: ChecklistInputs) -> list[Objection]:
    gaps = [
        f for f in _open_non_policy(inp.findings) if f.code in GST_FINDING_CODES and _is_gst_gap(f)
    ]
    if not gaps:
        return []
    # MISSING_FILING comes from Fraud and PERIOD_GAP from Intake: one objection either way, owned
    # by Fraud when it saw a missing filing, else by Intake.
    owner = AgentName.FRAUD if any(f.code == "MISSING_FILING" for f in gaps) else AgentName.INTAKE
    return [
        _obj(
            inp,
            "CHK_GST_MISSING",
            Severity.CRITICAL,
            BlockerClass.OVERRIDABLE,
            owner,
            "A GST filing is missing or a GST period is not covered.",
            (ev for f in gaps for ev in f.ev_ids),
            discriminator="GST",
            id_from_evidence=False,
        )
    ]


def _fallback_used(inp: ChecklistInputs) -> list[Objection]:
    return [
        _obj(
            inp,
            "CHK_FALLBACK_USED",
            Severity.LOW,
            BlockerClass.OVERRIDABLE,
            agent,
            f"Agent {agent.value} used its fallback path.",
            (),
            discriminator=agent.value,
        )
        for agent, status in sorted(inp.agent_statuses.items(), key=lambda kv: kv[0].value)
        if status is AgentStatus.FALLBACK
    ]


def _missing_months(inp: ChecklistInputs) -> list[Objection]:
    """One objection per agent and metric code, however many PARTIAL metrics of that code there
    are (a monthly metric has one per month). The id ignores evidence and the evidence is merged,
    so it does not move when a month is added or recovered."""
    groups: dict[tuple[str, str], list[Metric]] = {}
    for m in inp.metrics:
        if m.status is MetricStatus.PARTIAL:
            groups.setdefault((m.agent.value, m.code), []).append(m)
    return [
        _obj(
            inp,
            "CHK_MISSING_MONTHS",
            Severity.MEDIUM,
            BlockerClass.OVERRIDABLE,
            metrics[0].agent,
            f"Metric {code} was computed on part of the period only.",
            (ev for m in metrics for ev in m.input_ev_ids),
            discriminator=f"{agent}|{code}",
            id_from_evidence=False,
        )
        for (agent, code), metrics in sorted(groups.items())
    ]


def _stale_bureau(inp: ChecklistInputs) -> list[Objection]:
    if inp.bundle is None:
        return []
    stale_rules = {r.rule_id for r in inp.bundle.rules if r.fact_code == BUREAU_AGE_FACT}
    return [
        _obj(
            inp,
            "CHK_STALE_BUREAU",
            Severity.MEDIUM,
            BlockerClass.OVERRIDABLE,
            AgentName.INTAKE,
            "The bureau report is older than the policy allows.",
            r.input_ev_ids,
            discriminator=r.rule_id,
        )
        for r in inp.policy_results
        if r.rule_id in stale_rules and r.outcome == "FAIL"
    ]


def _is_near(observed: Decimal, threshold: Decimal, operator: str, pct: int) -> bool:
    """Within `pct` percent of the threshold, on the passing side. Integer percent, `Decimal`."""
    if threshold <= 0:
        return False
    margin = threshold * Decimal(pct) / Decimal(100)
    if operator in ("LTE", "LT"):
        return threshold - margin <= observed <= threshold
    if operator in ("GTE", "GT"):
        return threshold <= observed <= threshold + margin
    return False


def near_limit_results(
    bundle: PolicyBundle | None, results: Sequence[PolicyResult], pct: int
) -> list[tuple[PolicyResult, Decimal, Decimal]]:
    """The HARD rules that passed within `pct` percent of their limit: (result, observed, threshold)."""
    if bundle is None:
        return []
    rules = {r.rule_id: r for r in bundle.rules if r.kind.value == RuleKind.HARD.value}
    out = []
    for r in results:
        rule = rules.get(r.rule_id)
        if rule is None or r.outcome != "PASS" or isinstance(rule.threshold, bool):
            continue
        try:
            observed = Decimal(r.value_shown)
            threshold = Decimal(str(rule.threshold))
        except (InvalidOperation, ValueError):
            continue
        if _is_near(observed, threshold, str(rule.operator), pct):
            out.append((r, observed, threshold))
    return out


def _near_limit(inp: ChecklistInputs) -> list[Objection]:
    return [
        _obj(
            inp,
            "CHK_NEAR_LIMIT",
            Severity.MEDIUM,
            BlockerClass.OVERRIDABLE,
            AgentName.POLICY,
            f"HARD rule {r.rule_id} passed close to its limit.",
            r.input_ev_ids,
            discriminator=r.rule_id,
        )
        for r, _, _ in near_limit_results(inp.bundle, inp.policy_results, inp.near_limit_pct)
    ]


CHANGED_ROW_TEXT: Final = (
    "A row of the applicant's bank statement does not add up, so the statement can't be trusted. "
    "Ask for a fresh one from the bank."
)


def _is_changed_row(f: Finding, inp: ChecklistInputs, unread: Set[tuple[str, int]]) -> bool:
    """The finding names a changed row of the applicant's statement. When a row can't be read, the balance breaks on
    the row after it (same page, or the top of the next), so a break there is not taken as a change."""
    if f.code != "BALANCE_BREAK" or f.params.get("break_kind") != "ROW":
        return False
    rows = [parse_ev_id(e) for e in f.ev_ids if e in inp.applicant_rows]
    return any(not {(r.doc_short, r.page), (r.doc_short, r.page - 1)} & unread for r in rows)


def _contradiction(inp: ChecklistInputs) -> list[Objection]:
    findings = _open_non_policy(inp.findings)
    unread = {
        (page.doc_short, page.page)
        for f in findings
        if f.code == "EXTRACTION_FAILED" and f.params.get("stage") == "TABLE"
        for page in map(parse_ev_id, f.ev_ids)
    }
    out = []
    for f in findings:
        if f.basis is not FactBasis.CONTRADICTION:
            continue
        changed = _is_changed_row(f, inp, unread)
        out.append(
            _obj(
                inp,
                "CHK_CONTRADICTION",
                Severity.HIGH,
                BlockerClass.HARD if changed else BlockerClass.OVERRIDABLE,
                AgentName.FRAUD,
                CHANGED_ROW_TEXT
                if changed
                else f"Finding {f.code} contradicts a document or another figure.",
                f.ev_ids,
                discriminator=f.finding_id,
            )
        )
    return out


def _binding_not_requested(inp: ChecklistInputs) -> list[Objection]:
    return [
        _obj(
            inp,
            "CHK_BINDING_NOT_REQUESTED",
            Severity.INFO,
            BlockerClass.OVERRIDABLE,
            AgentName.STRUCTURING,
            "The proposed loan is limited by a constraint, not by the amount requested.",
            (),
            discriminator=p.proposal_id,
        )
        for p in inp.proposals
        if p.binding_constraint != "REQUESTED"
    ]


def run_checklist(inp: ChecklistInputs) -> tuple[Objection, ...]:
    """All 12 rows, in the design's order (the scan row, CCR-008, last). Ids are unique within the result."""
    rows = (
        _policy_hard,
        _critical_finding,
        _agent_failed,
        _agent_inconclusive,
        _gst_missing,
        _fallback_used,
        _missing_months,
        _stale_bureau,
        _near_limit,
        _contradiction,
        _binding_not_requested,
        _scan_signal,
    )
    objections = [o for row in rows for o in row(inp)]
    return tuple({o.objection_id: o for o in objections}.values())
