"""A paper, a PAN or an account that was already used in another case.

Five ways to find it, all reads:

1. `SAME_FILE`: the same bytes (`documents.sha256`), filed as the same kind of paper in another case.
2. `SAVED_AGAIN`: the same paper saved again as a different file, so the hash is new.
   - Bank statement: the last four digits, the bank, the period and the first and last five rows are equal. Narrations
     are left out of the rows: a program that saves a file again may change their spaces.
   - Udyam certificate: the same number. Financial statements: the same company, year, sales and profit.
   - GST return: the same months and the same company name. Where the return prints no name, the GSTIN of the loan
     application or the KYC record stands in for it.
3. `NEARLY_SAME`: a bank statement that is nearly the one of another case, as an edited copy would be: the same bank
   and last four digits, at least ten rows in each, and at least 90% of the rows of the longer one have the same date,
   direction and amount in the other. Narrations, balances and the period are left out, so a number changed with every
   balance after it moved, a row left out or a change in the first or last rows is still found. `detail` says how many
   rows are the same, out of how many.
4. `SAME_PAN`: a paper of this case has the PAN of the other case's applicant.
5. `SAME_ACCOUNT`: an account of this applicant has the same branch (IFSC) and last four digits as one of the other
   applicant. The full number is not stored, so this is only a maybe.

`account_no_hash` and `gstin_hash` hold the case number, so the same number has another hash in every case. They can
never match between two cases and are not used here. An income tax return has no name on it, so only the same file counts.

The same business with a second case (same name, same PAN) is one calm line, not a warning.

It is for the officer. It changes no grade and blocks nothing. A case is named only when it is a case the officer can
open: not a removed one, and only one in `visible` (case id -> the name shown on the list), which is the list the desk
itself shows. A PAN is shown masked. No amount, name or text of a paper goes in a log line."""

from __future__ import annotations

import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Final, Literal, NamedTuple

from pydantic import Field

from saakshya.api.schemas import ApiModel, UntrustedText
from saakshya.contracts.enums import DocType
from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import (
    BankStatement,
    BureauReport,
    FinancialStatements,
    GstReturn,
    KycPack,
    LoanApplication,
    UdyamRecord,
)
from saakshya.kernel.recon.parties import canonical_party_name

MAX_REUSE: Final = 40
EDGE_ROWS: Final = 5
MIN_ROWS: Final = 6
"""Fewer rows than this and 'the first and last five' say too little: two thin statements would look alike."""
MIN_NEAR_ROWS: Final = 10
"""Fewer rows than this in either statement and one row is more than a tenth: `NEARLY_SAME` is not tried."""
How = Literal["SAME_FILE", "SAVED_AGAIN", "NEARLY_SAME", "SAME_PAN", "SAME_ACCOUNT"]
STRONGEST: Final[tuple[How, ...]] = (
    "SAME_FILE",
    "SAVED_AGAIN",
    "NEARLY_SAME",
    "SAME_PAN",
    "SAME_ACCOUNT",
)


class ReuseView(ApiModel):
    other_case_id: str
    other_name: UntrustedText
    doc_type: DocType = Field(description="The paper of this case that matches")
    how: How = Field(
        description="SAME_FILE: the very same file. SAVED_AGAIN: the same paper as another file. NEARLY_SAME: a bank "
        "statement with at least 90% of its rows the same, as in an edited copy. SAME_PAN: the paper has the PAN of the other applicant. SAME_ACCOUNT: maybe the same account, only the end of the number is known"
    )
    detail: str | None = Field(
        default=None,
        description="The masked PAN, the last four digits of the account, or for NEARLY_SAME how many rows "
        "are the same, as '13 of 14'",
    )
    same_business: bool = Field(
        default=False, description="The same name and PAN: the business applies again. No warning"
    )
    statement_ev_id: str | None = Field(
        description="The statement of this case that matches, for the evidence link; none before it was read"
    )


class _Print(NamedTuple):
    last4: str | None
    bank: str | None
    period: tuple[str, str]
    rows: tuple[tuple[str, str, int, int | None], ...]


def _last4(masked: str | None) -> str | None:
    digits = re.sub(r"\D", "", masked or "")
    return digits[-4:] or None


def _bank(name: str | None) -> str | None:
    return " ".join(name.upper().split()) if name else None


Row = tuple[str, str, int]
"""(date, direction, amount) of one row of a bank statement."""


def nearly_same(mine: Sequence[Row], other: Sequence[Row]) -> tuple[int, int] | None:
    """(rows that are the same, rows of the longer statement) when at least 90% are the same, else None. Each row of
    one statement is paired with at most one equal row of the other."""
    longer = max(len(mine), len(other))
    if min(len(mine), len(other)) < MIN_NEAR_ROWS:
        return None
    equal = (Counter(mine) & Counter(other)).total()
    return (equal, longer) if 10 * equal >= 9 * longer else None


