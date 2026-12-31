"""Agent 1: Intake (REAL, W2-HK-06 part 4).

Owner: Hansika
Layer: L3 (agents)
Allowed imports: contracts, kernel, ports. Never ingestion: Intake reaches ingestion only through
`ctx.ingest` (an `IngestionPort`), and reads the case only through `ctx.case`.
Status: REAL (`IS_STUB = False`, Mon 7 Dec 2026). No LLM: `ctx.llm` is never read.

What it does, in order:
1. If `ctx.ingest` is wired, it runs `ingest_case(case_id, run_no)` and turns the report into findings:
   - every `BALANCE_BREAK` issue: basis CONTRADICTION, severity HIGH, citing the row (kind T). A `CARRY_FORWARD`
     break (a statement that does not start where the one before it of the same account ended, H1) is one of them;
   - every `PERIOD_GAP` issue (days missing between two statements of one account): basis MISSING, severity MEDIUM;
   - every `PAGE_SEQUENCE` issue (printed page numbers that say a page is missing, repeated or out of order, H4):
     basis RISK_INDICATOR, severity MEDIUM, citing the pages (kind P), with `issue` and `printed_numbers`;
   - every `EXTRACTION_FAILED` issue: basis MISSING, severity HIGH, with `stage`, `error_code` (an
     `ERROR_CATALOGUE` key, never free text) and `no_txn_reason`; a bank statement refused because its figures
     stop adding up in one place (`E-ING-009`) also carries `page` and `row`, and its summary names them; for
     `E-ING-011` (a page is a picture, never read) the summary says so and what to ask for;
   - scan signals, grouped per document and signal kind: `HIDDEN_TEXT`, `TAMPER_METADATA`,
     `ACTIVE_CONTENT`, `INJECTION_PHRASE`, basis RISK_INDICATOR, citing the kind S ids, at the highest
     severity the signals carry (CCR-001 C.3). Sathwik's Fraud agent cites these and never re-detects.
   If `ctx.ingest` is not wired, it says so in `missing` (`INGESTION_NOT_WIRED`) and does not pretend.
2. It checks the one document the demo cannot do without: a bank statement whose holder is the
   APPLICANT, read from `ctx.case`. None gives `DOC_MISSING` (basis MISSING, severity HIGH) and
   `missing` = `APPLICANT_BANK_STATEMENT`.
3. A document that could not be read (FAILED, REJECTED, NEEDS_PASSWORD) is named in `missing`
   (`DOCUMENT_NOT_READ:<doc_id>`), never hidden.
4. A document whose scan did not complete (an `EXTRACTION_FAILED` issue with stage `SCAN`) is named in `missing`
   (`SCAN_NOT_COMPLETE:<doc_id>`, one per document, sorted, after the `DOCUMENT_NOT_READ` entries). Intake is then
   INCONCLUSIVE; it blocks nothing by itself (CCR-008's `CHK_SCAN_SIGNAL` does).

5. When a `BALANCE_BREAK` names the row that does not add up, it tells Cash flow in one message
   (`ROW_IN_DOUBT`, decision 99), so Cash flow can also count without that row.

Status: `inconclusive` if anything is missing, `failed` if ingestion or a write raised, else `ok`. It
never raises. Finding ids are deterministic (a replay writes the same ids, so the store makes it a no-op).
Summaries are fixed sentences; no document text ever goes into a finding.

Not built yet (PLANNED): `DOC_TYPE_UNCERTAIN` (needs the classifier, W3-HK-03), `DOC_DUPLICATE` (needs the upload service,
W3-HK-02). The scanner that produces signals is W3-HK-01; until then `signals` is empty.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import Final

from saakshya.agents.talk import say
from saakshya.contracts import ERROR_CATALOGUE
from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, FactBasis, MessageKind, Severity
from saakshya.contracts.findings import Finding, FindingParamValue
from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.money import format_inr
from saakshya.contracts.ports import IngestionIssue, IngestionReport, ScanSignal, ScanSignalKind

IS_STUB: Final = False
AGENT: Final = AgentName.INTAKE

MISSING_INGESTION: Final = "INGESTION_NOT_WIRED"
MISSING_APPLICANT_STATEMENT: Final = "APPLICANT_BANK_STATEMENT"
NOT_READ_PREFIX: Final = "DOCUMENT_NOT_READ:"
SCAN_NOT_COMPLETE_PREFIX: Final = "SCAN_NOT_COMPLETE:"
"""One entry per document whose scan did not complete (item 38(a)): the scan failed, said it was incomplete or dropped
signals (an `EXTRACTION_FAILED` issue with stage `SCAN`, #316). It makes Intake INCONCLUSIVE and blocks nothing by
itself: CCR-008's `CHK_SCAN_SIGNAL` does the blocking."""
UNHANDLED_PREFIX: Final = "UNHANDLED_ISSUE:"
UNREAD_STATUSES: Final = frozenset({"FAILED", "REJECTED", "NEEDS_PASSWORD"})
EV_IDS_CAP: Final = 60

ROW_DOUBT_CODE: Final = "ROW_IN_DOUBT"

ERROR_INGESTION: Final = "INTAKE_INGESTION_FAILED"
FIGURES_CODE: Final = ERROR_CATALOGUE["E-ING-009"].code
"""A statement refused because its figures stop adding up in one place carries the page and row (H3)."""
ERROR_WRITE: Final = "INTAKE_WRITE_FAILED"

OPENING_SUMMARY: Final = (
    "The statement prints no opening balance, so its first row could not be checked against it."
)
PICTURE_CODE: Final = ERROR_CATALOGUE["E-ING-011"].code
PICTURE_SUMMARY: Final = (
    "A page of this document is a picture (a scan or a photo). The app does not read pictures, so the document was "
    "not used. Ask the customer for the original PDF, not a scan or a photo."
)
PAGE_SEQUENCE_SAID: Final[dict[str, str]] = {
    "MISSING": "a page is missing. Its rows are not in the analysis. Ask the customer for the full statement from "
    "the bank.",
    "DUPLICATE_PAGE": "a page appears twice. Ask the customer for the statement as the bank sent it.",
    "OUT_OF_ORDER": "the pages are not in order. Ask the customer for the statement as the bank sent it.",
}
SUMMARY: Final[dict[str, str]] = {
    "BALANCE_BREAK": "The printed running balance does not add up on this statement.",
    "EXTRACTION_FAILED": "Part of a document could not be extracted and was not used.",
    "DOC_MISSING": "No bank statement of the applicant could be used.",
    "HIDDEN_TEXT": "A document contains text that is hidden from a reader.",
    "TAMPER_METADATA": "A document's metadata suggests it was edited after it was produced.",
    "ACTIVE_CONTENT": "A document contains active content (detected, never executed).",
    "INJECTION_PHRASE": "A document contains an instruction-like phrase (treated as data).",
}

SIGNAL_CODE: Final[dict[ScanSignalKind, str]] = {
    ScanSignalKind.HIDDEN_TEXT_WHITE: "HIDDEN_TEXT",
    ScanSignalKind.HIDDEN_TEXT_TINY: "HIDDEN_TEXT",
    ScanSignalKind.HIDDEN_TEXT_OFFPAGE: "HIDDEN_TEXT",
    ScanSignalKind.HIDDEN_TEXT_COVERED: "HIDDEN_TEXT",
    ScanSignalKind.HIDDEN_TEXT_INVISIBLE_MODE: "HIDDEN_TEXT",
    ScanSignalKind.ZERO_WIDTH_OR_HOMOGLYPH: "HIDDEN_TEXT",
    ScanSignalKind.METADATA_ANOMALY: "TAMPER_METADATA",
    ScanSignalKind.MULTIPLE_REVISIONS: "TAMPER_METADATA",
    ScanSignalKind.EDITOR_PRODUCER: "TAMPER_METADATA",
    ScanSignalKind.EMBEDDED_FILE: "ACTIVE_CONTENT",
    ScanSignalKind.JAVASCRIPT_ACTION: "ACTIVE_CONTENT",
    ScanSignalKind.INJECTION_PHRASE: "INJECTION_PHRASE",
}

_SEVERITY_ORDER: Final = (
    Severity.INFO,
    Severity.LOW,
    Severity.MEDIUM,
    Severity.HIGH,
    Severity.CRITICAL,
)


def finding_id(case_id: str, run_no: int, code: str, key: str) -> str:
    """Deterministic: the same finding in a replay keeps its id."""
    digest = hashlib.sha256(f"{case_id}|{run_no}|{AGENT.value}|{code}|{key}".encode()).hexdigest()
    return "FND-" + digest[:40]


def _summary(code: str, params: dict[str, FindingParamValue]) -> str:
    if params.get("stage") == "OPENING":
        return OPENING_SUMMARY
    page, row = params.get("page"), params.get("row")
    if params.get("error_code") == FIGURES_CODE and isinstance(page, int) and isinstance(row, int):
        return (
            f"The figures in this bank statement do not add up near page {page}, row {row}, so it was not used. "
            "Ask the customer for a fresh copy of the statement from the bank."
        )
    stated, computed = params.get("stated_paise"), params.get("computed_paise")
    if params.get("break_kind") == "ROW" and isinstance(stated, int) and isinstance(computed, int):
        return (
            f"At the marked row the statement prints a balance of {format_inr(stated)}, but its own "
            f"amounts give {format_inr(computed)}. A number was changed or misprinted."
        )
    if (
        params.get("break_kind") == "CARRY_FORWARD"
        and isinstance(stated, int)
        and isinstance(computed, int)
    ):
        return (
            f"This statement opens with a balance of {format_inr(stated)}, but the statement before it of the same "
            f"account closes at {format_inr(computed)}. The two do not follow each other."
        )
    if code == "PAGE_SEQUENCE" and params.get("issue") in PAGE_SEQUENCE_SAID:
        return (
            f"The pages of this bank statement are numbered {params.get('printed_numbers')}, so "
            f"{PAGE_SEQUENCE_SAID[str(params.get('issue'))]}"
        )
    if params.get("error_code") == PICTURE_CODE:
        return PICTURE_SUMMARY
    if code == "PERIOD_GAP":
        return (
            f"No bank statement of this account covers {params.get('from_label')} to "
            f"{params.get('to_label')}, between two statements that were sent."
        )
    return SUMMARY[code]


def _finding(
    inp: AgentInput,
    code: str,
    key: str,
    severity: Severity,
    basis: FactBasis,
    params: dict[str, FindingParamValue],
    ev_ids: Iterable[str] = (),
) -> Finding:
    return Finding(
        finding_id=finding_id(inp.case_id, inp.run_no, code, key),
        code=code,
        severity=severity,
        basis=basis,
        agent=AGENT,
        run_no=inp.run_no,
        summary=_summary(code, params),
        params=params,
        ev_ids=tuple(dict.fromkeys(ev_ids))[:EV_IDS_CAP],
    )


def _issue_findings(
    inp: AgentInput, issues: Iterable[IngestionIssue]
) -> tuple[list[Finding], list[str]]:
    """(findings, missing). An issue code this agent does not handle is named in `missing`, never
    dropped silently, so the run is inconclusive and someone looks."""
    out: list[Finding] = []
    unhandled: list[str] = []
    for index, issue in enumerate(issues):
        key = f"{issue.doc_id}|{index}"
        if issue.code == "BALANCE_BREAK":
            out.append(
                _finding(
                    inp,
                    "BALANCE_BREAK",
                    key,
                    Severity.HIGH,
                    FactBasis.CONTRADICTION,
                    {**issue.params, "doc_id": issue.doc_id},
                    issue.ev_ids,
                )
            )
        elif issue.code == "PERIOD_GAP":
            out.append(
                _finding(
                    inp,
                    "PERIOD_GAP",
                    key,
                    Severity.MEDIUM,
                    FactBasis.MISSING,
                    {**issue.params, "doc_id": issue.doc_id},
                    issue.ev_ids,
                )
            )
        elif (
            issue.code == "PAGE_SEQUENCE"
            and issue.params.get("issue") in PAGE_SEQUENCE_SAID
            and isinstance(issue.params.get("printed_numbers"), str)
            and issue.ev_ids
        ):  # anything else of this code is named as unhandled below, never turned into a finding
            out.append(
                _finding(
                    inp,
                    "PAGE_SEQUENCE",
                    key,
                    Severity.MEDIUM,
                    FactBasis.RISK_INDICATOR,
                    {**issue.params, "doc_id": issue.doc_id},
                    issue.ev_ids,
                )
            )
        elif issue.code == "EXTRACTION_FAILED":
            failed: dict[str, FindingParamValue] = {
                "stage": issue.params["stage"],
                "error_code": issue.params["error_code"],
                "no_txn_reason": "EXTRACTION_FAILED",
                "doc_id": issue.doc_id,
            }
            for where in (
                "page",
                "row",
            ):  # a statement whose figures stop adding up says where (H3)
                if isinstance(issue.params.get(where), int):
                    failed[where] = issue.params[where]
            out.append(
                _finding(
                    inp,
                    "EXTRACTION_FAILED",
                    key,
                    Severity.LOW if issue.params["stage"] == "OPENING" else Severity.HIGH,
                    FactBasis.MISSING,
                    failed,
                    issue.ev_ids,
                )
            )
        else:
            unhandled.append(UNHANDLED_PREFIX + issue.code)
    return out, sorted(set(unhandled))


def _signal_findings(inp: AgentInput, signals: Iterable[ScanSignal]) -> list[Finding]:
    groups: dict[tuple[str, str, str], list[ScanSignal]] = {}
    for signal in sorted(signals, key=lambda s: s.ev_id):
        code = SIGNAL_CODE[signal.signal_kind]
        # an injection phrase is one finding per phrase; the others are grouped per kind
        sub = signal.ev_id if code == "INJECTION_PHRASE" else signal.signal_kind.value
        groups.setdefault((signal.doc_id, code, sub), []).append(signal)
    out: list[Finding] = []
    for (doc_id, code, sub), members in sorted(groups.items()):
        severity = max((s.severity for s in members), key=_SEVERITY_ORDER.index)
        params: dict[str, FindingParamValue] = {"doc_id": doc_id}
        if code == "INJECTION_PHRASE":
            params["phrase_id"] = members[0].detector_id
        else:
            params["signal_kind"] = members[0].signal_kind.value
            if code != "ACTIVE_CONTENT":
                params["signal_count"] = len(members)
        out.append(
            _finding(
                inp,
                code,
                f"{doc_id}|{sub}",
                severity,
                FactBasis.RISK_INDICATOR,
                params,
                (s.ev_id for s in members),
            )
        )
    return out


def row_in_doubt(inp: AgentInput, findings: Iterable[Finding]) -> AgentMessage | None:
    """What Cash flow is told about the rows that do not add up, or None when no finding names a row. Only bank
    rows (kind T) are named. The id is fixed by the run, so a replay adds nothing."""
    rows = tuple(
        dict.fromkeys(
            ev_id
            for f in findings
            if f.code == "BALANCE_BREAK" and f.params.get("break_kind") == "ROW"
            for ev_id in f.ev_ids
            if parse_ev_id(ev_id).kind == "T"
        )
    )
    if not rows:
        return None
    named, them = ("One row does", "it") if len(rows) == 1 else (f"{len(rows)} rows do", "them")
    digest = hashlib.sha256(f"{inp.run_id}|{ROW_DOUBT_CODE}".encode()).hexdigest()
    return AgentMessage(
        msg_id=f"MSG-{digest[:40]}",
        run_id=inp.run_id,
        frm=AGENT,
        to=AgentName.CASH_FLOW,
        kind=MessageKind.FINDING,
        severity=Severity.HIGH,
        code=ROW_DOUBT_CODE,
        text=f"{named} not add up on the bank statement. A number was changed or misprinted. "
        f"How much money came in without {them}?",
        ev_ids=rows,
    )


def _elapsed_ms(ctx: AgentContext, started: datetime | None) -> int:
    if started is None:
        return 0
    try:
        return max(0, (ctx.clock.now() - started) // timedelta(milliseconds=1))
    except Exception:  # a failing clock never hides the run's real outcome
        return 0


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """`AgentFn` for this agent (contracts.ports.AgentFn). Never raises."""
    started: datetime | None = None
    findings: list[Finding] = []
    missing: list[str] = []
    errors: list[AgentError] = []
    messages: tuple[AgentMessage, ...] = ()
    unsent: tuple[AgentError, ...] = ()  # does not fail the agent
    try:
        started = ctx.clock.now()
        report: IngestionReport | None = None
        if ctx.ingest is None:
            missing.append(MISSING_INGESTION)
        else:
            try:
                report = ctx.ingest.ingest_case(inp.case_id, inp.run_no)
            except Exception:
                errors.append(
                    AgentError(code=ERROR_INGESTION, message="ingestion raised", retryable=False)
                )
        if report is not None:
            issue_findings, unhandled = _issue_findings(inp, report.quality)
            findings += issue_findings
            missing += unhandled
            findings += _signal_findings(inp, report.signals)
            missing += [
                NOT_READ_PREFIX + profile.doc_id
                for profile in report.documents
                if profile.parse_status in UNREAD_STATUSES
            ]
            missing += sorted(
                {
                    SCAN_NOT_COMPLETE_PREFIX + issue.doc_id
                    for issue in report.quality
                    if issue.code == "EXTRACTION_FAILED" and issue.params.get("stage") == "SCAN"
                }
            )  # one entry per document, in a stable order
        applicant = [s for s in ctx.case.bank_statements() if s.holder_role == "APPLICANT"]
        if not applicant:
            missing.append(MISSING_APPLICANT_STATEMENT)
            findings.append(
                _finding(
                    inp,
                    "DOC_MISSING",
                    "BANK_STATEMENT|APPLICANT",
                    Severity.HIGH,
                    FactBasis.MISSING,
                    {"doc_type": "BANK_STATEMENT", "no_txn_reason": "DOC_MISSING"},
                )
            )
        for finding in findings:
            ctx.out.write_finding(finding)
        messages, unsent = say(ctx, lambda: row_in_doubt(inp, findings))
    except Exception:
        errors.append(
            AgentError(code=ERROR_WRITE, message="intake could not finish", retryable=False)
        )
    if errors:
        status = AgentStatus.FAILED
    elif missing:
        status = AgentStatus.INCONCLUSIVE
    else:
        status = AgentStatus.OK
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        findings=() if errors else tuple(findings),
        messages=messages,
        missing=tuple(missing),
        errors=(*errors, *unsent),
        duration_ms=_elapsed_ms(ctx, started),
    )
