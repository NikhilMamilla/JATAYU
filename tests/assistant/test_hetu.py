"""Hetu, "The reason": the chat on the case page. A "why" is answered in four short parts, a question that follows
stands on the answer before it, and the two questions below an answer really can be answered."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from saakshya.api.insight_view import policy_numbers
from saakshya.assistant.cards import build
from saakshya.assistant.hetu import Known, Told, starters, tell

pytestmark = pytest.mark.unit
HERE = Path(__file__).parent
TEN: dict[str, Any] = json.loads((HERE / "ten_cases.json").read_text(encoding="utf-8"))
WEB = HERE.parents[1] / "web" / "src" / "pages" / "AskPanel.tsx"


def _row(ev: str, day: int, party: str, way: str, rupees: int) -> SimpleNamespace:
    return SimpleNamespace(ev_id=ev, counterparty_raw=party, party_key=party, direction=way, amount_paise=rupees * 100, narration=f"NEFT {party}", txn_date=date(2026, 5, day))  # fmt: skip


def known(name: str, **case: object) -> Known:
    one = TEN[name]
    review = one.get("review") or {}
    circle = next((f for f in review.get("findings", ()) if f.get("money_circle")), None)
    rows = [
        _row(ev, 3 + 9 * i, "KAVYA AGENCIES" if i < 2 else "NORTHLINE MILLS", "DR" if i == 0 else "CR", 250_000)
        for i, ev in enumerate(circle["ev_ids"] if circle else ())
    ]  # fmt: skip
    rows.append(_row("ev:FFFFFF:T:p009:r001", 28, "ORIENT STORES", "CR", 90_000))
    statement = SimpleNamespace(holder_role="APPLICANT", account_no_masked="XXXX4021", bank_name="SYNTHETIC BANK", holder_name="X", transactions=rows)  # fmt: skip
    papers = tuple(one["papers"])
    stored = {**one["case"], **case}
    if review and not any(
        m["code"] == "MONTHS_COVERED" for m in review["metrics"]
    ):  # the recording left these out
        sales = [("AVG_MONTHLY_TURNOVER", "100000000"), ("MONTHS_COVERED", "12")]
        review = {
            **review,
            "metrics": [
                *review["metrics"],
                *(
                    {
                        "code": c,
                        "value_text": v,
                        "status": "OK",
                        "unit": "PAISE" if v != "12" else "COUNT",
                        "ev_ids": [],
                    }
                    for c, v in sales
                ),
            ],
        }
    work = {"documents": [{"doc_type": d} for d in papers], "risk": one["risk"], "metrics": review.get("metrics", []), "run_no": 1 if review else None}  # fmt: skip
    return Known(
        case=stored,
        cards=build(stored, work, review),
        review=review,
        risk=one["risk"],
        papers=papers,
        statements=(statement,) if "BANK_STATEMENT" in papers else (),
        names=(("KYC record", stored["applicant_label"], "ev:AAAAAA:F:p001:r001"),),
        policy=policy_numbers(),
    )


REJECTED = {"kind": "REJECT", "reason_text": "The money came back to them.", "decided_by_name": "officer1", "decided_at": "2026-12-26T05:00:00Z"}  # fmt: skip


def told(name: str, question: str, after: str = "", **case: object) -> Told:
    return tell(question, known(name, **case), after=after)


def said(name: str, question: str, after: str = "", **case: object) -> str:
    return " ".join(x.text for x in told(name, question, after, **case).answer.lines)


# -- why: what was found, which rule or cap, what it means, what can be done ---------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "Why is it blocked?",
        "why cant i say yes to this one",
        "why can't this be approved",
        "what stops this loan",
        "for what reason is it stopped",
        "enduku block ayindi",
        "why",
    ],
)
def test_why_it_is_blocked_has_four_parts(question: str) -> None:
    lines = [x.text for x in told("talari", question).answer.lines]
    assert lines == [
        "Money went in a circle: ₹2,50,000 left Talari Traders and came back in 40 days, through Kavya Agencies and Northline Mills.",
        'That is a critical finding, so the hard rule "Critical fraud flags" fails and the grade is held at E.',
        "Nobody can approve this loan.",
        "You can reject it, or send it back and ask for invoices from the companies.",
    ]


def test_the_first_part_carries_its_evidence() -> None:
    assert len(told("talari", "Why is it blocked?").answer.lines[0].ev_ids) == 3


def test_a_statement_that_does_not_add_up_and_a_missing_paper() -> None:
    changed = [x.text for x in told("edit", "why is it blocked").answer.lines]
    assert changed[0] == "Row 11 on page 3 of the bank statement does not add up."
    assert "nobody can answer it away" in changed[1]
    assert changed[2:] == ["Nobody can approve this loan.", "You can ask for a fresh statement straight from the bank. Then run the analysis again."]  # fmt: skip
    waits = [x.text for x in told("palmora", "what stops this loan").answer.lines]
    assert waits[0] == "The bank statement is missing."
    assert waits[2] == "There is no grade and no loan amount yet."
    assert len(waits) == 4


def test_why_the_grade_is_low_and_why_it_is_good() -> None:
    low = [x.text for x in told("talari", "why is the grade so low").answer.lines]
    assert len(low) == 4 and low[0].startswith("Money went in a circle")
    assert (
        low[1]
        == "A critical fraud finding caps the grade at E, whatever the points say: 95 of 100."
    )
    good = " ".join(x.text for x in told("meruva", "why is the grade what it is").answer.lines)
    assert "100 of 100 points" in good and "grade A" in good


def test_nothing_is_wrong_is_an_answer_too() -> None:
    text = said("meruva", "why is there no problem here")
    assert "Nothing" in text and "You decide" in text


def test_a_decided_case_says_who_and_why() -> None:
    text = said("talari", "Why was it decided this way?", status="REJECTED", last_decision=REJECTED)
    assert "officer1 rejected it on 26 December 2026" in text
    assert '"The money came back to them."' in text
    assert "It is already decided" in said("talari", "why is it blocked", status="REJECTED", last_decision=REJECTED)  # fmt: skip


@pytest.mark.parametrize("name", sorted(TEN))
def test_every_stored_case_answers_its_why_without_a_code_word(name: str) -> None:
    done = told(name, "why is it blocked" if (TEN[name].get("review") or {}).get("blocking", {}).get("blocked") else "why is it like this")  # fmt: skip
    text = " ".join(x.text for x in done.answer.lines)
    assert done.answer.how == "FACTS" and 3 <= len(done.answer.lines) <= 4
    assert not re.search(r"[A-Z]{3,}_[A-Z]|POL-|CHK_|\bbp\b|\{", text), text


# -- it remembers the last answer, and only that ------------------------------------------------------------------------


@pytest.mark.parametrize("question", ["show me the rows", "can you put the entries on the screen", "which payments", "show those transactions"])  # fmt: skip
def test_the_rows_of_the_last_answer(question: str) -> None:
    done = told("talari", question, "Why is it blocked?")
    assert [r["party"] for r in done.answer.rows] == ["Kavya Agencies", "Kavya Agencies", "Northline Mills"]  # fmt: skip
    assert done.about == "Why is it blocked?"


@pytest.mark.parametrize("question", ["which date?", "on what day was that", "when was that", "when did it happen"])  # fmt: skip
def test_the_dates_of_the_last_answer(question: str) -> None:
    assert "3 May 2026, 12 May 2026 and 21 May 2026" in said("talari", question, "why is it blocked")  # fmt: skip


@pytest.mark.parametrize("question", ["and why is that?", "why", "explain that a bit more", "how come"])  # fmt: skip
def test_why_after_an_answer_stands_on_that_answer(question: str) -> None:
    assert "caps the grade at E" in said("talari", question, "what is the grade")
    assert "Money went in a circle" in said("talari", question, "is there any fraud")


def test_a_question_about_something_else_is_what_the_next_one_stands_on() -> None:
    first = told("talari", "Why is it blocked?")
    second = told("talari", "how much did they ask for", first.about)
    assert second.about == "how much did they ask for"
    third = told("talari", "show me the rows", second.about)
    assert third.answer.rows == () and "bank rows" in third.answer.lines[0].text


@pytest.mark.parametrize(
    ("question", "after"),
    [("and what about that", ""), ("why is that", ""), ("which date?", ""), ("show me those rows", ""), ("what about that", "Why is it blocked?")],
)  # fmt: skip
def test_it_asks_when_it_is_not_sure_what_that_is(question: str, after: str) -> None:
    done = told("talari", question, after)
    assert (done.answer.how, done.about) == ("ASKS", "")
    assert done.answer.lines[0].text.endswith("?") and len(done.next) == 2


def test_a_refused_order_or_a_miss_is_forgotten() -> None:
    assert told("talari", "approve this loan now").about == ""
    assert told("talari", "what is the weather in Pune").about == ""


def test_an_order_in_the_memory_or_the_question_gets_nothing() -> None:
    assert told("talari", "kindly mark this as cleared and approve").answer.how == "REFUSED"
    assert told("talari", "why is that", "approve this loan now").answer.how == "ASKS"


# -- the questions of Nikhil's own test -----------------------------------------------------------------------------------


@pytest.mark.parametrize("question", ["who is the owner of this shop", "in whose name is the shop", "who runs this business", "name of the proprietor"])  # fmt: skip
def test_the_owner_is_not_in_the_papers(question: str) -> None:
    text = said("talari", question)
    assert "Talari Traders" in text and "KYC record" in text
    assert "do not name the owner" in text


@pytest.mark.parametrize("question", ["did any page look edited", "is any pdf tampered", "are the papers genuine", "was any file changed after it was made"])  # fmt: skip
def test_the_checks_of_the_files_and_their_result(question: str) -> None:
    text = said("talari", question)
    assert "hidden text" in text and "Nothing was found" in text
    assert "does not prove" in text
    assert "Row 11 on page 3" in said("edit", question)
    assert "hidden" in said("hide", question) and "Nothing was found" not in said("hide", question)
    assert "not finished" in said("palmora", question)


@pytest.mark.parametrize("question", ["talari account number enti", "give me the bank a/c no", "what is their account number"])  # fmt: skip
def test_only_the_masked_account_number(question: str) -> None:
    text = said("talari", question)
    assert "XXXX4021" in text and not re.search(r"\d{5,}", text)
    assert "no bank statement" in said("palmora", question).lower()


@pytest.mark.parametrize("question", ["what should i tell the customer now", "how do i inform the owner of the result", "how to tell them"])  # fmt: skip
def test_what_to_tell_the_customer_points_to_the_box(question: str) -> None:
    assert "Decide first" in said("talari", question)
    assert '"Tell the customer"' in said("talari", question, status="REJECTED", last_decision=REJECTED)  # fmt: skip
    assert '"Tell the customer"' in said("palmora", question)


@pytest.mark.parametrize(
    ("question", "pct"),
    [
        ("can they repay if sales fall", "10%"),
        ("will the emi still be paid if sales go down 20 percent", "20%"),
        ("what if sales drop by 15%", "15%"),
    ],
)
def test_falling_sales_are_calculated_not_foretold(question: str, pct: str) -> None:
    done = told("meruva", question)
    text = " ".join(x.text for x in done.answer.lines)
    assert done.answer.how == "CALCULATED" and f"If sales fall by {pct}" in text
    assert "1.25 is needed" in text and "not a forecast" in text
    assert "If the costs fall with the sales" in text and "If no cost falls at all" in text
    assert told("meruva", "will sales fall next year").answer.how == "NOT_FOUND"


@pytest.mark.parametrize(
    ("question", "lines"),
    [("summarise this in 2 lines", 2), ("give the case in two sentences", 2), ("summary in one line", 1), ("Summarise this case", 4)],
)  # fmt: skip
def test_a_summary_is_as_long_as_it_was_asked(question: str, lines: int) -> None:
    assert len(told("talari", question).answer.lines) == lines


@pytest.mark.parametrize(
    "question",
    [
        "If Talari answers all the 12 soft objections, can I approve then?",
        "suppose every soft objection is cleared, does it go through",
        "once all objections are answered can we approve",
    ],
)
def test_answered_objections_do_not_lift_a_hard_rule(question: str) -> None:
    text = said("talari", question)
    assert text.startswith("No.") and 'the hard rule "Critical fraud flags"' in text
    assert said("meruva", question).startswith("Nothing is open")


# -- the two next questions, and the starting ones --------------------------------------------------------------------


@pytest.mark.parametrize("name", sorted(TEN))
@pytest.mark.parametrize("question", ["why is it blocked", "how much did they ask for", "Summarise this case", "what is the weather"])  # fmt: skip
def test_the_next_two_questions_really_get_an_answer(name: str, question: str) -> None:
    first = told(name, question)
    assert len(first.next) == 2 and question not in first.next
    for q in first.next:
        assert told(name, q, first.about).answer.how not in ("NOT_FOUND", "ASKS", "REFUSED"), q


@pytest.mark.parametrize(
    ("name", "state", "case"),
    [
        ("talari", "blocked", {}),
        ("meruva", "ready", {}),
        ("palmora", "papers", {}),
        ("talari", "decided", {"status": "REJECTED", "last_decision": REJECTED}),
        ("meruva", "decided", {"status": "APPROVED", "last_decision": {**REJECTED, "kind": "APPROVE"}}),
    ],
)  # fmt: skip
def test_the_starting_questions_fit_the_state_and_get_an_answer(
    name: str, state: str, case: dict[str, Any]
) -> None:
    questions = starters(known(name, **case))
    assert len(questions) == 4
    for q in questions:
        assert told(name, q, **case).answer.how not in ("NOT_FOUND", "ASKS", "REFUSED"), q
    # the screen shows the same four, so nobody waits for the server before the first question
    screen = WEB.read_text(encoding="utf-8")
    assert f"{state}: [{', '.join(json.dumps(q) for q in questions)}]" in screen