def fingerprint(statement: BankStatement) -> _Print | None:
    """None for a statement with too few rows to tell it from another."""
    rows = sorted(statement.transactions, key=lambda t: t.seq)
    if len(rows) < MIN_ROWS:
        return None
    edge = [*rows[:EDGE_ROWS], *rows[-EDGE_ROWS:]] if len(rows) > 2 * EDGE_ROWS else rows
    return _Print(
        last4=_last4(statement.account_no_masked),
        bank=_bank(statement.bank_name),
        period=(statement.period_start.isoformat(), statement.period_end.isoformat()),
        rows=tuple(
            (t.txn_date.isoformat(), t.direction, t.amount_paise, t.balance_after_paise)
            for t in edge
        ),
    )


@dataclass(slots=True)
class _Case:
    """What one case holds that another one could hold too."""

    files: set[tuple[str, str]] = field(default_factory=set)
    papers: dict[tuple[DocType, object], str | None] = field(default_factory=dict)
    """(kind, what makes this paper itself) -> the evidence id of a bank statement"""
    pans: dict[str, DocType] = field(default_factory=dict)
    """Every PAN on a paper -> the first paper that has it"""
    accounts: dict[tuple[str, str], str | None] = field(default_factory=dict)
    statements: list[tuple[tuple[str, str], tuple[Row, ...], str]] = field(default_factory=list)
    """(bank, last four digits), the rows and the evidence id of each bank statement, for `NEARLY_SAME`"""
    applicant_pan: str | None = None


_FORMS: Final = {"GSTR1": DocType.GST_RETURN_1, "GSTR3B": DocType.GST_RETURN_3B}


def _add_papers(case: _Case, rows: Sequence[tuple[str, str]]) -> None:
    """`rows`: (kind, stored json) of every paper that was read in the current run."""
    by_kind: dict[str, list[str]] = defaultdict(list)
    for kind, payload in rows:
        by_kind[kind].append(payload)
    kyc = [k for p in by_kind["KYC"] if (k := KycPack.model_validate_json(p)).subject == "APPLICANT"]  # fmt: skip
    loans = [LoanApplication.model_validate_json(p) for p in by_kind["LOAN_APPLICATION"]]
    bureau = [BureauReport.model_validate_json(p) for p in by_kind["BUREAU_REPORT"]]
    udyam = [UdyamRecord.model_validate_json(p) for p in by_kind["UDYAM"]]
    for kind, pans in (
        (DocType.LOAN_APPLICATION, [x.pan for x in loans]),
        (DocType.KYC, [x.pan for x in kyc]),
        (DocType.BUREAU_REPORT, [x.pan for x in bureau]),
        (DocType.UDYAM, [x.pan for x in udyam]),
    ):
        for pan in pans:
            if pan:
                case.pans.setdefault(pan, kind)
    case.applicant_pan = next((p for p in [*(x.pan for x in loans), *(k.pan for k in kyc)] if p), None)  # fmt: skip
    for u in udyam:
        if u.registration_number:
            case.papers[DocType.UDYAM, "".join(u.registration_number.upper().split())] = None
    for p in by_kind["FINANCIAL_STATEMENTS"]:
        f = FinancialStatements.model_validate_json(p)
        if f.entity_name:
            key = (canonical_party_name(f.entity_name), f.period.end, f.revenue_from_operations_paise, f.profit_after_tax_paise)  # fmt: skip
            case.papers[DocType.FINANCIAL_STATEMENTS, key] = None
    gstin = next((g for g in [*(x.gstin for x in loans), *(k.gstin for k in kyc)] if g), None)  # fmt: skip
    for p in by_kind["GST_RETURN"]:
        g = GstReturn.model_validate_json(p)
        if company := canonical_party_name(g.legal_name) if g.legal_name else gstin:
            case.papers[_FORMS[g.form], (g.period.start, g.period.end, company)] = None


