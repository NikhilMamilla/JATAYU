"""Plain words for the codes a claim carries, used only when a memo sentence is rendered.

Owner: Saket. Allowed imports: standard library, contracts. Status: IMPLEMENTED (decision 94).

The claims keep their codes (`CIRCULAR_TRADING`, `POL-FRD-001`, `CHK_NEAR_LIMIT`): they are what the system stores and
hashes. A credit memo is read by a person, so the sentence says what the code means. An unknown code comes back as it
is, never as a guess. No figure is computed or changed: a number keeps its digits, a share of 1 is shown as a percent.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from typing import Final

from saakshya.contracts.cam import Claim
from saakshya.contracts.money import format_inr

FINDINGS: Final[Mapping[str, str]] = {
    "CIRCULAR_TRADING": "money that went in a circle",
    "ROUND_TRIPPING": "money that went out and came back",
    "GST_BANK_MISMATCH": "a gap between the bank and the GST return",
    "MISSING_FILING": "a GST return that was not filed",
    "WINDOW_DRESSING": "month-end money that left again",
    "RELATED_PARTY": "business with a related party",
    "REVERSAL_PATTERN": "credits that were reversed later",
    "POSSIBLE_SAME_PARTY": "payer names that may be the same party",
    "UNIT_ANOMALY": "amounts that look like the wrong unit",
    "MULTIHOP_NOT_ASSESSABLE": "a way to follow money through other parties, because the case has a single account holder",
    "CYCLE_SEARCH_TRUNCATED": "a complete search for money circles",
}

RULES: Final[Mapping[str, tuple[str, str]]] = {
    "POL-AMT-001": ("Loan amount", "paise"),
    "POL-TEN-001": ("Tenure", "months"),
    "POL-DSCR-001": ("Cover after the loan", "number"),
    "POL-BNC-001": ("Cheque bounces", "number"),
    "POL-KYC-001": ("PAN and name match", "yes"),
    "POL-UDY-001": ("Udyam registration valid", "yes"),
    "POL-SEC-001": ("Business type allowed", "code"),
    "POL-RSK-001": ("Risk grade available", "yes"),
    "POL-FRD-001": ("Critical fraud flags", "number"),
    "POL-VIN-001": ("Years in business", "months"),
    "POL-BUR-001": ("Credit score", "number"),
    "POL-BUR-002": ("Credit report is recent", "days"),
    "POL-REC-001": ("GST matches the bank", "yes"),
    "POL-CSH-001": ("Cash share of deposits", "share"),
    "POL-CON-001": ("Largest single payer", "share"),
}
"""The rule's name and the unit of its fact, the same words as the Rules table (`web/src/lib/words.ts`)."""

OBJECTIONS: Final[Mapping[str, str]] = {
    "CHK_POLICY_HARD": "a hard policy rule did not pass",
    "CHK_AGENT_FAILED": "part of the analysis is missing",
    "CHK_AGENT_INCONCLUSIVE": "a required figure could not be concluded",
    "CHK_CRITICAL_FINDING": "a critical finding needs attention",
    "CHK_SCAN_SIGNAL": "the file scan found something unusual",
    "CHK_GST_MISSING": "GST data is missing",
    "CHK_MISSING_MONTHS": "a figure covers only part of the period",
    "CHK_STALE_BUREAU": "the credit report is too old",
    "CHK_NEAR_LIMIT": "a hard rule passed, close to its limit",
    "CHK_CONTRADICTION": "records disagree",
    "CHANGED_STATEMENT": "a row of the bank statement does not add up, so the statement can't be trusted",
    "CHK_BINDING_NOT_REQUESTED": "the loan is limited by a rule, not by the request",
    "CHK_FALLBACK_USED": "a step used its backup method",
    "CHK_CAM_INSUFFICIENT_EVIDENCE": "a memo sentence had no source",
}


