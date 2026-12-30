"""The data of the live demo: scenarios A and B with figures that agree with each other, business names, and sample PDFs.

Synthetic data only: every business here is made up. The scenarios themselves stay as they are (the tests, the labels
and the accuracy runs use them); this module works on a copy of a bundle. It changes four things and nothing else:

1. Money in the bank statements and the GST return is multiplied by `SCALE`. The scenario's financial statements and
   income tax return say 50 lakh of sales a year, but its bank rows and GST return were five times smaller. Now all four
   say the same. The pattern (who paid whom, when, and the ratios between the amounts) is unchanged.
2. Placeholder names become business names, in every document at once, so names still match or differ as they did. The
   planted circle's rows lose their label "SYN-CYCLE LEG n": the Fraud agent never reads it, and a viewer should see that.
3. The evidence ids of bank rows count from 1 on a page, as they do for an uploaded statement.
4. The PAN, the GSTIN and the Udyam number are made from the business name, so two businesses never share one by
   accident (the scenarios give every business of one seed the same). They stay visibly made up: `SYN…`, district 00.

`sample_pdfs` draws each document of a bundle, so an officer can open what the prepared case is made of. They are drawn
from the same data the agents read. They were not uploaded and not parsed, and the screen says so.

Owner: Nikhil. Allowed imports: contracts, `synthetic.*`, reportlab.
"""

from __future__ import annotations

import hashlib
import io
import re
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen.canvas import Canvas

from saakshya.contracts.enums import DocType
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.parsed import BankStatement, ItrReturn
from saakshya.contracts.transactions import Transaction
from synthetic.generator.bundle import CaseBundle
from synthetic.generator.party import GSTIN_STATE_CODE, _never_valid_check_char
from synthetic.renderers.bank_statement import inr, render_bank_statement
from synthetic.renderers.bureau_report import render_bureau_report
from synthetic.renderers.financial_statements import render_financial_statements
from synthetic.renderers.gst_return import render_gst_return
from synthetic.renderers.kyc_pack import render_kyc_pack
from synthetic.renderers.loan_application import render_loan_application
from synthetic.renderers.udyam import render_udyam

SCALE = 5
PARTY_B = "KAVYA AGENCIES"
PARTY_C = "NORTHLINE MILLS"

_ROW_ID = re.compile(r"(ev:[0-9A-F]{6}:T:p[0-9]{3}:r)([0-9]{3})")
_CYCLE_ROW = re.compile(r"^(RTGS (?:CR|DR)) SYN-CYCLE LEG[0-9] ")


def _names(name: str) -> tuple[tuple[re.Pattern[str], str], ...]:
    return (
        (re.compile(r"SYN (?:A|APPLICANT) SYNTHETIC TRADERS PVT LTD"), name),
        (re.compile(r"SYN B SYNTHETIC TRADERS PVT LTD"), PARTY_B),
        (re.compile(r"SYN C SYNTHETIC TRADERS PVT LTD"), PARTY_C),
        (re.compile(r"SYN-PARTY-A_clean-APPLICANT|SYN-PARTY-B_circular-A"), name),
        (re.compile(r"SYN-PARTY-B_circular-B"), PARTY_B),
        (re.compile(r"SYN-PARTY-B_circular-C"), PARTY_C),
    )


def _numbers(bundle: CaseBundle, name: str) -> dict[str, str]:
    """The scenario's PAN, GSTIN and Udyam number -> those of the business with this name."""
    drawn = int.from_bytes(hashlib.sha256(name.encode()).digest()[:8])
    pan = f"SYNCS{drawn % 10_000:04d}{chr(65 + drawn // 10_000 % 26)}"
    body = f"{GSTIN_STATE_CODE}{pan}1Z"
    old = bundle.loan_applications[0]
    out = {u.registration_number: f"UDYAM-TS-00-{drawn % 10_000_000:07d}" for u in bundle.udyam_records if u.registration_number}  # fmt: skip
    if old.gstin:
        out[old.gstin] = body + _never_valid_check_char(body, old.gstin[-1])
    if old.pan:
        out[old.pan] = pan  # after the GSTIN, which holds the PAN
    return out


def _walk(value: Any, text: Callable[[str], str], scale: int) -> Any:
    """A deep copy of `value` with `text` applied to every string and every `*_paise` whole number times `scale`."""
    if isinstance(value, BaseModel):
        changed: dict[str, Any] = {}
        for field in type(value).model_fields:
            old = getattr(value, field)
            if field.endswith("_paise") and isinstance(old, int):
                changed[field] = old * scale
            else:
                changed[field] = _walk(old, text, scale)
        return type(value).model_validate(changed)
    if isinstance(value, tuple | list):
        return type(value)(_walk(v, text, scale) for v in value)
    if isinstance(value, dict):
        return {k: _walk(v, text, scale) for k, v in value.items()}
    if type(value) is str:
        return text(value)
    return value


def _narration(txn: Transaction) -> str:
    """What a bank would print: the payer's name where the row has one, never a scenario label."""
    text = _CYCLE_ROW.sub(r"\1 ", txn.narration)
    if text.startswith("NEFT CR SALES INV"):
        payer = txn.counterparty_raw
        return f"NEFT CR {payer} SALES INV" if payer else "NEFT CR SALES INV"
    return text


