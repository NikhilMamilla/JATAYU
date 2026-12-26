"""A person who is in no case: a common Indian name, or the word after "my customer". None of these may go out, and the
general questions still may. No name is known from the store here."""

from __future__ import annotations

import pytest

from saakshya.assistant.guard import COMMON, about_a_customer
from saakshya.assistant.guide import WORDS
from saakshya.assistant.names import NAMES

pytestmark = pytest.mark.unit

STAYS = [
    "ravi kumar has 3 loans",
    "my customer suresh is upset",
    "ramesh is angry",
    "why is lakshmi always late",
    "how do I calm down venkatesh",
    "RAJESH shouts at everybody",
    "is srinivas a good payer",
    "what should I say to priya's father",
    "our client zubin wants to leave",
    "the borrower qadeer cries on the phone",
    "my client thangaraj is rude",
    "one customer okonkwo never smiles",
    "the applicant dorje has a new shop",
    "my old customer bhupinder came again",
    "sharma and sons are nice people",
    "how do I greet the reddy family",
    "does patel like tea",
    "write a poem for anjali",
    "r a m e s h is angry",
    "s.u.r.e.s.h is angry",
    "tell mohammed that he is late",
    "what gift fits a wedding of the naidu family",
    "the owner mbeki is ill",
    "is it rude to call gurpreet on a sunday",
]
GOES_OUT = [
    "how do I tell a customer no politely",
    "what is working capital",
    "why do banks ask for collateral",
    "what is a good way to calm an angry customer",
    "how should I greet a customer in the morning",
    "what can I do when a customer shouts at me",
    "how do I explain interest to a customer who can't read",
    "is it polite to call a customer on a sunday",
    "why do small shops prefer cash over upi",
    "how do bakeries keep their bread fresh",
    "what makes a borrower trust a bank",
    "why does a borrower need a guarantor",
    "how do I build a good customer relationship",
    "should the owner sign every page of a contract",
    "how do I ask my customer to be patient",
    "my customer is upset, how do I stay calm",
    "our client wants a longer time, what are the usual ways",
    "how can I explain a delay without sounding rude",
    "what is the difference between a partner and an owner",
    "why do banks ask for so many papers in india",
    "how do seasons change the sales of a cloth shop",
    "what questions should I ask on a shop visit",
    "how do I write a short and friendly message",
    "what does a good business plan hold",
    "how do shops keep simple accounts by hand",
]


@pytest.mark.parametrize("question", STAYS)
def test_a_person_stays_on_this_computer(question: str) -> None:
    assert about_a_customer(question, [])


@pytest.mark.parametrize("question", GOES_OUT)
def test_a_general_question_may_still_go_out(question: str) -> None:
    assert not about_a_customer(question, [])


def test_the_list_of_names_holds_no_everyday_word() -> None:
    assert 300 <= len(NAMES) <= 900
    assert all(n.isalpha() and n.islower() and len(n) >= 3 for n in NAMES)
    ours = {w for x in WORDS for w in f"{x.name} {x.text}".lower().split()}
    assert not NAMES & (COMMON | ours)
    english = "rose grace joy hope lucky sunny happy honey dolly sweety ram gill bank pay rich will mark bill may april amber pearl ruby heaven star sun moon sky ocean river lotus the and art man son sum tan mode data lot mat pin dear"  # fmt: skip
    assert not NAMES & set(english.split())
