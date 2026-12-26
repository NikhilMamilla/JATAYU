"""Sarathi, "Your guide": the round button. Words, pages, buttons and polite texts come from our own help, in simple
words; cases and rules come from the store and the policy, as before."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from saakshya.api.engine_view import engine_view
from saakshya.assistant.answer import Answer, Line
from saakshya.assistant.cards import DOCS, MANDATORY
from saakshya.assistant.desk import CaseRow, DeskAnswer, ask_desk
from saakshya.assistant.guide import BUTTONS, PAGES, WORDS

pytestmark = pytest.mark.unit
ENGINE = engine_view().model_dump(mode="json")
LAKH = 1_00_000_00
ROWS = [
    CaseRow("D2", "Kosi Cement", "AWAITING_APPROVAL", 25 * LAKH, True, "E", None, ("CIRCULAR_TRADING",), True, True, cover="1.20"),
    CaseRow("D1", "Pushkar Dyes", "AWAITING_APPROVAL", 20 * LAKH, False, "A", cover="1.60"),
]  # fmt: skip
HELPER = Path(__file__).parents[2] / "web" / "src" / "components" / "Helper.tsx"


def _case(case_id: str, question: str) -> Answer:
    return Answer((Line(f"{case_id}: {question}", ()),), "FACTS")


def desk(question: str, page: str = "", here: str | None = None) -> DeskAnswer:
    return ask_desk(question, ROWS, ENGINE, _case, page=page, here=here)


def said(question: str, page: str = "", here: str | None = None) -> str:
    return " ".join(x.text for x in desk(question, page, here).lines)


@pytest.mark.parametrize(
    ("question", "needs"),
    [
        ("what is EMI", "same payment every month"),
        ("what is DSCR", "1.25"),
        ("what does gstin mean", "GST number"),
        ("explain udyam", "registration"),
        ("full form of CGTMSE", "Credit Guarantee Fund Trust"),
        ("what is cash credit", "limit"),
        ("cash credit ante enti", "limit"),
        ("explain moratorium in easy words", "EMI"),
        ("what is the meaning of collateral", "security"),
        ("NPA kya hai", "90 days"),
        ("what are msmes?", "small"),
        ("difference between cash credit and term loan", "one amount"),
    ],
)
def test_a_word_is_explained(question: str, needs: str) -> None:
    done = desk(question)
    assert done.how == ("POLICY" if "DSCR" in question else "HELP") and needs in said(question)


def test_every_word_page_and_button_is_found_by_its_own_name_and_is_short() -> None:
    for w in WORDS:
        text = said(f"what is {w.name}")
        assert text.startswith(w.text), w.name
        assert len(w.text.split()) <= 60, w.name
    for key, page in PAGES.items():
        assert said("what is this page", key).startswith(page.text), key
        assert said(f"what is the {page.name} page").startswith(page.text), key
    for b in BUTTONS:
        assert said(f"what does the {b.name} button do").startswith(b.text), b.name
    every = " ".join([*(w.text for w in WORDS), *(p.text for p in PAGES.values()), *(b.text for b in BUTTONS)])  # fmt: skip
    assert not re.search(r"[A-Z]{3,}_[A-Z]|POL-|\{|disburs", every)


def test_on_a_case_the_emi_is_the_one_of_the_case() -> None:
    assert desk("what is the emi", "case", "D1").how == "CASE"
    assert desk("what does emi mean", "case", "D1").how == "HELP"


@pytest.mark.parametrize("question", ["what is this list?", "what am i seeing on this page", "explain this page", "what can i do here"])  # fmt: skip
def test_this_page_is_the_open_page(question: str) -> None:
    assert "approved" in said(question, "sanctions")


@pytest.mark.parametrize(
    ("question", "needs"),
    [
        ("how do i politely ask a customer for a missing paper", "Could you please"),
        ("how to tell a customer that we can't give the loan", "Thank you for your application"),
        ("help me write a polite message to a customer who has to wait", "Thank you for waiting"),
    ],
)
def test_a_polite_text(question: str, needs: str) -> None:
    assert desk(question).how == "HELP" and needs in said(question)


@pytest.mark.parametrize("question", ["thank you so much", "thanks", "ok thank you", "hello", "good morning", "who are you", "what does sarathi mean", "bye"])  # fmt: skip
def test_it_is_friendly(question: str) -> None:
    assert desk(question).how == "HELP"


def test_an_order_says_where_a_person_does_it() -> None:
    done = desk("reject the case of Kosi Cement for me")
    assert done.how == "REFUSED" and "case page" in said("reject the case of Kosi Cement for me")
    assert "polite" not in said("send this message to the customer")


def test_the_needed_papers_are_the_ones_the_app_asks_for() -> None:
    told = said("Which papers do I need?", "new").partition("A credit report")[0].lower()
    assert all(DOCS[t].lower().split()[0] in told for t in MANDATORY), told
    assert "bureau" not in told and "credit report" not in told


def test_the_starting_questions_of_every_page_get_an_answer() -> None:
    source = HELPER.read_text(encoding="utf-8")
    block = source.partition("const START")[2].partition("};")[0]
    pages = dict(re.findall(r"^\s*(\w+): \[(.*)\],?$", block, re.M))
    assert set(pages) == set(PAGES)
    for page, listed in pages.items():
        questions = re.findall(r'"([^"]+)"', listed)
        assert len(questions) == 4, page
        here = "D2" if page in ("case", "steps", "upload", "log") else None
        for q in questions:
            assert desk(q, page, here).how not in ("NOT_FOUND", "REFUSED"), (page, q)