def _read_all(conn: sqlite3.Connection, case_id: str) -> dict[str, _Case]:
    """Every live case, each read once. Bank statements only where the end of the account number fits this case."""
    out: dict[str, _Case] = {
        str(r[0]): _Case() for r in conn.execute("SELECT case_id FROM cases WHERE removed_at IS NULL")
    }  # fmt: skip
    if case_id not in out:
        return {}
    for cid, kind, sha in conn.execute("SELECT case_id, doc_type, sha256 FROM documents"):
        if cid in out:
            out[cid].files.add((kind, sha))
    papers: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for cid, kind, payload in conn.execute(
        "SELECT p.case_id, p.doc_type, p.payload_json FROM parsed_docs p "
        "JOIN cases c ON c.case_id = p.case_id AND c.current_run_no = p.run_no ORDER BY p.rowid"
    ):
        papers[cid].append((kind, payload))
    for cid, rows in papers.items():
        if cid in out:
            _add_papers(out[cid], rows)
    branch = {
        (cid, sha[:6].upper()): ifsc
        for cid, sha, ifsc in conn.execute(
            "SELECT d.case_id, d.sha256, s.bank_ifsc FROM documents d "
            "JOIN document_slots s ON s.doc_id = d.doc_id WHERE s.role = 'APPLICANT'"
        )
    }
    last4 = "substr(json_extract(b.payload_json, '$.account_no_masked'), -4)"
    for cid, payload in conn.execute(
        "SELECT b.case_id, b.payload_json FROM bank_statements b "  # noqa: S608 (no input in the text)
        "JOIN cases c ON c.case_id = b.case_id AND c.current_run_no = b.run_no "
        f"WHERE b.case_id = :me OR coalesce({last4}, '') IN (SELECT coalesce({last4}, '') FROM bank_statements b "
        "WHERE b.case_id = :me) ORDER BY b.rowid",
        {"me": case_id},
    ):
        if cid not in out:
            continue
        s = BankStatement.model_validate_json(payload)
        if (print_ := fingerprint(s)) is not None:
            out[cid].papers.setdefault((DocType.BANK_STATEMENT, print_), s.doc_ev_id)
        if (bank := _bank(s.bank_name)) and (end := _last4(s.account_no_masked)):
            lines = tuple((t.txn_date.isoformat(), t.direction, t.amount_paise) for t in s.transactions)  # fmt: skip
            out[cid].statements.append(((bank, end), lines, s.doc_ev_id))
        ifsc, digits = branch.get((cid, parse_ev_id(s.doc_ev_id).doc_short)), _last4(s.account_no_masked)  # fmt: skip
        if s.holder_role == "APPLICANT" and ifsc and digits:
            out[cid].accounts.setdefault((ifsc, digits), s.doc_ev_id)
    return out


def _hits(mine: _Case, other: _Case) -> list[tuple[How, DocType, str | None, str | None]]:
    """(how, paper, detail, statement) for each thing that is in both cases, a paper only once, the strongest first."""
    out: list[tuple[How, DocType, str | None, str | None]] = []
    seen: set[DocType] = set()

    def add(how: How, kind: DocType, detail: str | None = None, ev: str | None = None) -> None:
        if kind not in seen:
            seen.add(kind)
            out.append((how, kind, detail, ev))

    statement = next((ev for (kind, _), ev in mine.papers.items() if kind is DocType.BANK_STATEMENT), None)  # fmt: skip
    for kind, _ in sorted(mine.files & other.files):
        add("SAME_FILE", DocType(kind), ev=statement if kind == DocType.BANK_STATEMENT else None)
    for (paper, key), ev in mine.papers.items():
        if (paper, key) in other.papers:
            add("SAVED_AGAIN", paper, ev=ev)
    for account, rows, ev in mine.statements:
        for other_account, other_rows, _ in other.statements:
            if account == other_account and (near := nearly_same(rows, other_rows)):
                add("NEARLY_SAME", DocType.BANK_STATEMENT, detail=f"{near[0]} of {near[1]}", ev=ev)
    pan = other.applicant_pan
    if pan in mine.pans and mine.pans[pan] not in seen:
        add("SAME_PAN", mine.pans[pan], detail=f"XXXXXX{pan[-4:]}")
    for (ifsc, digits), ev in mine.accounts.items():
        if (ifsc, digits) in other.accounts:
            add("SAME_ACCOUNT", DocType.BANK_STATEMENT, detail=digits, ev=ev)
    return out


def reuse_view(
    conn: sqlite3.Connection, case_id: str, visible: Mapping[str, str]
) -> list[ReuseView]:
    """What this case shares with others. `visible`: case id -> name, for cases the officer may open."""
    everything = _read_all(conn, case_id)
    mine = everything.get(case_id)
    if mine is None:
        return []
    own_name = canonical_party_name(visible.get(case_id, ""))
    out: list[ReuseView] = []
    for other_id, name in visible.items():
        other = everything.get(other_id)
        if other is None or other_id == case_id:
            continue
        hits = _hits(mine, other)
        again = (
            mine.applicant_pan is not None
            and mine.applicant_pan == other.applicant_pan
            and canonical_party_name(name)
            == own_name  # as the officer wrote it, not as a paper says
        )
        for how, kind, detail, ev in hits[:1] if again else hits:
            out.append(
                ReuseView(
                    other_case_id=other_id,
                    other_name=name,
                    doc_type=kind,
                    how=how,
                    detail=detail,
                    same_business=again,
                    statement_ev_id=ev,
                )
            )
    out.sort(key=lambda x: (x.same_business, STRONGEST.index(x.how), x.other_case_id))
    return out[:MAX_REUSE]
