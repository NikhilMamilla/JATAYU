"""A help card or a rule answers only a question that is about the app. A general one gets no answer of ours, so it can
go to the wider model. The two lists of 20 were written before the rule was changed."""

from __future__ import annotations

import pytest

from saakshya.api.engine_view import engine_view
from saakshya.assistant.answer import Answer, Line
from saakshya.assistant.desk import CaseRow, DeskAnswer, ask_desk

pytestmark = pytest.mark.unit
ENGINE = engine_view().model_dump(mode="json")
LAKH = 1_00_000_00
ROWS = [
    CaseRow("H2", "Kaveri Looms", "AWAITING_APPROVAL", 12 * LAKH, grade="B", cover="1.40"),
    CaseRow("H1", "Godavari Tiles", "APPROVED", 20 * LAKH, grade="A", cover="1.60"),
]


def _case(case_id: str, question: str) -> Answer:
    return Answer((Line(f"{case_id}: {question}", ()),), "FACTS")


def desk(question: str) -> DeskAnswer:
    return ask_desk(question, ROWS, ENGINE, _case)


SEEN = [  # wrong cards in the check of 26 December
    "why do banks ask for so many papers",
    "how do I remember the names of my customers better",
    "how do shops choose a good name",
    "how can I read a long document faster",
]
GENERAL = [
    "how do small shops keep their files in order",
    "how do I write a clear report for my manager",
    "why do people open a new business in the festival season",
    "how can a shop owner find more customers",
    "how do I explain a bank statement to an old man",
    "what makes a good team",
    "how do traders agree on a fair price",
    "how do I start a talk with a shy person",
    "why do some businesses fail in the first year",
    "how do farmers store grain after the harvest",
    "how do I keep my desk clean",
    "how can I learn new words every day",
    "why do buyers pay late",
    "how do I make a good first impression",
    "what is a good way to say thank you to a customer",
    "how do I run a short meeting",
    "how do families save money for a wedding",
    "why do people trust a small bank",
    "how do I stay awake after lunch",
    "how do shop owners train a new worker",
]
OURS = [
    ("where do I put the papers of a customer", "Upload documents"),
    ("how do I add a new customer's loan", "New case"),
    ("which papers does this app read", "Seven kinds"),
    ("how do I begin the checks", "Start analysis"),
    ("who is allowed to approve a loan", "Only a person decides"),
    ("can a computer reject a loan here", "Only a person decides"),
    ("does this app pay out money", "No money is ever paid out"),
    ("how can I see the code of an agent", "See what each agent did"),
    ("where can I see who did what", "audit trail"),
    ("how do I test the app with a fake paper", "Try to fool us"),
    ("what are the names of the eight agents", "Intake"),
    ("is the data here real", "made up"),
    ("do you use ai", "fixed checks"),
    ("how do I remove a case I made by mistake", "Delete case"),
    ("how do I change to the dark screen", "dark screen"),
    ("where do I see all rules", "How it works"),
    ("what is the minimum credit score", "650"),
    ("how many cheque bounces are allowed", "3 or less"),
    ("what is the biggest loan we can give", "50,00,000"),
    ("how old must a business be", "24 months"),
    ("which ai model do you use", "fixed checks"),
    ("for how long loan can be given", "60 months"),
    ("bank statement kitne mahine ka chahiye", "12 months"),
    ("age of company needed", "24 months"),
]


@pytest.mark.parametrize("question", [*SEEN, *GENERAL])
def test_a_general_question_gets_no_card_of_ours(question: str) -> None:
    done = desk(question)
    assert done.how == "NOT_FOUND", (done.how, done.lines[0].text)


@pytest.mark.parametrize(("question", "holds"), OURS)
def test_a_question_about_the_app_still_gets_its_answer(question: str, holds: str) -> None:
    done = desk(question)
    text = " ".join(x.text for x in done.lines)
    assert holds.lower() in text.lower(), (done.how, text)


UPLOADS = [
    "where do I upload the GST return",
    "where do I upload the bank statement",
    "where do I upload the KYC record",
    "how can I add a GST return",
    "where can I add a missing document",
    "how do I upload the bank statement of Kaveri Looms",
]


@pytest.mark.parametrize("question", UPLOADS)
@pytest.mark.parametrize("here", [None, "H2"])
def test_how_to_upload_a_paper_is_never_a_list_of_cases(question: str, here: str | None) -> None:
    done = ask_desk(question, ROWS, ENGINE, _case, here=here)
    assert done.how == "HELP" and "Upload documents" in done.lines[0].text, done


@pytest.mark.parametrize(
    "question", ["which company has a GST problem", "who uploaded the GST return"]
)
def test_a_question_about_the_cases_is_still_that(question: str) -> None:
    assert "Upload documents" not in desk(question).lines[0].text
