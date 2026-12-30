"""Sarathi: our own answer first; only when there is none, and the question is about nobody, an online model."""

from __future__ import annotations

from typing import Final

from saakshya.api.deps import Services
from saakshya.api.guide_online import Guide, about_a_name
from saakshya.api.insight_view import HelperBody, HelperLineView, HelperView
from saakshya.assistant.guard import about_a_customer
from saakshya.assistant.guide import PAGES

STAYS: Final = "This is about a customer, so it stays on this computer. Here is what I know:"
_CASES: Final = 200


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


def ask_sarathi(services: Services, guide: Guide, body: HelperBody) -> HelperView:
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
    page = PAGES[body.page].name if body.page else "none"
    result, said = guide.ask(body.question, page, names)
    if result != "ONLINE":
        return done.model_copy(update={"wider": result})
    return HelperView(how="ONLINE", lines=[HelperLineView(text=x) for x in said])
