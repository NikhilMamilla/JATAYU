"""kernel.finance.narration: versioned narration rules (shared by Cash-Flow and Fraud).

Owner: Sathwik
Allowed imports: the standard library (``re``, ``unicodedata``).
Status: RULES v1, PARTIAL: cash, reversal/refund, loan disbursal, interest (Fri 4 Dec 2026);
returned payments / bounces (Sat 5 Dec); EMI (with SIP/insurance veto), salary, GST payment
(Sun 6 Dec, spike F4). Precision/recall on the F4 corpus: docs/architecture/finance/spike_verdicts.md.

Bank wording trap (returns): "I/W RTN" (inward clearing return) means a cheque the account holder
ISSUED came back unpaid: the holder's own bounce. "O/W RTN" (outward clearing return) means a
cheque the holder DEPOSITED came back: the payer's bounce. The rules below name the classes
OWN_PAYMENT and RECEIVED_CHEQUE to avoid the inward/outward confusion.

Rules
- Patterns run on a NORMALISED narration: uppercase, every control or non-printable character
  (NUL, newline, tab...) replaced by a space, whitespace collapsed, at most 512 characters.
- Word boundaries everywhere, so a company called CASHEW TRADERS is not a cash deposit and a
  person called EMILY is not an EMI.
- No Unicode folding: a Cyrillic or full-width look-alike letter does NOT match the ASCII word.
  Bank narrations are ASCII; a look-alike is treated as "not this rule", never as a match.
- No floats, no fuzzy scores. A rule matches or it does not.
These patterns are modelled on commonly seen Indian bank narration styles and have been tested
only on synthetic text. Validation on real bank statements is future work.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

RULES_VERSION: Final = 1
MAX_NARRATION_CHARS: Final = 512
_WHITESPACE: Final = re.compile(r"\s+")


def _clean_char(ch: str) -> str:
    category = unicodedata.category(ch)
    if (
        category == "Cf"
    ):  # zero-width and other format characters: delete, so "CA\u200bSH" is "CASH"
        return ""
    if category.startswith(("C", "Z")):  # NUL, newline, tab, other controls and separators
        return " "
    return ch


def normalise_narration(text: str) -> str:
    """Uppercase, delete format characters, turn controls into spaces, collapse spaces, cap length.

    Format characters (zero-width space/joiner) are deleted rather than turned into spaces, so
    inserting one inside a keyword cannot hide it from a rule.
    """
    cleaned = "".join(_clean_char(ch) for ch in text[: MAX_NARRATION_CHARS * 4])
    return _WHITESPACE.sub(" ", cleaned).strip().upper()[:MAX_NARRATION_CHARS]


def _rule(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.ASCII)


CASH_DEPOSIT: Final = _rule(r"\b(?:CASH\s*DEP(?:OSIT)?|CSH\s*DEP|BY\s+CASH|CASH\s+CR|CDM)\b")
REVERSAL: Final = _rule(r"\b(?:REV|REVERSAL|REVERSED|REFUND|REFUNDED)\b")
LOAN_DISBURSAL: Final = _rule(r"\b(?:LOAN\s+DISB[A-Z]*|DISBURSAL|DISBURSEMENT|DISBURSED)\b")
INTEREST_CREDIT: Final = _rule(
    r"\b(?:INT\.?\s*PD|INT\s+PAID|INTEREST\s+(?:CREDIT|PAID|CR)|SB\s+INT|CR\s+INT)\b"
)


# ---- returned payments (bounces). A return needs a strong word (BOUNCE, DISHONOURED, INSUFFICIENT
# FUNDS), or a charges phrase, or a RETURN-type word TOGETHER with a payment-instrument word, so
# that "TAX RETURN FILING" or "RETURN GIFTS PVT LTD" are not bounces.
RETURN_STRONG: Final = _rule(
    r"\b(?:BOUNCED?|BOUNCES|DISHONOU?RED|INSUFF(?:ICIENT)?\s*(?:FUNDS?|BAL(?:ANCE)?)"
    r"|FUNDS\s+INSUFFICIENT|EXCEEDS\s+ARRANGEMENT)\b"
)
RETURN_WORD: Final = _rule(r"\b(?:RTN|RET|RETD|RETURN|RETURNED)\b")
RETURN_CONTEXT: Final = _rule(
    r"(?:\b(?:CHQ|CHEQUE|NACH|ECS|ACH|CLG|CLEARING|MANDATE|SI|DRAWER|INSUFF[A-Z]*|FUNDS)\b"
    r"|\b[IO]/?W\b)"
)
RETURN_CHARGES: Final = _rule(
    r"\b(?:RTN|RET|RETURN|BOUNCE|DISHONOU?R)\s*(?:CHG|CHGS|CHRG|CHRGS|CHARGES?)\b"
)
RECEIVED_CHEQUE_RETURN: Final = _rule(
    r"(?:\b(?:O/?W|OUTWARD)\s*(?:CLG\s*)?(?:CHQ\s*)?(?:RTN|RET|RETURN)\b"
    r"|\b(?:CHQ\s+)?DEP(?:OSIT)?\s+(?:RTN|RET|RETURN)\b)"
)
OWN_PAYMENT_RETURN: Final = _rule(
    r"(?:\b(?:I/?W|INWARD)\s*(?:CLG\s*)?(?:CHQ\s*)?(?:RTN|RET|RETURN)\b"
    r"|\b(?:NACH|ECS|ACH|SI|MANDATE)\b)"
)


# ---- loan instalments (EMI). Mandate debits are also used for SIPs and insurance premiums, so an
# investment/insurance word vetoes the match.
EMI_DEBIT: Final = _rule(
    r"\b(?:EMI|LOAN\s+(?:REPAY[A-Z]*|INST[A-Z]*|EMI|A/C|AC)|(?:NACH|ACH|ECS)\s*(?:DR|DEBIT)"
    r"|SI\s+LOAN|INSTAL{1,2}MENT|TERM\s+LOAN)\b"
)
EMI_VETO: Final = _rule(
    r"\b(?:SIP|MF|MUTUAL\s+FUNDS?|LIC|INSURANCE|PREMIUM|BSE\s*STAR|NPS|PPF|RD\s+INST[A-Z]*)\b"
)
SALARY: Final = _rule(
    r"\b(?:SALARY|SALARIES|PAYROLL|WAGES|SAL\s+(?:CR|CREDIT|FOR|ADV|JAN|FEB|MAR|APR|MAY|JUN"
    r"|JUL|AUG|SEP|OCT|NOV|DEC)|STIPEND)\b"
)
GST_PAYMENT: Final = _rule(r"\b(?:GST\s*(?:PMT|PAYMENT|CHALLAN|TAX|DEP)|GSTN|CPIN|CBIC\s+GST)\b")


def is_emi(narration: str) -> bool:
    """True if the narration looks like a loan instalment and not a SIP/insurance mandate."""
    text = normalise_narration(narration)
    return bool(EMI_DEBIT.search(text)) and not EMI_VETO.search(text)


def is_return(narration: str) -> bool:
    """True if the narration describes a returned (bounced) payment or its charges."""
    text = normalise_narration(narration)
    return bool(
        RETURN_STRONG.search(text)
        or RETURN_CHARGES.search(text)
        or (RETURN_WORD.search(text) and RETURN_CONTEXT.search(text))
    )


def matches(rule: re.Pattern[str], narration: str) -> bool:
    """True if the rule matches the narration after normalisation (idempotent on normalised text)."""
    return rule.search(normalise_narration(narration)) is not None
