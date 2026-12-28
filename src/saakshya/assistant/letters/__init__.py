"""The message to a customer after a decision: fixed sentences in English, Telugu and Hindi, one file for each language.

A draft never says fraud, circle, fake, suspicious, a score, a grade, a rule, the name of another company, or how
something was found: that would warn a dishonest customer. The main reason of a rejection is one sentence from a fixed
list, picked from what blocked the case; the officer may pick another one and may change every word."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import ModuleType
from typing import Any, Final, Literal

from saakshya.assistant.cards import money
from saakshya.assistant.letters import en, hi, te

Lang = Literal["en", "te", "hi"]
Kind = Literal["APPROVED", "SENT_BACK", "REJECTED"]
LANGS: Final[Mapping[Lang, ModuleType]] = {"en": en, "te": te, "hi": hi}
WARN: Final[tuple[str, ...]] = (*en.WARN, *te.WARN, *hi.WARN)

BY_RULE: Final[Mapping[str, str]] = {
    "POL-AMT-001": "AMOUNT",
    "POL-TEN-001": "AMOUNT",
    "POL-DSCR-001": "INCOME",
    "POL-BNC-001": "RETURNED",
    "POL-KYC-001": "PAPER",
    "POL-UDY-001": "PAPER",
    "POL-SEC-001": "SECTOR",
    "POL-RSK-001": "MISSING",
    "POL-FRD-001": "MISMATCH",
    "POL-VIN-001": "YOUNG",
    "POL-BUR-001": "CREDIT",
    "POL-BUR-002": "PAPER",
    "POL-REC-001": "MISMATCH",
    "POL-CSH-001": "OTHER",
    "POL-CON-001": "OTHER",
}
BY_FINDING: Final[Mapping[str, str]] = {
    "CIRCULAR_TRADING": "MISMATCH",
    "ROUND_TRIPPING": "MISMATCH",
    "GST_BANK_MISMATCH": "MISMATCH",
    "WINDOW_DRESSING": "MISMATCH",
    "RELATED_PARTY": "MISMATCH",
    "ITR_MISMATCH": "MISMATCH",
    "FS_MISMATCH": "MISMATCH",
    "GST_1_3B_MISMATCH": "MISMATCH",
    "KYC_IDENTITY_MISMATCH": "PAPER",
    "KYC_IDENTITY_POSSIBLE": "PAPER",
    "UDYAM_INVALID": "PAPER",
    "TAMPER_METADATA": "PAPER",
    "HIDDEN_TEXT": "PAPER",
    "ACTIVE_CONTENT": "PAPER",
    "INJECTION_PHRASE": "PAPER",
    "BUREAU_STALE": "PAPER",
    "BALANCE_BREAK": "STATEMENT",
    "MISSING_FILING": "MISSING",
    "PERIOD_GAP": "MISSING",
}


def main_reason(review: Mapping[str, Any]) -> str:
    """The key of the main reason: a changed statement, then the finding or the hard rule that blocks, then the rest."""
    findings = [f for f in review["findings"] if f["agent"] != "policy"]
    if any(
        o["code"] == "CHK_CONTRADICTION" and o["blocker_class"] == "HARD"
        for o in review["objections"]
    ):
        return "STATEMENT"
    for level in ("CRITICAL", "RULE", "HIGH", "SOFT"):
        if level in ("RULE", "SOFT"):
            kind = "HARD" if level == "RULE" else "SOFT"
            for r in review["policy_results"]:
                if r["rule_kind"] == kind and r["outcome"] != "PASS":
                    if r["outcome"] == "UNKNOWN" and r["rule_id"] == "POL-BNC-001":
                        return (
                            "STATEMENTS"  # asks for 6 months of bank statements, not "some papers"
                        )
                    return "MISSING" if r["outcome"] == "UNKNOWN" else BY_RULE.get(r["rule_id"], "OTHER")  # fmt: skip
        elif found := next((f for f in findings if f["severity"] == level), None):
            return BY_FINDING.get(found["code"], "OTHER")
    return "OTHER"


def draft(
    kind: Kind, lang: Lang, name: str, *, papers: Sequence[str] = (), reason: str = "OTHER",
    loan: Mapping[str, int] | None = None,
) -> tuple[str, str]:  # fmt: skip
    """(subject, text). `papers`: keys of `PAPERS`. `loan`: the approved amount, months, rate and EMI."""
    words = LANGS[lang]
    if kind == "APPROVED":
        assert loan is not None
        rate = f"{loan['rate_bps'] / 100:g}%"
        body = words.APPROVED.format(
            name=name, amount=money(loan["amount_paise"]), months=loan["tenure_months"], rate=rate, emi=money(loan["emi_paise"])
        )  # fmt: skip
    elif kind == "SENT_BACK" and papers:
        lines = (f"{i}. {_first_up(words.PAPERS[p])}" for i, p in enumerate(papers, 1))
        body = words.SENT_BACK.format(name=name, papers="\n".join(lines))
    elif kind == "SENT_BACK":
        body = words.SENT_BACK_NO_LIST.format(name=name)
    else:
        why, again = words.REASONS[reason]
        body = words.REJECTED.format(name=name, reason=why, again=f"{again}\n\n" if again else "")
    return words.SUBJECT, body


def _first_up(text: str) -> str:
    return text[:1].upper() + text[1:]


__all__ = ["BY_FINDING", "BY_RULE", "LANGS", "WARN", "Kind", "Lang", "draft", "main_reason"]
