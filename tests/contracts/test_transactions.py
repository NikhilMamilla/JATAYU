"""Round-trip and invalid-example tests for transactions.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import ChannelKind
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.transactions import Transaction

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_DOC_ID = "22222222-2222-2222-2222-222222222222"
_TXN_ID = "33333333-3333-3333-3333-333333333333"
_SHA = "c" * 64
_EV_ID = make_ev_id(_SHA, "T", 1, 1)


def _txn(**overrides: object) -> Transaction:
    fields: dict[str, object] = {
        "txn_id": _TXN_ID,
        "ev_id": _EV_ID,
        "case_id": _CASE_ID,
        "doc_id": _DOC_ID,
        "date": "2026-11-30",
        "narration": "NEFT CR FROM ABC TRADERS",
        "debit_paise": 0,
        "credit_paise": 500000,
        "balance_paise": 1500000,
        "party_key": "ABC_TRADERS",
        "channel": ChannelKind.NEFT,
    }
    fields.update(overrides)
    return Transaction.model_validate(fields)


def test_transaction_round_trip() -> None:
    original = _txn()
    restored = Transaction.model_validate_json(original.model_dump_json())
    assert restored == original


def test_transaction_rejects_both_debit_and_credit_nonzero() -> None:
    with pytest.raises(ValueError):
        _txn(debit_paise=100, credit_paise=100)


def test_transaction_rejects_both_debit_and_credit_zero() -> None:
    with pytest.raises(ValueError):
        _txn(debit_paise=0, credit_paise=0)


def test_transaction_accepts_debit_only() -> None:
    txn = _txn(debit_paise=200, credit_paise=0)
    assert txn.debit_paise == 200


def test_transaction_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        _txn(extra_field=1)


def test_transaction_rejects_negative_paise() -> None:
    with pytest.raises(ValueError):
        _txn(debit_paise=-5, credit_paise=0)
