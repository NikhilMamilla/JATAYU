"""What to ask the owner, and which papers to ask for. Fixed sentences, filled from one case.

The questions are for the officer and do say why. A message to the customer (`letters`) only asks for the papers: it
never says that anything looks wrong, and never names another company."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from saakshya.agents.cam_writer.words import RULES
from saakshya.assistant.cards import MANDATORY, money, plain


@dataclass(frozen=True, slots=True)
class Ask:
    question: str
    why: str
    ev_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Brief:
    asks: tuple[Ask, ...]
    papers: tuple[str, ...]
    """Keys of `letters.en.PAPERS`: what a message to the customer asks for."""


_BY_CODE: Final[Mapping[str, tuple[str, str]]] = {
    "ROUND_TRIPPING": (
        "Why did you pay this party and get the money back? What was bought or sold?",
        "INVOICES",
    ),
    "GST_BANK_MISMATCH": (
        "The bank and the GST return show different sales. What makes the difference: loans, cash sales, other income or late payments?",
        "SALES",
    ),
    "WINDOW_DRESSING": (
        "Why does money come in at the end of the month and leave again a few days later?",
        "MONTH_END",
    ),
    "KYC_IDENTITY_MISMATCH": (
        "One of the papers is in another name or PAN. Whose is it, and why was it given?",
        "SAME_PAPER",
    ),
    "UDYAM_INVALID": (
        "The Udyam certificate does not match the business. When was it registered, and under which name?",
        "UDYAM_FRESH",
    ),
    "BALANCE_BREAK": (
        "One balance in the bank statement does not add up. How did you get this file?",
        "STATEMENT_FRESH",
    ),
    "HIDDEN_TEXT": (
        "One file has text that a reader can't see. Who made this file, and with which program?",
        "COPY_FRESH",
    ),
    "TAMPER_METADATA": (
        "One file looks changed after it was made. Who worked on it?",
        "COPY_FRESH",
    ),
    "RELATED_PARTY": (
        "Do you, your family or your partners own any of the companies you trade with?",
        "FAMILY",
    ),
    "MISSING_FILING": (
        "One GST return was not filed. Why, and when will it be filed?",
        "GST_LATE",
    ),
    "FS_MISMATCH": (
        "The financial statements and the other papers show different figures. Which one is right?",
        "ACCOUNTS_SIGNED",
    ),
}
_BY_RULE: Final[Mapping[str, tuple[str, str]]] = {
    "POL-DSCR-001": ("The cash does not cover this loan. Would a smaller loan or a longer time work for you?", ""),
    "POL-BNC-001": ("Several cheques or mandates bounced. What happened in those months?", "NOTE_RETURNED"),
    "POL-BUR-001": ("The credit score is low. Which loan or card was paid late, and is it settled now?", "SETTLED"),
    "POL-BUR-002": ("The credit report is old. Did you take any loan since then?", "CREDIT_REPORT"),
    "POL-CSH-001": ("A large part of the deposits is cash. Who pays you in cash, and why?", "CASH_BOOK"),
    "POL-CON-001": ("One buyer gives most of your money. What happens if this buyer stops or pays late?", "ORDERS"),
    "POL-VIN-001": ("The business is young. What did you do before this, and in the same trade?", ""),
}  # fmt: skip


def _title(name: str) -> str:
    return name.title() if name.isupper() else name


def build_brief(
    case: Mapping[str, Any], work: Mapping[str, Any], review: Mapping[str, Any]
) -> Brief:
    asks: list[Ask] = []
    papers: list[str] = []
    seen: set[str] = set()

    def add(question: str, why: str, ev: Sequence[str], paper: str) -> None:
        if question in seen:
            return
        seen.add(question)
        asks.append(Ask(question, why, tuple(ev)))
        if paper and paper not in papers:
            papers.append(paper)

    have = {d["doc_type"] for d in work.get("documents", [])}
    papers += [t for t in MANDATORY if t not in have]
    found = [
        f
        for f in review.get("findings", [])
        if f["severity"] in ("MEDIUM", "HIGH", "CRITICAL") and f["agent"] != "policy"
    ]
    for f in found:
        circle = f.get("money_circle")
        if circle:
            others = [_title(p["label"]) for p in circle["parties"] if not p.get("is_applicant")]
            names = (
                " and ".join(others)
                if len(others) < 3
                else f"{', '.join(others[:-1])} and {others[-1]}"
            )
            add(
                f"What did you buy from or sell to {names}? Who owns these companies?",
                f"{money(circle['amount_paise'])} went through them and came back in {circle['elapsed_days']} days.",
                f["ev_ids"],
                "INVOICES",
            )
        elif f["code"] in _BY_CODE:
            question, paper = _BY_CODE[f["code"]]
            add(question, plain(f["text"]), f["ev_ids"], paper)
    for p in review.get("policy_results", []):
        if p["outcome"] == "UNKNOWN" and p["rule_id"] == "POL-BNC-001":
            add(
                "Please send your bank statements for the last 6 months, with no month missing.",
                f'The rule "{RULES[p["rule_id"]][0]}" could not be checked, because the statements do not cover 6 full months.',
                p["ev_ids"],
                "BANK_6_MONTHS",
            )
        elif p["outcome"] == "FAIL" and p["rule_id"] in _BY_RULE:
            question, paper = _BY_RULE[p["rule_id"]]
            add(question, f'The rule "{RULES[p["rule_id"]][0]}" did not pass.', p["ev_ids"], paper)
    if not asks and review.get("proposal"):
        add("What will you use the loan for, and how will it bring in more money?", "Nothing in the papers needs explaining, so this is about the plan.", (), "")  # fmt: skip
        add("Who are your two largest buyers, and how long have they bought from you?", "It shows how steady the income is.", (), "")  # fmt: skip
    return Brief(tuple(asks), tuple(papers))


__all__ = ["Ask", "Brief", "build_brief"]
