"""Deterministic synthetic bank-statement generation: one `Document` + its page `Evidence`,
one `Evidence` per transaction row (kind T), and the `BankStatement` itself, with running
balances that are always internally consistent (opening + credits - debits == closing, and
each row's `balance_after_paise` matches the running total up to that row).

Owner: Nikhil. Money is integer paise throughout; no float anywhere in this module.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from random import Random
from typing import TYPE_CHECKING

from saakshya.contracts import (
    BankStatement,
    ChannelKind,
    DocType,
    Document,
    Evidence,
    ExtractionSource,
    Transaction,
)
from saakshya.contracts.parsed import AccountType, HolderRole
from saakshya.contracts.transactions import TxnDirection
from synthetic.generator.ids import account_no_hash, doc_sha256, ev_id
from synthetic.generator.party import Party

if TYPE_CHECKING:
    from synthetic.generator.payers import Payer

RUN_NO = 1
"""Fixed `created_run_no` for synthetic evidence; generation happens before any real run."""


@dataclass(frozen=True)
class PlannedTxn:
    """One transaction to inject into a statement, before `seq`/`ev_id`/balance are assigned."""

    txn_date: date
    direction: TxnDirection
    amount_paise: int
    narration: str
    channel: ChannelKind
    counterparty_key: str | None = None
    """Sets both `counterparty_raw` and `party_key` (a cycle leg: the planned key)."""
    counterparty_raw: str | None = None
    party_key: str | None = None
    """Used only when `counterparty_key` is None: a payer's printed name and its `party_key_v1`."""


@dataclass(frozen=True)
class BankStatementBundle:
    document: Document
    evidence: list[Evidence]
    statement: BankStatement


def monthly_clean_txns(
    rng: Random,
    holder_key: str,
    period_start: date,
    months: int,
    monthly_sales_paise: int,
    payers: Sequence[Payer] | None = None,
) -> list[PlannedTxn]:
    """A healthy, unremarkable pattern: one business-sales credit and one expense debit per
    month, with a small deterministic jitter so months are not byte-identical. `payers`, one per
    month, names the payer of each sales credit (no random draw: the jitter stream is unchanged)."""
    if payers is not None and len(payers) != months:
        raise ValueError("one payer per month")
    txns: list[PlannedTxn] = []
    for m in range(months):
        month_start = _add_months(period_start, m)
        jitter_paise = rng.randint(-50_00, 50_00)
        sales = monthly_sales_paise + jitter_paise
        txns.append(
            PlannedTxn(
                txn_date=month_start.replace(day=min(5, _days_in_month(month_start))),
                direction="CR",
                amount_paise=sales,
                narration=f"NEFT CR SALES INV {holder_key}",
                channel=ChannelKind.NEFT,
                counterparty_raw=None if payers is None else payers[m].counterparty_raw,
                party_key=None if payers is None else payers[m].party_key,
            )
        )
        expense = (monthly_sales_paise * 35) // 100 + rng.randint(-20_00, 20_00)
        txns.append(
            PlannedTxn(
                txn_date=month_start.replace(day=min(10, _days_in_month(month_start))),
                direction="DR",
                amount_paise=max(expense, 1),
                narration="NEFT DR SUPPLIER PAYMENT",
                channel=ChannelKind.NEFT,
            )
        )
    return txns


def _days_in_month(d: date) -> int:
    nxt = date(d.year + 1, 1, 1) if d.month == 12 else date(d.year, d.month + 1, 1)
    return (nxt - date(d.year, d.month, 1)).days


def _add_months(d: date, months: int) -> date:
    total = d.month - 1 + months
    year = d.year + total // 12
    month = total % 12 + 1
    return date(year, month, 1)


def build_bank_statement(
    scenario_id: str,
    seed: int,
    case_id: str,
    doc_id: str,
    party: Party,
    holder_role: HolderRole,
    account_type: AccountType,
    period_start: date,
    period_end: date,
    opening_balance_paise: int,
    planned_txns: list[PlannedTxn],
) -> BankStatementBundle:
    """Build one statement's `Document`, row-level `Evidence` and `BankStatement`, with
    transactions sorted by date (ties broken by insertion order) so `seq` is deterministic and
    strictly increasing, and balances that are always consistent."""
    sha256 = doc_sha256(scenario_id, seed, doc_label=doc_id)
    doc_short = sha256[:6].upper()
    statement_id = f"STMT-{doc_short}-01"
    acct_hash = account_no_hash(scenario_id, seed, party.key)

    ordered = sorted(enumerate(planned_txns), key=lambda pair: (pair[1].txn_date, pair[0]))

    document = Document(
        doc_id=doc_id,
        case_id=case_id,
        sha256=sha256,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=4096,
    )
    doc_ev_id = ev_id(sha256, "P", page=1, row=0)
    evidence: list[Evidence] = [
        Evidence(
            ev_id=doc_ev_id,
            case_id=case_id,
            doc_id=doc_id,
            page=1,
            row=0,
            kind="P",
            extraction_source=ExtractionSource.PDF_TEXT,
            text_excerpt=f"Bank statement for {party.display_name}"[:200],
            created_run_no=RUN_NO,
        )
    ]

    running = opening_balance_paise
    rows: list[Transaction] = []
    for seq, (_, planned) in enumerate(ordered):
        if planned.direction == "CR":
            running += planned.amount_paise
        else:
            running -= planned.amount_paise
        txn_ev_id = ev_id(sha256, "T", page=1, row=seq)
        evidence.append(
            Evidence(
                ev_id=txn_ev_id,
                case_id=case_id,
                doc_id=doc_id,
                page=1,
                row=seq,
                kind="T",
                extraction_source=ExtractionSource.TABLE,
                text_excerpt=planned.narration[:200],
                created_run_no=RUN_NO,
            )
        )
        rows.append(
            Transaction(
                ev_id=txn_ev_id,
                statement_id=statement_id,
                account_holder_key=party.key,
                account_no_hash=acct_hash,
                seq=seq,
                txn_date=planned.txn_date,
                direction=planned.direction,
                amount_paise=planned.amount_paise,
                balance_after_paise=running,
                narration=planned.narration,
                narration_norm=planned.narration.upper(),
                counterparty_raw=planned.counterparty_key or planned.counterparty_raw,
                party_key=planned.counterparty_key or planned.party_key,
                channel=planned.channel,
            )
        )

    statement = BankStatement(
        statement_id=statement_id,
        doc_ev_id=doc_ev_id,
        account_holder_key=party.key,
        account_no_hash=acct_hash,
        holder_role=holder_role,
        account_type=account_type,
        period_start=period_start,
        period_end=period_end,
        opening_balance_paise=opening_balance_paise,
        closing_balance_paise=running,
        transactions=tuple(rows),
    )
    return BankStatementBundle(document=document, evidence=evidence, statement=statement)
