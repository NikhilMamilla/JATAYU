"""Sarathi: our own answer first; only when there is none, and the question is about lending work and about nobody, an
online model."""

from __future__ import annotations

import re
from typing import Final

from saakshya.api.deps import Services
from saakshya.api.guide_online import Guide, about_a_name
from saakshya.api.insight_view import HelperBody, HelperLineView, HelperView
from saakshya.assistant.guard import about_a_customer
from saakshya.assistant.guide import PAGES
from saakshya.contracts.enums import Role

STAYS: Final = "This is about a customer, so it stays on this computer. Here is what I know:"
REFUSAL: Final = "I can help only with this app and lending work."
_CASES: Final = 200
_LENDING: Final = frozenset(
    [
        "loan",
        "lend",
        "lender",
        "lending",
        "borrower",
        "customer",
        "client",
        "msme",
        "business",
        "bank",
        "statement",
        "gst",
        "bureau",
        "credit",
        "debt",
        "collateral",
        "security",
        "cash",
        "emi",
        "interest",
        "repayment",
        "fraud",
        "document",
        "paper",
        "invoice",
        "turnover",
        "profit",
        "sales",
        "balance",
        "kyc",
        "rbi",
        "appraisal",
        "memo",
        "sanction",
        "underwriting",
        "risk",
    ]
)
_ALSO: Final = {
    Role.OFFICER: frozenset(
        ["interview", "visit", "call", "explain", "decline", "refuse", "complaint"]
    ),
    Role.ANALYST: frozenset(["ratio", "trend", "analysis", "cashflow", "dscr"]),
    Role.ADMIN: frozenset(["audit", "password", "user", "log", "access", "policy", "privacy"]),
}


def about_lending_work(question: str, role: Role) -> bool:
    """At least one word of the list, whole, as it is or in the plural. It can refuse a valid question."""
    words = _LENDING | _ALSO[role]
    ends = (("", ""), ("s", ""), ("es", ""), ("ies", "y"), ("yses", "ysis"))
    return any(
        w.endswith(end) and w.removesuffix(end) + one in words
        for w in re.findall(r"[a-z]+", question.lower())
        for end, one in ends
    )


def _what_we_know(services: Services, body: HelperBody) -> list[HelperLineView]:
    """The state of the case that is named, or of the open one."""
    cases, _ = services.list_cases(None, 0, _CASES)
    case = next(
        (c for c in cases if about_a_name(body.question, c.applicant_label or "")), None
    ) or next((c for c in cases if c.case_id == body.case_id), None)
    if case is not None:
        done = services.ask_desk(f"what is the status of {case.applicant_label}", case.case_id)
        if done.how in ("CASE", "CASES"):
            return done.lines[:1]
    return [HelperLineView(text="Nothing in the stored cases answers it.")]


def ask_sarathi(services: Services, guide: Guide, body: HelperBody, role: Role) -> HelperView:
    done = services.ask_desk(body.question, body.case_id, body.page or "")
    if done.how != "NOT_FOUND":
        return done
    if not guide.set_up():
        return done.model_copy(update={"wider": "NOT_SET_UP"})
    if not services.guide_is_on():
        return done.model_copy(update={"wider": "OFF"})
    names = services.private_names()
    if about_a_customer(body.question, names):
        lines = [HelperLineView(text=STAYS), *_what_we_know(services, body)]
        return HelperView(how="STAYS", lines=lines)
    refused = done.model_copy(update={"lines": [HelperLineView(text=REFUSAL)]})
    if not about_lending_work(body.question, role):
        return refused
    page = PAGES[body.page].name if body.page else "none"
    result, said = guide.ask(body.question, page, names, role)
    if result == "OUT_OF_SCOPE":
        return refused
    if result != "ONLINE":
        return done.model_copy(update={"wider": result})
    return HelperView(how="ONLINE", lines=[HelperLineView(text=x) for x in said])