def demo_bundle(bundle: CaseBundle, name: str) -> CaseBundle:
    """`bundle` (a fresh scenario A or B) as the demo shows it. It is changed in place and returned."""
    names, numbers = _names(name.upper()), _numbers(bundle, name.upper())

    def text(value: str) -> str:
        for number, own in numbers.items():
            value = value.replace(number, own)
        for pattern, new in names:
            value = pattern.sub(new, value)
        value = value.replace(
            f"{bundle.case_id}-DOC-", "DOC-"
        )  # a scenario's name is not for the screen
        return _ROW_ID.sub(lambda m: f"{m[1]}{int(m[2]) + 1:03d}", value)

    bundle.bank_statements[:] = [_statement(_walk(s, text, SCALE)) for s in bundle.bank_statements]
    bundle.gst_returns[:] = [
        _walk(g, text, SCALE).model_copy(update={"legal_name": name.upper()})
        for g in bundle.gst_returns
    ]
    for kind in (
        bundle.itr_returns,
        bundle.financial_statements,
        bundle.kyc_packs,
        bundle.udyam_records,
        bundle.bureau_reports,
        bundle.loan_applications,
    ):
        kind[:] = [_walk(record, text, 1) for record in kind]
    bundle.financial_statements[:] = [
        f.model_copy(update={"entity_name": name.upper()}) for f in bundle.financial_statements
    ]
    bundle.documents[:] = [_walk(d, text, 1) for d in bundle.documents]
    printed = {t.ev_id: t.narration for s in bundle.bank_statements for t in s.transactions}
    bundle.evidence[:] = [_evidence(_walk(e, text, 1), printed, bundle) for e in bundle.evidence]
    return bundle


def _statement(statement: BankStatement) -> BankStatement:
    rows = []
    for txn in statement.transactions:
        words = _narration(txn)
        rows.append(
            txn.model_copy(
                update={"narration": words, "narration_norm": " ".join(words.upper().split())}
            )
        )
    return statement.model_copy(update={"transactions": tuple(rows)})


def _evidence(item: Evidence, printed: dict[str, str], bundle: CaseBundle) -> Evidence:
    if item.ev_id in printed:
        return item.model_copy(update={"text_excerpt": printed[item.ev_id], "row": item.row + 1})
    if item.kind != "F" or not (item.text_excerpt or "").isdigit():
        return item
    # A money field's excerpt is its value in paise; show it as the sample document prints it.
    for records, scale in (
        (bundle.gst_returns, SCALE),
        (bundle.itr_returns, 1),
        (bundle.financial_statements, 1),
        (bundle.loan_applications, 1),
    ):
        for record in records:
            fields = {ev: field for field, ev in (record.field_ev_ids or {}).items()}
            if fields.get(item.ev_id, "").endswith("_paise"):
                paise = int(item.text_excerpt or "0") * scale
                return item.model_copy(update={"text_excerpt": inr(paise)})
    return item


def _itr_pdf(itr: ItrReturn) -> bytes:
    """One page in the plain style of the other field sheets. There is no reader for it, so only the sample uses it."""
    buffer = io.BytesIO()
    pdf = Canvas(buffer, pagesize=A4, invariant=1)
    y = A4[1] - 90
    pdf.setFont("Helvetica-Bold", 14)
    pdf.drawString(56, y, "INCOME TAX RETURN (SYNTHETIC)")
    pdf.setFont("Helvetica", 8)
    pdf.drawString(
        56, y - 20, "Synthetic test document rendered by Saakshya. Not a real tax return."
    )
    pdf.setFont("Helvetica", 10)
    lines = [
        ("Assessment Year", itr.assessment_year),
        ("Period", f"{itr.period.start:%d/%m/%Y} to {itr.period.end:%d/%m/%Y}"),
        ("Gross Receipts", inr(itr.gross_receipts_paise or 0)),
        ("Net Profit", inr(itr.net_profit_paise or 0)),
    ]
    for i, (label, value) in enumerate(lines):
        pdf.drawString(56, y - 68 - i * 18, label)
        pdf.drawString(260, y - 68 - i * 18, f":  {value}")
    pdf.save()
    return buffer.getvalue()


def sample_pdfs(bundle: CaseBundle) -> dict[str, bytes]:
    """`{doc_id: pdf}` for every document of the bundle, drawn from its own data."""
    by_type: dict[DocType, list[bytes]] = {
        DocType.BANK_STATEMENT: [render_bank_statement(s).pdf for s in bundle.bank_statements],
        DocType.GST_RETURN_3B: [render_gst_return(g).pdf for g in bundle.gst_returns],
        DocType.ITR: [_itr_pdf(r) for r in bundle.itr_returns],
        DocType.FINANCIAL_STATEMENTS: [
            render_financial_statements(f).pdf for f in bundle.financial_statements
        ],
        DocType.KYC: [render_kyc_pack(k).pdf for k in bundle.kyc_packs],
        DocType.UDYAM: [render_udyam(u).pdf for u in bundle.udyam_records],
        DocType.BUREAU_REPORT: [render_bureau_report(r).pdf for r in bundle.bureau_reports],
        DocType.LOAN_APPLICATION: [
            render_loan_application(a).pdf for a in bundle.loan_applications
        ],
    }
    out: dict[str, bytes] = {}
    for doc in bundle.documents:
        drawn = by_type.get(doc.doc_type) or []
        if drawn:
            out[doc.doc_id] = drawn.pop(0)
    return out
