"""Who was paid, or who paid: the party's name inside a bank narration.

Indian banks print the name between separators, with a channel, a branch code (IFSC), a reference number, a UPI
address and a remark around it, in a different order for each bank. `counterparty_of` splits the narration, removes
every part that is known NOT to be a name, and returns the first part that is left. It returns None when no part is
clearly a name ("NEFT CR SALES INV"): a party is never guessed, and a row without a party is simply not followed.

`identity_key` is the text two statements must share to mean the same party: `PARTY_KEY_V1` without "M/S" in front and
without the legal form behind ("KAVYA AGENCIES PVT LTD" and "M/S KAVYA AGENCIES" are one party). Different spellings
stay different parties; the Fraud agent reports names that only look alike, and never joins them.

Pure functions over untrusted text: no I/O, nothing logged, bounded input, never raises.

Layer: L2 (ingestion). Allowed imports: contracts only.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

from saakshya.ingestion.normalize.party_key import party_key_v1

MAX_NARRATION: Final = 512
MAX_NAME: Final = 120
MIN_CUT_NAME: Final = 8
COUNTERPARTY_VERSION: Final = "COUNTERPARTY_V1"

_MS: Final = "\x01"  # stands for the slash of "M/S" while the text is split
_SPLIT = re.compile(r"\s*(?:[/*|:]|--+|(?<=[A-Z0-9 ])-(?=[A-Z0-9 X])|-)\s*")
_IFSC = re.compile(r"[A-Z]{4}0[A-Z0-9]{6}")
_HAS_REFERENCE = re.compile(r"(?=(?:.*[0-9]){5})[A-Z0-9]+")  # five digits or more in one word
_MASKED = re.compile(r"[0-9]*X{3,}[0-9]*")
_CASH = re.compile(r"(?:CASH|ATM|ATW|NWD|EAW)\b")
_LETTERS = re.compile(r"[A-Z]")

# words a bank prints around a name; a part made only of these is not a name
_CHANNEL = frozenset(
    [
        "UPI",
        "NEFT",
        "RTGS",
        "IMPS",
        "ACH",
        "NACH",
        "ECS",
        "MMT",
        "BIL",
        "INB",
        "IB",
        "TPT",
        "FT",
        "TRF",
        "TFR",
        "CLG",
        "CTS",
        "MICR",
        "POS",
        "ATM",
        "ATW",
        "NWD",
        "EAW",
        "P2A",
        "P2M",
        "P2P",
        "CHQ",
        "CHEQUE",
        "CR",
        "DR",
        "BY",
        "TO",
        "FROM",
        "TRANSFER",
        "FUNDS",
        "FUND",
        "SENT",
        "RECEIVED",
        "RECD",
        "PAID",
        "REV",
        "REVERSAL",
        "RETURN",
        "RET",
        "I",
        "W",
        "O",
        "NETBANK",
        "NET",
        "BANKING",
        "MOBILE",
        "ONLINE",
        "VIA",
        "TP",
        "AC",
        "ACC",
        "ACCOUNT",
        "NO",
        "REF",
        "TXN",
        "ID",
        "UTR",
    ]
)
_REMARK = frozenset(
    [
        "PAYMENT",
        "PAYMENTS",
        "PAY",
        "SALES",
        "SALE",
        "INV",
        "INVOICE",
        "BILL",
        "SUPPLIER",
        "SUPPLIERS",
        "SUPPLIES",
        "STOCK",
        "GOODS",
        "RENT",
        "SALARY",
        "STAFF",
        "ADVANCE",
        "PURCHASE",
        "CHARGES",
        "CHARGE",
        "FEE",
        "FEES",
        "INTEREST",
        "GST",
        "TAX",
        "TDS",
        "CPIN",
        "SMS",
        "CASH",
        "DEP",
        "DEPOSIT",
        "WITHDRAWAL",
        "WDL",
        "SELF",
        "OWN",
        "EMI",
        "LOAN",
        "MISC",
        "OTHERS",
        "CREDIT",
        "DEBIT",
        "CARD",
        "ANNUAL",
        "PH",
        "TILL",
        "CLOSED",
        "INSUFFICIENT",
        "OPENING",
        "CLOSING",
        "BALANCE",
        "ELECTRICITY",
        "APR",
        "MAY",
        "JUN",
        "JUL",
        "AUG",
        "SEP",
        "OCT",
        "NOV",
        "DEC",
        "JAN",
        "FEB",
        "MAR",
        "Q1",
        "Q2",
        "Q3",
        "Q4",
        "AND",
        "FOR",
        "OF",
        "THE",
    ]
)
_BANKS = frozenset(
    [
        "HDFC",
        "HDFCBANK",
        "SBI",
        "SBIN",
        "ICICI",
        "ICIC",
        "AXIS",
        "UTIB",
        "KOTAK",
        "KKBK",
        "YES",
        "YESB",
        "PNB",
        "PUNB",
        "BOB",
        "BARB",
        "CANARA",
        "CNRB",
        "UNION",
        "UBIN",
        "IDBI",
        "IBKL",
        "INDUSIND",
        "INDB",
        "IDFC",
        "IDFB",
        "FEDERAL",
        "FDRL",
        "RBL",
        "RATN",
        "PAYTM",
        "PYTM",
        "AIRP",
        "BANK",
        "STATE",
        "INDIA",
        "NATIONAL",
    ]
)
_NOISE = _CHANNEL | _REMARK | _BANKS
_LEGAL = frozenset(["PVT", "PRIVATE", "LTD", "LIMITED", "LLP", "CO", "COMPANY"])
_CITY_NOTE = frozenset({"C", "D", "MU", "MUM", "MUMBAI", "DEL", "BLR", "HYD", "CHN"})


def _words(part: str) -> list[str]:
    return [w.strip(".,()[]#'\"") for w in part.split()]


def _name_in(part: str) -> str | None:
    """The name in one part, or None. Known words are cut from its two ends only: a name keeps its own middle."""
    if "@" in part:  # a UPI address
        return None
    words = [w for w in _words(part) if w]
    kept = [
        w
        for w in words
        if not (_IFSC.fullmatch(w) or _HAS_REFERENCE.fullmatch(w) or _MASKED.fullmatch(w))
    ]
    while kept and (kept[0] in _NOISE or kept[0].isdigit()):
        kept.pop(0)
    while kept and (kept[-1] in _NOISE or kept[-1].isdigit()):
        kept.pop()
    if not kept or all(w in _NOISE or w in _CITY_NOTE or w in _LEGAL for w in kept):
        return None
    name = " ".join(kept)
    return name if len(_LETTERS.findall(name)) >= 3 else None


def counterparty_of(narration: str) -> str | None:
    """The other party's name as printed (upper case), or None when the narration does not clearly carry one."""
    text = " ".join(narration[:MAX_NARRATION].upper().split())
    if not text.isascii():
        return None  # a look-alike letter could pass for another party: not read
    if _CASH.match(text):
        return None  # cash has no other party; what follows is a branch or a machine
    text = re.sub(r"\bM/S\b\.?", f"M{_MS}S", text)
    for part in _SPLIT.split(text):
        name = _name_in(part)
        if name is not None:
            return name.replace(_MS, "/")[:MAX_NAME]
    return None


