"""Round-trip and invalid-example tests for transactions.py (CCR-003 item 3.1)."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import ChannelKind
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.transactions import Transaction

pytestmark = pytest.mark.unit

_SHA = "c" * 64
_EV_ID = make_ev_id(_SHA, "T", 1, 1)
_ACCOUNT_NO_HASH = "a" * 64


def _txn(**overrides: object) -> Transaction:
    fields: dict[str, object] = {
        "ev_id": _EV_ID,
        "statement_id": "stmt-1",
        "account_holder_key": "ACME_TRADERS",
        "account_no_hash": _ACCOUNT_NO_HASH,
        "seq": 1,
        "txn_date": "2026-11-30",
        "direction": "CR",
        "amount_paise": 500000,
        "narration": "NEFT CR FROM ABC TRADERS",
        "narration_norm": "NEFT CR FROM ABC TRADERS",
        "party_key": "ABC_TRADERS",
        "channel": ChannelKind.NEFT,
    }
    fields.update(overrides)
    return Transaction.model_validate(fields)


def test_transaction_round_trip() -> None:
    original = _txn()
    restored = Transaction.model_validate_json(original.model_dump_json())
    assert restored == original


def test_transaction_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        _txn(extra_field=1)


def test_transaction_rejects_non_positive_amount() -> None:
    with pytest.raises(ValueError):
        _txn(amount_paise=0)


def test_transaction_rejects_amount_over_max() -> None:
    with pytest.raises(ValueError):
        _txn(amount_paise=10**15 + 1)


def test_transaction_rejects_unknown_direction() -> None:
    with pytest.raises(ValueError):
        _txn(direction="XX")


def test_transaction_allows_negative_balance_after() -> None:
    txn = _txn(balance_after_paise=-500)
    assert txn.balance_after_paise == -500


def test_transaction_rejects_balance_after_over_max_magnitude() -> None:
    with pytest.raises(ValueError):
        _txn(balance_after_paise=-(10**15 + 1))


def test_transaction_channel_is_optional() -> None:
    txn = _txn(channel=None)
    assert txn.channel is None


def test_transaction_has_no_txn_id_or_case_id() -> None:
    txn = _txn()
    dumped = txn.model_dump()
    assert "txn_id" not in dumped
    assert "case_id" not in dumped
    assert "doc_id" not in dumped
