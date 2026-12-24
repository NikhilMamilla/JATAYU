"""A parsed bank statement report -> the contract `BankStatement` and its `Evidence` rows.

Runs in the parent, on a `StatementReport` the parent has already re-validated (it imports no PDF
library). `to_bank_statement` is a pure function and never raises: anything the contract refuses
becomes a result with a catalogue code and a fixed string, never document text.

What comes from where:
- the document: transactions, dates, amounts, balances, narrations, instrument references, the period,
  the opening balance, the printed closing balance, the masked account number, the layout profile id;
- the caller (the case and the officer's upload slot, not the PDF): case, document, hash of the document,
  account holder key, holder role, account type, run number, and the account number HASH. This module
  never computes that hash: no real account number is hashed or stored until the HMAC scheme exists
  (decision 38, the J2 gate).

Evidence ids are built only with `evidence_builder` (so only with `contracts.ids.make_ev_id`):
- P: one per physical page 1..page_count, row 0; `BankStatement.doc_ev_id` is the page-1 P id;
- T: one per transaction, on the page where its row starts, with its 1-based ordinal on that page.

Nothing is invented or repaired: a missing period is a refusal (E-ING-010), a missing opening or closing
balance stays `None`, and a balance break stays visible in the report (the Intake agent turns it into a
finding). Not built yet (PLANNED): `party_key`, `counterparty_raw` and `channel` (they need name and
narration rules), `bank_name`, and `field_ev_ids` (needs the printed position of header fields).
`narration_norm` is the narration in upper case with white space collapsed, which is what the generator
and the finance kernel already assume (CCR-003 N3).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: DONE (W2-HK-06 part 2, Mon 7 Dec 2026).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import ValidationError

from saakshya.contracts import ERROR_CATALOGUE
from saakshya.contracts.enums import ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.parsed import AccountType, BankStatement, HolderRole
from saakshya.contracts.transactions import Transaction
from saakshya.ingestion.child.results import StatementReport
from saakshya.ingestion.evidence_builder import page_ev_id, transaction_ev_id
from saakshya.ingestion.normalize.counterparty import counterparty_of, identity_key, known_holder

FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

DETAIL_NO_PERIOD = "the statement does not print a period"
DETAIL_CONTRACT_REFUSED = "the parsed statement does not satisfy the BankStatement contract"
DETAIL_ROW_OFF_PAGE = "a row is on a page the document does not have"
_EXCERPT = 200


@dataclass(frozen=True, slots=True)
class StatementIdentity:
    """What the PDF does not say. Supplied by the caller from the case and the upload slot."""

    case_id: str
    doc_id: str
    doc_sha256: str
    run_no: int
    account_holder_key: str
    account_no_hash: str
    """Lowercase hex SHA-256, produced by the caller. Never computed here (J2 gate)."""
    holder_role: HolderRole
    account_type: AccountType


@dataclass(frozen=True, slots=True)
class BankConversion:
    statement: BankStatement | None
    evidence: tuple[Evidence, ...]
    """P rows for every page, then T rows in print order."""
    row_ev_ids: tuple[str, ...]
    """The T id of each report row, in the same order as `report.rows`."""
    page_ev_ids: tuple[str, ...]
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.statement is not None


def _refused(detail: str) -> BankConversion:
    return BankConversion(None, (), (), (), FIELD_INVALID_CODE, detail)


def normalise_narration(narration: str) -> str:
    return " ".join(narration.upper().split())


def to_bank_statement(
    report: StatementReport, identity: StatementIdentity, holders: frozenset[str] = frozenset()
) -> BankConversion:
    """Convert `report`. `holders`: the keys of every account holder in the case. Returns a refusal, never raises."""
    if report.period_start is None or report.period_end is None:
        return _refused(DETAIL_NO_PERIOD)
    if any(row.page > report.page_count for row in report.rows):
        return _refused(DETAIL_ROW_OFF_PAGE)
    try:
        sha = identity.doc_sha256
        statement_id = f"STMT-{sha[:6].upper()}-01"
        page_ids = tuple(page_ev_id(sha, page) for page in range(1, report.page_count + 1))
        evidence: list[Evidence] = [
            Evidence(
                ev_id=ev_id,
                case_id=identity.case_id,
                doc_id=identity.doc_id,
                page=page,
                row=0,
                kind="P",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt=f"Bank statement page {page}",
                created_run_no=identity.run_no,
            )
            for page, ev_id in enumerate(page_ids, start=1)
        ]
        transactions: list[Transaction] = []
        row_ids: list[str] = []
        for seq, row in enumerate(report.rows):
            ev_id = transaction_ev_id(sha, row.page, row.ordinal)
            row_ids.append(ev_id)
            evidence.append(
                Evidence(
                    ev_id=ev_id,
                    case_id=identity.case_id,
                    doc_id=identity.doc_id,
                    page=row.page,
                    row=row.ordinal,
                    kind="T",
                    extraction_source=ExtractionSource.TABLE,
                    text_excerpt=row.narration[:_EXCERPT],
                    created_run_no=identity.run_no,
                )
            )
            party = counterparty_of(row.narration)
            transactions.append(
                Transaction(
                    ev_id=ev_id,
                    statement_id=statement_id,
                    account_holder_key=identity.account_holder_key,
                    account_no_hash=identity.account_no_hash,
                    seq=seq,
                    txn_date=row.txn_date,
                    value_date=row.value_date,
                    direction=row.direction,
                    amount_paise=row.amount_paise,
                    balance_after_paise=row.balance_paise,
                    narration=row.narration,
                    narration_norm=normalise_narration(row.narration),
                    instrument_ref=row.ref,
                    counterparty_raw=party,
                    party_key=(known_holder(identity_key(party), holders) or None)
                    if party
                    else None,
                )
            )
        statement = BankStatement(
            statement_id=statement_id,
            doc_ev_id=page_ids[0],
            account_holder_key=identity.account_holder_key,
            account_no_hash=identity.account_no_hash,
            account_no_masked=report.account_masked,
            holder_name=report.holder_name,
            field_ev_ids={"holder_name": page_ids[0]} if report.holder_name else {},
            layout_profile_id=report.profile_id,
            holder_role=identity.holder_role,
            account_type=identity.account_type,
            period_start=report.period_start,
            period_end=report.period_end,
            opening_balance_paise=report.opening_paise,
            closing_balance_paise=report.stated_closing_paise,
            transactions=tuple(transactions),
        )
    except (ValidationError, ValueError):
        return _refused(DETAIL_CONTRACT_REFUSED)
    return BankConversion(statement, tuple(evidence), tuple(row_ids), page_ids, None, "ok")