def identity_key(name: str) -> str:
    """The key two statements share for one party; empty when nothing is left."""
    words = party_key_v1(name).replace(",", " ").replace(".", " ").split()
    if words and words[0] == "M/S":
        words = words[1:]
    for start in range(1, len(words)):
        if _is_legal_form("".join(words[start:])):
            return " ".join(words[:start])
    return " ".join(words)


_LEGAL_FORMS: Final = (
    "PRIVATELIMITED",
    "PVTLIMITED",
    "PVTLTD",
    "PRIVATELTD",
    "LIMITED",
    "LTD",
    "LLP",
    "COMPANY",
    "ANDCOMPANY",
    "&CO",
)


def _is_legal_form(tail: str) -> bool:
    """`tail` is a legal form, whole or cut off by the bank, with the spaces a wrapped line puts inside words removed
    ("PRIVA TE LIMITED", "PVT L TD", "PRIV"). One or two letters are not enough to say so."""
    return tail in _LEGAL or (
        len(tail) >= 3 and any(form.startswith(tail) for form in _LEGAL_FORMS)
    )


def known_holder(key: str, holders: Iterable[str]) -> str:
    """`key`, or the one account holder of this case whose name starts with it. A bank cuts long names ("KAVYA AGEN").

    Only names of people whose own statement is in the case are completed, only from eight characters, and only when
    exactly one holder fits. Otherwise the name stays as it is printed."""
    printed = key.replace(" ", "")  # a wrapped line can put a space inside a word
    if len(printed) < MIN_CUT_NAME:
        return key
    fits = {h for h in holders if h.replace(" ", "").startswith(printed)}
    return fits.pop() if len(fits) == 1 else key
