"""Bank layout profiles: what a layout is called, not where it is printed.

A profile stores header LABELS, the alignment of each column, the date format and the amount and
balance style, and no x coordinates: coordinates are read from the header line of each page, so a
layout that moves sideways still parses (spike S4: fixed anchors gave 84 silent wrong rows at a 25 pt
shift, header anchors gave none). Only the layouts we render ourselves are described here; nothing
claims support for a real bank's format.

This is the minimal form built with W2-HK-04 (one layout, two amount columns). W2-HK-05 extends it
(`BankLayoutProfile` schema from the S4 verdict, the generic fallback, more amount and balance styles).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Align = Literal["LEFT", "RIGHT"]


@dataclass(frozen=True, slots=True)
class ColumnSpec:
    role: str
    labels: tuple[str, ...]
    """The header label as consecutive words, for example ("Withdrawal", "Amt.")."""
    align: Align
    required: bool = True


@dataclass(frozen=True, slots=True)
class BankLayoutProfile:
    profile_id: str
    columns: tuple[ColumnSpec, ...]
    date_format: str
    amount_style: Literal["TWO_COLUMN"]
    balance_style: Literal["SIGN"]
    opening_label: str
    summary_title: str
    summary_labels: tuple[tuple[str, str], ...]
    """(label as printed, field) pairs for the summary block lines `Label : value`."""


SYNTHETIC_BANK_ONE = BankLayoutProfile(
    profile_id="SYNTHETIC-BANK-ONE-L1",
    columns=(
        ColumnSpec("date", ("Date",), "LEFT"),
        ColumnSpec("narration", ("Narration",), "LEFT"),
        ColumnSpec("ref", ("Chq./Ref.No.",), "LEFT", required=False),
        ColumnSpec("value_date", ("Value", "Dt"), "LEFT", required=False),
        ColumnSpec("debit", ("Withdrawal", "Amt."), "RIGHT"),
        ColumnSpec("credit", ("Deposit", "Amt."), "RIGHT"),
        ColumnSpec("balance", ("Closing", "Balance"), "RIGHT"),
    ),
    date_format="%d/%m/%Y",
    amount_style="TWO_COLUMN",
    balance_style="SIGN",
    opening_label="OPENING BALANCE",
    summary_title="STATEMENT SUMMARY",
    summary_labels=(
        ("Opening Balance", "opening"),
        ("Total Debits", "debits"),
        ("Total Credits", "credits"),
        ("Closing Balance", "closing"),
    ),
)
