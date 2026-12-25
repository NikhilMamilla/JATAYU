"""Bank layout profiles: what a layout is called, not where it is printed.

A profile stores header LABELS (as sets of normalised synonyms per column role), the date format, and
the patterns for the opening, closing, carried-forward and footer lines. It stores no x coordinates:
the coordinates are read from the header line of each page, so a layout that moves sideways still
parses (spike S4: fixed anchors gave 84 silent wrong rows at a 25 pt shift, header anchors gave none).
The amount style (two columns, or one amount column plus Dr/Cr) and the balance style (sign, or a Dr/Cr
suffix) are not stored either: they follow from which columns the header has and what the cells print.

Two kinds of profile exist:
- a NAMED profile (`SYNTHETIC_BANK_ONE`) matches only its own labels, and fixes the date format. Rows
  parse as printed; a value that cannot be read drops its row with an issue, and the balance check
  reports what does not add up.
- the GENERIC profile knows every common label, and infers the date format from the document. Its result
  is accepted only if EVERY row passes the balance check, otherwise it is refused (`E-ING-004`), or, if
  the date order cannot be settled from the document, `E-ING-008` (design B3). With no printed opening
  balance the first row has nothing to be checked against: the rest must pass, and the statement says so
  with one BALANCE issue, so it is never reported as fully read (decision 93).

The labels cover the column styles Indian banks commonly print (`tests/ingestion/parsers/bank_styles.py`).
They were checked on statements we drew in those styles, never on a real bank's file.
Normalisation of a label: lower case, letters and digits only (`Chq./Ref.No.` -> `chqrefno`).
"""

from __future__ import annotations

from dataclasses import dataclass, field

ROLES = (
    "date",
    "value_date",
    "narration",
    "ref",
    "debit",
    "credit",
    "amount",
    "drcr",
    "balance",
    "serial",
    "branch",
)
UNUSED_ROLES = frozenset({"serial", "branch"})
"""Columns that are recognised only so their words are not mistaken for another column's. Not kept."""
RIGHT_ALIGNED_ROLES = frozenset({"debit", "credit", "amount", "balance"})

SYNONYMS: dict[str, frozenset[str]] = {
    "date": frozenset(
        {"date", "txndate", "transactiondate", "postingdate", "trandate", "entrydate", "postdate"}
    ),
    "value_date": frozenset({"valuedate", "valuedt", "valdate"}),
    "narration": frozenset(
        {
            "narration",
            "description",
            "particulars",
            "details",
            "remarks",
            "transactionremarks",
            "transactiondetails",
            "transactiondescription",
            "transactionparticulars",
        }
    ),
    "ref": frozenset(
        {
            "chqrefno",
            "chqno",
            "refno",
            "chequeno",
            "reference",
            "refnochqno",
            "refnochequeno",
            "chqrefnumber",
            "chequenumber",
            "chequerefno",
            "referenceno",
            "referencenumber",
            "instrumentno",
            "instrumentid",
        }
    ),
    "debit": frozenset(
        {
            "debit",
            "withdrawal",
            "withdrawalamt",
            "withdrawals",
            "debitamount",
            "debitamt",
            "withdrawalamount",
            "withdrawaldr",
            "withdrawalinr",
            "withdrawalamountinr",
            "debitinr",
            "debitrs",
            "debitamountinr",
        }
    ),
    "credit": frozenset(
        {
            "credit",
            "deposit",
            "depositamt",
            "deposits",
            "creditamount",
            "creditamt",
            "depositamount",
            "depositcr",
            "depositinr",
            "depositamountinr",
            "creditinr",
            "creditrs",
            "creditamountinr",
        }
    ),
    "amount": frozenset({"amount", "amountinr", "amt", "transactionamount"}),
    "drcr": frozenset({"drcr", "crdr"}),
    "balance": frozenset(
        {"balance", "closingbalance", "balanceinr", "runningbalance", "balancers", "balanceamount"}
    ),
    "serial": frozenset({"sno", "slno", "srno", "serialno"}),
    "branch": frozenset({"initbr", "branch", "branchcode", "branchname"}),
}


@dataclass(frozen=True, slots=True)
class BankLayoutProfile:
    profile_id: str
    synonyms: dict[str, frozenset[str]]
    date_format: str | None
    """A format from `normalize.dates.DATE_FORMATS`, or None to infer it from the document."""
    opening_pattern: str = r"^(opening balance|balance b/?f opening)$"
    closing_pattern: str = r"^closing balance$"
    brought_forward_pattern: str = r"^(balance )?(b/f|brought forward)$"
    carried_forward_pattern: str = r"^(balance )?(c/f|carried forward)$"
    footer_pattern: str = r"^page [0-9]+( of [0-9]+)?$"
    summary_title: str = "STATEMENT SUMMARY"
    summary_labels: tuple[tuple[str, str], ...] = field(
        default=(
            ("Opening Balance", "opening"),
            ("Total Debits", "debits"),
            ("Total Credits", "credits"),
            ("Closing Balance", "closing"),
        )
    )
    """(label as printed, field) pairs for the summary block lines `Label : value`."""

    @property
    def is_generic(self) -> bool:
        return self.date_format is None


GENERIC_PROFILE_ID = "GENERIC"

GENERIC = BankLayoutProfile(profile_id=GENERIC_PROFILE_ID, synonyms=SYNONYMS, date_format=None)

SYNTHETIC_BANK_ONE = BankLayoutProfile(
    profile_id="SYNTHETIC-BANK-ONE-L1",
    synonyms={
        "date": frozenset({"date"}),
        "value_date": frozenset({"valuedt"}),
        "narration": frozenset({"narration"}),
        "ref": frozenset({"chqrefno"}),
        "debit": frozenset({"withdrawalamt"}),
        "credit": frozenset({"depositamt"}),
        "balance": frozenset({"closingbalance"}),
    },
    date_format="%d/%m/%Y",
)

KNOWN_PROFILES: tuple[BankLayoutProfile, ...] = (SYNTHETIC_BANK_ONE,)
"""Tried in order; the first whose header matches is used. If none matches, `GENERIC` is tried."""
