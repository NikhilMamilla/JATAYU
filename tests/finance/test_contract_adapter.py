"""Tests for kernel/finance/contract_adapter.py (T-ADP-xx): contracts v0.1 -> kernel types."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from saakshya.contracts.enums import ChannelKind
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance import contract_adapter as ca
from saakshya.kernel.finance._temp_types import canonical_order
from saakshya.kernel.finance.balances import average_daily_balance
from saakshya.kernel.finance.numeric import FinanceInputError

pytestmark = pytest.mark.unit

CASE = "CASE-A001"
DOC = "DOC-BANK-001"


def txn(page: int, row: int, **overrides: Any) -> Transaction:
    fields: dict[str, Any] = {
        "txn_id": f"TXN-{page:03d}-{row:03d}",
        "ev_id": f"ev:ABC123:T:p{page:03d}:r{row:03d}",
        "case_id": CASE,
        "doc_id": DOC,
        "date": date(2026, 4, 3),
        "narration": "  neft cr   acme traders ",
        "debit_paise": 0,
        "credit_paise": 200_000,
        "balance_paise": 300_000,
        "party_key": "ACME TRADERS",
        "channel": ChannelKind.NEFT,
    }
    fields.update(overrides)
    return Transaction.model_validate(fields)


def statement(*txns: Transaction, **overrides: Any) -> BankStatement:
    fields: dict[str, Any] = {
        "case_id": CASE,
        "doc_id": DOC,
        "account_identifier": "1234 5678-9012",
        "period_start": date(2026, 4, 1),
        "period_end": date(2026, 4, 4),
        "opening_balance_paise": 100_000,
        "closing_balance_paise": 300_000,
        "transactions": txns,
        "balance_check_ok": True,
    }
    fields.update(overrides)
    return BankStatement.model_validate(fields)


def test_t_adp_01_credit_row_maps_every_field() -> None:
    out = ca.bank_txn(txn(1, 2), DOC)
    assert out.ev_id == "ev:ABC123:T:p001:r002"
    assert out.statement_id == DOC
    assert (out.direction, out.amount_paise, out.signed_paise) == ("CR", 200_000, 200_000)
    assert out.txn_date == date(2026, 4, 3)
    assert out.narration_norm == "NEFT CR ACME TRADERS"
    assert out.party_key == "ACME TRADERS"
    assert out.channel == "NEFT"
    assert out.balance_after_paise == 300_000
    assert out.reversal_of is None
    assert out.instrument_ref is None


def test_t_adp_02_debit_row_and_empty_party_key() -> None:
    out = ca.bank_txn(
        txn(1, 3, debit_paise=50_000, credit_paise=0, party_key="", channel=ChannelKind.CASH),
        DOC,
    )
    assert (out.direction, out.amount_paise, out.signed_paise) == ("DR", 50_000, -50_000)
    assert out.party_key is None
    assert out.channel == "CASH"


def test_t_adp_03_seq_is_printed_order_across_pages() -> None:
    rows = [txn(2, 0), txn(1, 999), txn(1, 5)]
    ordered = canonical_order(ca.bank_txn(t, DOC) for t in rows)
    assert [t.seq for t in ordered] == [1005, 1999, 2000]
    assert [t.ev_id[-9:] for t in ordered] == ["p001:r005", "p001:r999", "p002:r000"]


def test_t_adp_04_doc_id_mismatch_fails_closed() -> None:
    with pytest.raises(FinanceInputError, match="doc_id"):
        ca.bank_txn(txn(1, 2, doc_id="DOC-OTHER"), DOC)


def test_t_adp_05_non_transaction_evidence_kind_fails_closed() -> None:
    with pytest.raises(FinanceInputError, match="kind T"):
        ca.bank_txn(txn(1, 2, ev_id="ev:ABC123:R:p001:r002"), DOC)


def test_t_adp_06_account_key_is_a_canonical_hash() -> None:
    key = ca.account_key("1234 5678-9012")
    assert key == ca.account_key("123456789012") == ca.account_key("1234-5678 9012")
    assert len(key) == 64 and all(c in "0123456789abcdef" for c in key)
    assert "123456789012" not in key
    assert ca.account_key("ab12") == ca.account_key("AB12")
    assert ca.account_key("123456789012") != ca.account_key("123456789013")
    with pytest.raises(FinanceInputError):
        ca.account_key(" - ")


def test_t_adp_07_statement_meta() -> None:
    meta = ca.statement_meta(statement())
    assert meta.statement_id == meta.doc_ev_id == DOC
    assert meta.account_no_hash == ca.account_key("123456789012")
    assert meta.bounds == (date(2026, 4, 1), date(2026, 4, 4))
    assert meta.opening_balance_paise == 100_000
    assert meta.holder_role == "APPLICANT"


def test_t_adp_08_reversed_period_fails_closed() -> None:
    with pytest.raises(FinanceInputError):
        ca.statement_meta(statement(period_start=date(2026, 4, 5)))


def test_t_adp_09_from_statements_sorts_and_rejects_duplicates() -> None:
    second = statement(txn(1, 1, doc_id="DOC-BANK-000"), doc_id="DOC-BANK-000")
    metas, txns = ca.from_statements([statement(txn(1, 2)), second])
    assert [m.statement_id for m in metas] == ["DOC-BANK-000", DOC]
    assert [t.statement_id for t in txns] == ["DOC-BANK-000", DOC]
    with pytest.raises(FinanceInputError, match="duplicate"):
        ca.from_statements([statement(), statement()])
    assert ca.from_statements([]) == ((), ())


def test_t_adp_10_adapted_rows_feed_a_calculator() -> None:
    # opening 1,000.00; credit of 2,000.00 on 3 Apr -> closing 1,000 / 1,000 / 3,000 / 3,000
    metas, txns = ca.from_statements([statement(txn(1, 2))])
    result = average_daily_balance(metas, txns)
    assert result.value == 200_000
    assert result.covered_days == 4
