"""Sarathi knows its own app: letters, printing, a polite no, where the data goes, no internet, whom to call, who made
it, and the two sums. Every question is asked in four ways. Nothing here needs the internet."""

from __future__ import annotations

import pytest
from tests.assistant.test_sarathi import ENGINE, LAKH, ROWS, _case

from saakshya.assistant.desk import CaseRow, DeskAnswer, DeskLine, ask_desk

pytestmark = pytest.mark.unit
DONE = [CaseRow("D3", "Alpha Tools", "APPROVED", 10 * LAKH, False, "B"), CaseRow("D4", "Beta Mills", "APPROVED", 15 * LAKH, False, "A")]  # fmt: skip
FIRST = DeskLine("Call Kosi Cement first.", "/cases/D2")


def ask(question: str, here: str | None = None) -> DeskAnswer:
    # the register holds what was approved, which can be less than what was asked for
    return ask_desk(question, ROWS + DONE, ENGINE, _case, here=here, approved=(2, 24 * LAKH), first=lambda: FIRST)  # fmt: skip


def said(question: str, here: str | None = None) -> str:
    return " ".join(x.text for x in ask(question, here).lines)


ASKED = {
    "Tell the customer|/cases": ["how do I send a letter to the customer", "how can I mail the customer", "where do I write to the borrower", "how do I email a client the decision"],
    "Print or save as PDF|/cases": ["how do I print the memo", "where is the print button for the memo", "can I save the memo as pdf", "how to get a paper copy of the memo"],
    "English, Telugu and Hindi|/cases": ["how do I reject a loan politely", "how to say no to a loan nicely", "polite way to refuse a loan", "how do I turn down an application kindly"],
    "Your data stays on this computer|": ["is my data sent to some server", "does my data leave this computer", "where does the data go", "is anything uploaded to the cloud", "do you send anything to the internet", "is customer data safe"],
    "work without the internet|": ["what happens if the internet stops", "does this work offline", "what if there is no internet", "will it work without wifi"],
    "Call Kosi Cement first|/cases/D2": ["who should I call first today", "whom should I call first", "which customer do I call first", "who do I phone first today"],
    "Team Abhyudaya|": ["who made this", "who built this app", "who are the developers", "which team created you"],
    "2 loans approved, ₹24,00,000 in all|/sanctions": ["how many loans did we approve", "how many loans have we approved", "how much did we approve in total", "how many loans were sanctioned"],
    "All cases together ask for ₹70,00,000|/desk": ["total amount asked by all", "what is the total amount asked by all", "how much did everybody ask for in all", "sum of all the loans asked"],
}  # fmt: skip


@pytest.mark.parametrize(("needs", "question"), [(k, q) for k, qs in ASKED.items() for q in qs])
def test_sarathi_knows_its_own_app(needs: str, question: str) -> None:
    text, link = needs.split("|")
    for here in (None, "D1"):
        done = ask(question, here)
        assert text in said(question, here), here
        assert (done.lines[0].link or "") == link
        assert len(done.lines[0].text.split()) <= 75


def test_the_answer_about_the_data_hides_nothing() -> None:
    text = said("is my data sent to some server")
    for part in ("e-mail", "officer sends it", "online model", "recognise a customer", "admin can switch", "Speak"):  # fmt: skip
        assert part in text


@pytest.mark.parametrize(
    ("question", "other"),
    [
        (
            "how do I tell a customer politely that we can't give the loan",
            "We can't give this loan now",
        ),
        ("who made this decision", "Team"),
        ("where do I upload documents", "stays on this computer"),
        ("how many loans can we approve now", "₹24,00,000"),
        ("how many approved loans above 12 lakh", "₹24,00,000"),
        ("what is a memo", "Print"),
        ("total amount", "All cases together"),
    ],
)
def test_a_question_that_only_sounds_alike_is_left_alone(question: str, other: str) -> None:
    assert (other in said(question, "D1")) == ("politely" in question)


def test_nothing_approved_yet_and_nobody_to_call() -> None:
    done = ask_desk("how many loans did we approve", ROWS, ENGINE, _case, approved=(0, 0), first=lambda: None)  # fmt: skip
    assert done.lines[0].text == "No loan is approved yet."
    done = ask_desk("who should I call first today", ROWS, ENGINE, _case, first=lambda: None)
    assert done.lines[0].text == "Nobody waits for you. Every finished case has a decision."
