"""Identity facts for the Credit-Risk agent: `KYC_MATCH` and `UDYAM_VALID`, with the findings they raise.

Owner: Rishith. Pure and deterministic: parsed records in, results out. No I/O, no clock, no LLM, no store.
Design: credit_risk_design.md sections 2.3 to 2.5 and 3. The rules written down here (Week 2, W2-RS-02):

Evidence first. A comparison is used only when both values are present AND both cite their field evidence
(`field_ev_ids[<field>]`). A value without evidence cannot be shown to the officer, so it is never used to say
"match"; the comparison is reported in `missing` as `NO_EVIDENCE:<what>` instead.

`KYC_MATCH` (anchor: the applicant's KYC pack, `subject == "APPLICANT"`, chosen by the fact table):
- Required comparisons: name and PAN, KYC pack against the loan application.
- Optional comparisons (used only when the document is there): name and PAN against the applicant's COMMERCIAL
  bureau report; the PAN embedded in the application's GSTIN (characters 3 to 12) against the KYC PAN.
- 0 when any comparison is a MISMATCH (finding `KYC_IDENTITY_MISMATCH`, CRITICAL, both sides cited).
- None (INCONCLUSIVE) when there is no mismatch but a required comparison could not be made.
- 1 otherwise. A POSSIBLE name keeps 1 and raises `KYC_IDENTITY_POSSIBLE` (MEDIUM): an officer must look.
- Not checked in Week 2: dates of incorporation (section 2.5). The fixtures carry no date evidence yet; this
  is listed as PLANNED in the design note, never reported as checked.
- The Udyam record is not part of `KYC_MATCH`: its name and PAN are checked once, in `UDYAM_VALID`, so one
  fact never raises two findings.
- A GSTIN whose structure fails for another reason (for example an unknown state code) is listed in `missing` as
  `INVALID_ID:GSTIN:<reason>`; it does not decide `KYC_MATCH`. There is no finding code for it in the contract.

`UDYAM_VALID` (section 2.3): checks in a fixed order FORMAT, NAME, PAN, ENTERPRISE_CLASS.
- 0 when any check FAILS (finding `UDYAM_INVALID`, HIGH, `failed_check` = the first failing check).
- None (INCONCLUSIVE) when nothing failed but a check could not be made (no record, no KYC anchor, no evidence).
- 1 when every check passed with evidence. NAME needs a MATCH: POSSIBLE is not upgraded (design 2.3).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Final, Literal

from saakshya.agents.credit_risk.identity import check_gstin, check_pan, check_udyam, compare_names
from saakshya.contracts.enums import FactBasis, Severity
from saakshya.contracts.parsed import (
    BankStatement,
    BureauReport,
    FinancialStatements,
    GstReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)

UDYAM_CHECK_ORDER: Final[tuple[str, ...]] = ("FORMAT", "NAME", "PAN", "ENTERPRISE_CLASS")

FieldsWithEvidence = (
    KycPack
    | LoanApplication
    | BureauReport
    | UdyamRecord
    | GstReturn
    | FinancialStatements
    | BankStatement
)


@dataclass(frozen=True)
class Issue:
    """One finding to write. `key` makes its id deterministic within a run."""

    code: str
    severity: Severity
    basis: FactBasis
    summary: str
    params: dict[str, str | int | bool]
    ev_ids: tuple[str, ...]
    key: str


@dataclass(frozen=True)
class FlagResult:
    """A BOOL fact: `value` 1, 0, or None (INCONCLUSIVE). `ev_ids` are the field evidence actually compared."""

    value: Literal[0, 1] | None
    ev_ids: tuple[str, ...]
    issues: tuple[Issue, ...]
    missing: tuple[str, ...]


@dataclass
class _Acc:
    ev_ids: set[str] = field(default_factory=set)
    issues: list[Issue] = field(default_factory=list)
    missing: set[str] = field(default_factory=set)
    unchecked_required: bool = False
    mismatch: bool = False


def _ev(model: FieldsWithEvidence, name: str) -> str | None:
    return model.field_ev_ids.get(name)


def _usable_name(text: str | None) -> str | None:
    """A name with no usable words is a missing name, never a mismatch (design 2.4)."""
    if text is None:
        return None
    try:
        compare_names(text, text)
    except ValueError:
        return None
    return text


def _compare(
    acc: _Acc,
    *,
    what: Literal["NAME", "PAN"],
    kyc: KycPack,
    other: FieldsWithEvidence,
    other_label: str,
    other_value: str | None,
    other_field: str,
    required: bool,
) -> None:
    kyc_field = "name" if what == "NAME" else "pan"
    kyc_value = kyc.name if what == "NAME" else kyc.pan
    if what == "NAME":
        kyc_value, other_value = _usable_name(kyc_value), _usable_name(other_value)
    label = f"{what}:{other_label}"
    if kyc_value is None or other_value is None:
        if required:
            acc.unchecked_required = True
            acc.missing.add(f"MISSING_FIELD:KYC_MATCH:{label}")
        return
    kyc_ev, other_ev = _ev(kyc, kyc_field), _ev(other, other_field)
    if kyc_ev is None or other_ev is None:
        if required:
            acc.unchecked_required = True
        acc.missing.add(f"NO_EVIDENCE:KYC_MATCH:{label}")
        return
    pair = (kyc_ev, other_ev)
    doc_pair = f"KYC/{other_label}"
    if what == "NAME":
        outcome = compare_names(kyc_value, other_value)
        acc.ev_ids.update(pair)
        if outcome.outcome == "POSSIBLE":
            acc.issues.append(
                Issue(
                    code="KYC_IDENTITY_POSSIBLE",
                    severity=Severity.MEDIUM,
                    basis=FactBasis.INFERRED,
                    summary=f"Name on {other_label} only possibly matches the KYC name "
                    f"({outcome.reason}); an officer must check.",
                    params={"field": "NAME", "doc_pair": doc_pair, "match_level": "POSSIBLE"},
                    ev_ids=tuple(sorted(pair)),
                    key=f"POSSIBLE|NAME|{doc_pair}",
                )
            )
        elif outcome.outcome == "MISMATCH":
            _mismatch(acc, "NAME", doc_pair, pair)
        return
    left, right = check_pan(kyc_value), check_pan(other_value)
    if not left.valid:
        if required:
            acc.unchecked_required = True
        acc.missing.add(f"INVALID_ID:PAN:KYC:{left.reason}")
        return
    acc.ev_ids.update(pair)
    if not right.valid or left.canonical != right.canonical:
        _mismatch(acc, "PAN", doc_pair, pair)


_OTHER_COMPANY: Final = (
    "carries another name than the KYC record. It may belong to another company."
)
_MISMATCH_TEXT: Final[dict[tuple[str, str], str]] = {
    ("NAME", "GST RETURN"): f"The GST return {_OTHER_COMPANY}",
    ("NAME", "FINANCIAL STATEMENTS"): f"The financial statements page {_OTHER_COMPANY}",
    ("NAME", "BANK STATEMENT"): f"The bank statement {_OTHER_COMPANY}",
}


def _mismatch(acc: _Acc, what: str, doc_pair: str, pair: tuple[str, str]) -> None:
    acc.mismatch = True
    acc.issues.append(
        Issue(
            code="KYC_IDENTITY_MISMATCH",
            severity=Severity.CRITICAL,
            basis=FactBasis.CONTRADICTION,
            summary=_MISMATCH_TEXT.get(
                (what, doc_pair.partition("/")[2]),
                f"{what.replace('_', ' ')} differs between {doc_pair.replace('/', ' and ')}.",
            ),
            params={"field": what, "doc_pair": doc_pair},
            ev_ids=tuple(sorted(pair)),
            key=f"MISMATCH|{what}|{doc_pair}",
        )
    )


def _gstin_pan(acc: _Acc, kyc: KycPack, application: LoanApplication) -> None:
    if application.gstin is None or kyc.pan is None:
        return
    gstin_ev, pan_ev = _ev(application, "gstin"), _ev(kyc, "pan")
    if gstin_ev is None or pan_ev is None:
        acc.missing.add("NO_EVIDENCE:KYC_MATCH:GSTIN_PAN:APPLICATION")
        return
    structure = check_gstin(application.gstin)
    if not structure.valid:
        acc.missing.add(f"INVALID_ID:GSTIN:{structure.reason}")
    canonical = structure.canonical
    kyc_pan = check_pan(kyc.pan)
    if canonical is None or len(canonical) != 15 or not kyc_pan.valid:
        return
    pair = (gstin_ev, pan_ev)
    acc.ev_ids.update(pair)
    if canonical[2:12] != kyc_pan.canonical:
        _mismatch(acc, "GSTIN_PAN", "KYC/APPLICATION", pair)


def kyc_match(
    *,
    applicant_kyc: KycPack | None,
    application: LoanApplication | None,
    bureau: BureauReport | None,
    gst_returns: Sequence[GstReturn] = (),
    accounts: Sequence[FinancialStatements] = (),
    statements: Sequence[BankStatement] = (),
) -> FlagResult:
    """`KYC_MATCH` from the applicant's KYC pack, the one loan application and the applicant's COMMERCIAL
    bureau report (any of them may be None; the fact table already chose exactly one or None)."""
    acc = _Acc()
    if applicant_kyc is None or application is None:
        acc.unchecked_required = True
        acc.missing.add("MISSING_SOURCE:KYC_MATCH")
        return _flag(acc)
    kyc = applicant_kyc
    _compare(
        acc,
        what="NAME",
        kyc=kyc,
        other=application,
        other_label="APPLICATION",
        other_value=application.applicant_name,
        other_field="applicant_name",
        required=True,
    )
    _compare(
        acc,
        what="PAN",
        kyc=kyc,
        other=application,
        other_label="APPLICATION",
        other_value=application.pan,
        other_field="pan",
        required=True,
    )
    _gstin_pan(acc, kyc, application)
    if bureau is not None:
        _compare(
            acc,
            what="NAME",
            kyc=kyc,
            other=bureau,
            other_label="BUREAU",
            other_value=bureau.name,
            other_field="name",
            required=False,
        )
        _compare(
            acc,
            what="PAN",
            kyc=kyc,
            other=bureau,
            other_label="BUREAU",
            other_value=bureau.pan,
            other_field="pan",
            required=False,
        )
    # Every paper must be of the same business: another company's GST return or accounts would lend it their sales.
    for gst in gst_returns:
        _compare(
            acc,
            what="NAME",
            kyc=kyc,
            other=gst,
            other_label="GST RETURN",
            other_value=gst.legal_name,
            other_field="legal_name",
            required=False,
        )
    for statement in accounts:
        _compare(
            acc,
            what="NAME",
            kyc=kyc,
            other=statement,
            other_label="FINANCIAL STATEMENTS",
            other_value=statement.entity_name,
            other_field="entity_name",
            required=False,
        )
    for bank in statements:
        if bank.holder_role != "APPLICANT":
            continue
        _compare(
            acc,
            what="NAME",
            kyc=kyc,
            other=bank,
            other_label="BANK STATEMENT",
            other_value=bank.holder_name,
            other_field="holder_name",
            required=False,
        )
    return _flag(acc)


def _flag(acc: _Acc) -> FlagResult:
    value: Literal[0, 1] | None
    if acc.mismatch:
        value = 0
    elif acc.unchecked_required or not acc.ev_ids:
        value = None  # a match is never claimed without cited evidence
    else:
        value = 1
    issues = tuple(sorted(acc.issues, key=lambda i: i.key))
    return FlagResult(value, tuple(sorted(acc.ev_ids)), issues, tuple(sorted(acc.missing)))


def udyam_valid(*, records: tuple[UdyamRecord, ...], applicant_kyc: KycPack | None) -> FlagResult:
    """`UDYAM_VALID` from exactly one Udyam record, checked against the applicant's KYC pack."""
    if len(records) != 1:
        reason = "AMBIGUOUS_SOURCE" if records else "MISSING_SOURCE"
        return FlagResult(None, (), (), (f"{reason}:UDYAM_RECORD",))
    record = records[0]
    passed: list[str] = []
    unchecked: list[str] = []
    ev_ids: set[str] = set()
    failure: tuple[str, tuple[str, ...]] | None = None

    def fail(check: str, evidence: tuple[str | None, ...]) -> None:
        nonlocal failure
        cited = tuple(sorted({e for e in evidence if e is not None}))
        if not cited:
            unchecked.append(check)
            return
        if failure is None:
            failure = (check, cited)

    def ok(check: str, evidence: tuple[str | None, ...]) -> None:
        if any(e is None for e in evidence):
            unchecked.append(check)
            return
        passed.append(check)
        ev_ids.update(e for e in evidence if e is not None)

    number_ev = _ev(record, "registration_number")
    if record.registration_number is None:
        unchecked.append("FORMAT")
    elif check_udyam(record.registration_number).valid:
        ok("FORMAT", (number_ev,))
    else:
        fail("FORMAT", (number_ev,))

    kyc_name = _usable_name(applicant_kyc.name) if applicant_kyc is not None else None
    record_name = _usable_name(record.name)
    if kyc_name is None or record_name is None or applicant_kyc is None:
        unchecked.append("NAME")
    else:
        name_ev = (_ev(record, "name"), _ev(applicant_kyc, "name"))
        if None in name_ev:
            unchecked.append("NAME")
        elif compare_names(record_name, kyc_name).outcome == "MATCH":
            ok("NAME", name_ev)
        else:
            fail("NAME", name_ev)

    if applicant_kyc is None or applicant_kyc.pan is None or record.pan is None:
        unchecked.append("PAN")
    else:
        pan_ev = (_ev(record, "pan"), _ev(applicant_kyc, "pan"))
        kyc_pan, record_pan = check_pan(applicant_kyc.pan), check_pan(record.pan)
        if None in pan_ev or not kyc_pan.valid:
            unchecked.append("PAN")
        elif record_pan.valid and record_pan.canonical == kyc_pan.canonical:
            ok("PAN", pan_ev)
        else:
            fail("PAN", pan_ev)

    if record.enterprise_class is None or not record.enterprise_class.strip():
        fail("ENTERPRISE_CLASS", tuple(record.field_ev_ids.values()))
    else:
        ok("ENTERPRISE_CLASS", (_ev(record, "enterprise_class"),))

    missing = tuple(sorted(f"UNCHECKED:UDYAM_VALID:{c}" for c in unchecked))
    if failure is not None:
        check, cited = failure
        issue = Issue(
            code="UDYAM_INVALID",
            severity=Severity.HIGH,
            basis=FactBasis.CONTRADICTION,
            summary=f"Udyam registration failed the {check.replace('_', ' ').lower()} check.",
            params={"failed_check": check},
            ev_ids=cited,
            key="UDYAM_INVALID",
        )
        return FlagResult(0, cited, (issue,), missing)
    if unchecked:
        return FlagResult(None, (), (), missing)
    return FlagResult(1, tuple(sorted(ev_ids)), (), ())