def objection_words(code: str, blocker_class: str) -> str:
    """The key of `OBJECTIONS` for one objection. A contradiction that nobody can answer away is a changed statement."""
    return "CHANGED_STATEMENT" if code == "CHK_CONTRADICTION" and blocker_class == "HARD" else code


CONSTRAINTS: Final[Mapping[str, str]] = {
    "REQUESTED": "the amount that was asked for",
    "POLICY_CAP": "the policy limit",
    "DSCR_CAPACITY": "what the cash can repay",
    "MIN_TICKET": "the smallest loan allowed",
    "TENURE_LIMIT": "the tenure limit",
    "NONE_FEASIBLE": "no loan fits the facts and the rules",
}

_LIMIT: Final = re.compile(r"^([A-Z_]+)(?: (.+))?$")
_ENDING: Final = {
    "LTE": "{} or less",
    "GTE": "{} or more",
    "LT": "less than {}",
    "GT": "more than {}",
    "EQ": "{}",
}


def rule_name(rule_id: str) -> str:
    return RULES[rule_id][0] if rule_id in RULES else rule_id


def _amount(text: str, unit: str) -> str:
    """The number `text` in the rule's unit; `text` itself when it is not a number of that kind."""
    if unit == "paise" and text.isascii() and text.isdigit():
        return format_inr(int(text))
    if unit in ("months", "days"):
        return f"{text} {unit}"
    if unit == "share":
        try:
            return f"{(Decimal(text) * 100).normalize():f}%"
        except InvalidOperation:
            return text
    return text


def _yes_no(text: str, *, turned: bool) -> str:
    holds = text == "true"
    return "Yes" if holds != turned else "No"


def rule_values(rule_id: str, observed: str, limit: str) -> tuple[str, str]:
    """(found, needed) in words. `turned`: a rule named after the good case whose fact is the bad one (IS_FALSE)."""
    unit = RULES[rule_id][1] if rule_id in RULES else ""
    turned = unit == "yes" and limit == "IS_FALSE"
    found = (
        _yes_no(observed, turned=turned)
        if observed in ("true", "false")
        else _amount(observed, unit)
    )
    if limit in ("IS_TRUE", "IS_FALSE"):
        return found, "Yes" if unit == "yes" or limit == "IS_TRUE" else "No"
    match = _LIMIT.match(limit)
    if match and match[1] in _ENDING and match[2]:
        return found, _ENDING[match[1]].format(_amount(match[2], unit))
    return found, limit


def values_in_words(claim: Claim) -> dict[str, str]:
    """The claim's placeholder values as the memo prints them."""
    values = {name: spec.value_text for name, spec in claim.placeholders.items()}
    code = claim.claim_code
    if code == "CLAIM_FRAUD_FLAG":
        values["CODE"] = FINDINGS.get(values["CODE"], values["CODE"])
    elif code in ("CLAIM_OBJECTION_OPEN", "CLAIM_OBJECTION_ANSWERED"):
        values["CODE"] = OBJECTIONS.get(values["CODE"], values["CODE"])
    elif code == "CLAIM_BINDING_CONSTRAINT":
        values["CONSTRAINT"] = CONSTRAINTS.get(values["CONSTRAINT"], values["CONSTRAINT"])
    elif code == "CLAIM_POLICY_FAIL":
        found, needed = rule_values(values["RULE"], values["OBSERVED"], values["LIMIT"])
        values.update(RULE=rule_name(values["RULE"]), OBSERVED=found, LIMIT=needed)
    elif code == "CLAIM_MISSING_EVIDENCE":
        what = values["WHAT"]
        if what in FINDINGS:
            what = FINDINGS[what]
        elif what.startswith("the input of rule "):
            what = f'the figure for the rule "{rule_name(what.removeprefix("the input of rule "))}"'
        elif what.startswith("evidence for "):
            code_name = what.removeprefix("evidence for ")
            what = f"the source of {FINDINGS.get(code_name, code_name)}"
        values["WHAT"] = what
    return values
