"""What to ask the owner, and a draft letter that asks for the papers. Fixed sentences, filled from one case.

The letter never says that anything looks wrong: telling a customer about a fraud flag could spoil the check. It only
asks for papers. The questions are for the officer and do say why. Nothing here is ever sent."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from saakshya.agents.cam_writer.words import RULES
from saakshya.assistant.cards import DOCS, MANDATORY, money, plain


@dataclass(frozen=True, slots=True)
class Ask:
    question: str
    why: str
    ev_ids: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Brief:
    asks: tuple[Ask, ...]
    papers: tuple[str, ...]
    letter: str


_BY_CODE: Final[Mapping[str, tuple[str, str]]] = {
    "ROUND_TRIPPING": (
        "Why did you pay this party and get the money back? What was bought or sold?",
        "invoices and delivery notes for the companies that you both pay and receive money from",
    ),
    "GST_BANK_MISMATCH": (
        "The bank and the GST return show different sales. What makes the difference: loans, cash sales, other income or late payments?",
        "your sales register and a sheet that matches bank receipts with your GST return",
    ),
    "WINDOW_DRESSING": (
        "Why does money come in at the end of the month and leave again a few days later?",
        "papers for the large deposits near month end",
    ),
    "KYC_IDENTITY_MISMATCH": (
        "One of the papers is in another name or PAN. Whose is it, and why was it given?",
        "the same paper again, in the name and PAN of your business",
    ),
    "UDYAM_INVALID": (
        "The Udyam certificate does not match the business. When was it registered, and under which name?",
        "your current Udyam certificate, downloaded from the Udyam portal",
    ),
    "BALANCE_BREAK": (
        "One balance in the bank statement does not add up. How did you get this file?",
        "your bank statement again, sent by your bank or downloaded from net banking",
    ),
    "HIDDEN_TEXT": (
        "One file has text that a reader can't see. Who made this file, and with which program?",
        "a fresh copy of the document, straight from where it was issued",
    ),
    "TAMPER_METADATA": (
        "One file looks changed after it was made. Who worked on it?",
        "a fresh copy of the document, straight from where it was issued",
    ),
    "RELATED_PARTY": (
        "Do you, your family or your partners own any of the companies you trade with?",
        "a list of companies in which you or your family have a share",
    ),
    "MISSING_FILING": (
        "One GST return was not filed. Why, and when will it be filed?",
        "the GST return that has not been filed yet",
    ),
    "FS_MISMATCH": (
        "The financial statements and the other papers show different figures. Which one is right?",
        "financial statements signed by your accountant",
    ),
}
_BY_RULE: Final[Mapping[str, tuple[str, str]]] = {
    "POL-DSCR-001": ("The cash does not cover this loan. Would a smaller loan or a longer time work for you?", ""),
    "POL-BNC-001": ("Several cheques or mandates bounced. What happened in those months?", "a short note on the cheques that bounced"),
    "POL-BUR-001": ("The credit score is low. Which loan or card was paid late, and is it settled now?", "a letter from the lender if an old loan is settled"),
    "POL-BUR-002": ("The credit report is old. Did you take any loan since then?", "a recent credit report"),
    "POL-CSH-001": ("A large part of the deposits is cash. Who pays you in cash, and why?", "cash book or bills for the cash sales"),
    "POL-CON-001": ("One buyer gives most of your money. What happens if this buyer stops or pays late?", "the contract or orders of your largest buyer"),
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
    papers += [f"your {DOCS[t]}" for t in MANDATORY if t not in have]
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
                f"invoices, delivery notes and agreements for your payments with {names}",
            )
        elif f["code"] in _BY_CODE:
            question, paper = _BY_CODE[f["code"]]
            add(question, plain(f["text"]), f["ev_ids"], paper)
    for p in review.get("policy_results", []):
        if p["outcome"] == "FAIL" and p["rule_id"] in _BY_RULE:
            question, paper = _BY_RULE[p["rule_id"]]
            add(question, f'The rule "{RULES[p["rule_id"]][0]}" did not pass.', p["ev_ids"], paper)
    if not asks and review.get("proposal"):
        add("What will you use the loan for, and how will it bring in more money?", "Nothing in the papers needs explaining, so this is about the plan.", (), "")  # fmt: skip
        add("Who are your two largest buyers, and how long have they bought from you?", "It shows how steady the income is.", (), "")  # fmt: skip
    name = case.get("applicant_label") or "Customer"
    if papers:
        body = "\n".join(f"{i}. {p[:1].upper() + p[1:]}" for i, p in enumerate(papers, 1))
        letter = (
            f"Dear {name},\n\nThank you for your loan application. To continue, we need the following:\n\n{body}\n\n"
            "Please upload them or bring them to the branch. If one of them is not available, tell us why.\n\n"
            "This is only a request for papers. It is not a decision on your loan.\n\nCredit desk"
        )
    else:
        letter = ""
    return Brief(tuple(asks), tuple(papers), letter)


__all__ = ["Ask", "Brief", "build_brief"]
