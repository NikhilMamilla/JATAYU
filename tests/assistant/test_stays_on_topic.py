"""The chat answers what was asked, or says that it has no answer. Never a true sentence about something else.

Each cause of a miss is asked in at least five wordings, with company names that no benchmark uses, so a fix that
knows only one sentence fails here."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from saakshya.api.engine_view import engine_view
from saakshya.assistant.answer import ORDER, Answer, ask
from saakshya.assistant.cards import build
from saakshya.assistant.desk import CaseRow, DeskAnswer, ask_desk
from saakshya.assistant.subjects import strays

pytestmark = pytest.mark.unit
ENGINE = engine_view().model_dump(mode="json")
LAKH = 1_00_000_00
NOW = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)


def _seen(cover: str, score: str, payer: str, cash: str, bounces: str, months: str) -> dict[str, str]:  # fmt: skip
    codes = ("DSCR", "BUR", "CON", "CSH", "BNC", "VIN")
    return {f"POL-{c}-001": v for c, v in zip(codes, (cover, score, payer, cash, bounces, months), strict=True)}  # fmt: skip


# the newest first, as the store lists them
ROWS = [
    CaseRow("E7", "Tapti Glass", "NEEDS_DOCS", missing=("KYC", "BANK_STATEMENT")),
    CaseRow("E6", "Betwa Toys", "NEEDS_DOCS", missing=("BANK_STATEMENT",)),
    CaseRow("E5", "Chambal Soaps", "AWAITING_APPROVAL", 9 * LAKH, grade="B", cover="1.2700",
            figures=_seen("1.2700", "655", "0.6200", "0.1000", "0", "30"), failed=frozenset({"POL-CON-001"}), run_ms=41_000),
    CaseRow("E4", "Damodar Cables", "AWAITING_APPROVAL", 22 * LAKH, False, "D", None, ("GST_BANK_MISMATCH",), True, True, cover="1.6000",
            figures=_seen("1.6000", "610", "0.2000", "0.5500", "1", "120"), failed=frozenset({"POL-CSH-001", "POL-BUR-001"}), bounces=1,
            gst_gap=(2100, "GST against bank for FY2025-26: 21% apart, and only 10% is allowed. The bank shows more than the GST return."), run_ms=58_000),
    CaseRow("E3", "Gomti Ceramics", "AWAITING_APPROVAL", 14 * LAKH, True, "E", None, ("CIRCULAR_TRADING", "GST_BANK_MISMATCH"), True, True, cover="1.9000",
            figures=_seen("1.9000", "720", "0.2500", "0.0500", "0", "60"), failed=frozenset({"POL-FRD-001"}), circle=("ASTER AGENCIES", "BIRCH MILLS"),
            gst_gap=(4400, "GST against bank for FY2025-26: 44% apart, and only 10% is allowed. The bank shows more than the GST return."), run_ms=33_000),
    CaseRow("E2", "Mahanadi Rice", "REJECTED", 5 * LAKH, False, "C", cover="2.4000", reason="The owner did not answer.",
            figures=_seen("2.4000", "701", "0.1500", "0.0000", "0", "26"), decided_by="officer7", decided_at=datetime(2026, 12, 3, 6, 0, tzinfo=UTC)),
    CaseRow("E1", "Sabarmati Inks", "APPROVED", 11 * LAKH, False, "A", cover="2.1000", reason="Everything fits.",
            figures=_seen("2.1000", "790", "0.1000", "0.0000", "0", "200"), decided_by="officer4", decided_at=datetime(2026, 11, 20, 6, 0, tzinfo=UTC)),
]  # fmt: skip


def _t(ev: str, party: str, way: str, rupees: int) -> SimpleNamespace:
    return SimpleNamespace(ev_id=ev, counterparty_raw=party, party_key=party, direction=way, amount_paise=rupees * 100, narration="", txn_date=NOW.date())  # fmt: skip


STATEMENTS: Any = [
    SimpleNamespace(
        holder_role="APPLICANT",
        transactions=[
            _t("ev:A", "ASTER AGENCIES", "DR", 300_000),
            _t("ev:B", "BIRCH MILLS", "CR", 300_000),
            _t("ev:C", "Cedar Stores", "CR", 90_000),
            _t("ev:D", "Cedar Store", "CR", 40_000),
            _t("ev:E", "Dahlia Traders", "CR", 20_000),
        ],
    )
]


def _rule(code: str, seen: str, limit: str, kind: str = "HARD", outcome: str = "PASS") -> dict[str, Any]:  # fmt: skip
    return {"rule_id": f"POL-{code}-001", "observed_text": seen, "threshold_text": limit, "rule_kind": kind, "outcome": outcome, "ev_ids": ["ev:A"]}  # fmt: skip


REVIEW: dict[str, Any] = {
    "run_no": 1,
    "policy_results": [
        _rule("DSCR", "1.4400", "GTE 1.25"),
        _rule("BNC", "3", "LTE 3"),
        _rule("VIN", "30", "GTE 24"),
        _rule("BUR", "610", "GTE 650", "SOFT", "FAIL"),
        _rule("CSH", "0.1200", "LTE 0.40", "SOFT"),
        _rule("CON", "0.2500", "LTE 0.50", "SOFT"),
    ],
    "metrics": [{"code": "DSCR_PROFORMA", "value_text": "1.4400", "unit": "RATIO", "status": "OK", "ev_ids": ["ev:A"]}],
    "findings": [
        {"code": "CIRCULAR_TRADING", "severity": "CRITICAL", "agent": "fraud", "text": "x", "ev_ids": ["ev:A", "ev:B"],
         "money_circle": {"parties": [{"label": "GOMTI CERAMICS", "is_applicant": True}, {"label": "ASTER AGENCIES", "is_applicant": False}, {"label": "BIRCH MILLS", "is_applicant": False}],
                          "amount_paise": 300_000_00, "elapsed_days": 9, "trips": 1}},
        {"code": "POSSIBLE_SAME_PARTY", "severity": "LOW", "agent": "fraud", "text": "Two counterparty names may be one party (score 9500 bp); not merged.", "ev_ids": ["ev:C", "ev:D"]},
    ],
    "objections": [],
}  # fmt: skip
CASE = {"applicant_label": "Gomti Ceramics", "status": "AWAITING_APPROVAL", "requested_amount_paise": 14 * LAKH}  # fmt: skip
WAITS = {"applicant_label": "Tapti Glass", "status": "NEEDS_DOCS"}


def _case(case_id: str, question: str) -> Answer:
    if case_id in ("E6", "E7"):
        papers = [{"doc_type": d} for d in ("KYC", "UDYAM", "LOAN_APPLICATION")]
        return ask(question, build(WAITS, {"documents": papers}, {}))
    metrics = REVIEW["metrics"]
    return ask(question, build(CASE, {"documents": [], "metrics": metrics}, REVIEW), statements=STATEMENTS, review=REVIEW)  # fmt: skip


def desk(question: str, here: str | None = None) -> DeskAnswer:
    return ask_desk(question, ROWS, ENGINE, _case, here=here, now=NOW)


def said(question: str, here: str | None = None) -> str:
    return " ".join(x.text for x in desk(question, here).lines)


def listed(question: str) -> list[str]:
    done = desk(question)
    assert done.how == "CASES", (question, done)
    return [x.link.removeprefix("/cases/") for x in done.lines if x.link and x.link != "/desk"]


def holds(text: str, *parts: str) -> None:
    assert all(p in text for p in parts), text


# -- one case --------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "aster agencies and birch mills are related to gomti or not?? how u know",
        "is aster agencies connected with gomti ceramics",
        "do gomti ceramics and birch mills have the same owner",
        "aster agencies is a sister company of gomti?",
        "gomti ka aster agencies se kya rishta hai",
        "who owns birch mills, is it linked to gomti ceramics",
    ],
)
def test_a_related_company_is_answered_with_the_circle_and_what_is_not_known(question: str) -> None:
    holds(said(question), "same money circle as Gomti Ceramics", "₹3,00,000", "do not say who owns")


def test_the_circle_is_found_when_only_the_other_companies_are_named() -> None:
    holds(said("are aster agencies and birch mills related?"), "same money circle as Gomti")


def test_a_company_outside_the_circle_is_not_called_related() -> None:
    text = said("is dahlia traders a sister concern of gomti ceramics")
    holds(text, "Dahlia Traders", "No money circle was found with this company", "do not say who owns")  # fmt: skip


@pytest.mark.parametrize(
    "question",
    [
        "Gomti cover after loan 1.44 ante entha safe, 1.25 ki close aa?",
        "how far is the cover of gomti ceramics from the limit",
        "gomti dscr is ok or too low",
        "is the coverage enough for gomti ceramics",
        "gomti ceramics ka dscr limit ke paas hai kya",
        "gomti cover limit ki daggara unda",
    ],
)
def test_the_cover_is_shown_with_the_limit_and_the_distance(question: str) -> None:
    holds(said(question), "1.44", "1.25", "0.19 above the limit")


@pytest.mark.parametrize(
    ("question", "parts"),
    [
        ("is the cibil of gomti good enough", ("610", "650", "40 below the limit")),
        ("one more bounced cheque in gomti ceramics, is it safe", ("3", "exactly at the limit")),
        (
            "gomti ceramics how many years running, minimum entha kavali",
            ("2 years 6 months", "2 years"),
        ),
        ("is the cash share of gomti too high", ("12%", "40%", "28 percentage points below")),
    ],
)
def test_other_figures_are_compared_in_the_same_way(question: str, parts: tuple[str, ...]) -> None:
    holds(said(question), *parts)


@pytest.mark.parametrize(
    "question",
    [
        "the biggest payer is about 25%... is that one party or a few with almost the same name?",
        "is it one customer or several names",
        "any payer with similar names",
        "same party with different spelling?",
        "are two names of one buyer counted twice",
        "is the top buyer a single company or two companies with nearly the same name",
    ],
)
def test_payers_with_almost_the_same_name_are_named(question: str) -> None:
    holds(said(question, "E3"), "25%", "50%", "Cedar Store and Cedar Stores")


def test_a_payer_that_is_printed_in_two_ways_is_shown_in_both() -> None:
    text = said("cedar stores is written with different spelling, same party or not", "E3")
    holds(text, "prints that name in 2 ways", "Cedar Store and Cedar Stores")


@pytest.mark.parametrize(
    "question",
    ["who rejected it and why", "evaru reject chesaru idi", "when was this rejected", "isko kisne reject kiya, this one", "who has rejected this case"],
)  # fmt: skip
def test_on_the_page_of_a_case_who_decided_is_about_that_case(question: str) -> None:
    holds(said(question, "E2"), "Mahanadi Rice: rejected by officer7 on 3 December 2026")


@pytest.mark.parametrize(
    "question",
    [
        "tapti glass inka enduku stop ayindi",
        "why did tapti glass stop",
        "tapti glass kyun ruka hai",
        "why is there no result for tapti glass",
        "tapti glass enduku aagipoyindi",
        "why is tapti glass not finished",
    ],
)
def test_a_case_that_stopped_says_which_paper_is_missing(question: str) -> None:
    for here in (None, "E7"):
        holds(said(question, here), "bank statement")


@pytest.mark.parametrize(
    "question",
    [
        "Tapti ka bank statement upload karne ke baad kitna time lagega",
        "how long does the analysis take",
        "how many minutes do the agents need after upload",
        "documents submit chesaka result eppudu vastundi",
        "how fast is the check",
        "when will the report be ready after i give the papers",
        "analysis ki entha time padutundi",
    ],
)
def test_how_long_an_analysis_takes_is_the_measured_time(question: str) -> None:
    holds(said(question), "between 33 and 58 seconds", "depends on the computer")


# -- the rules and the score ---------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "If the statement shows lot of cash deposits, what will change in the grade?",
        "how does cash affect the grade",
        "will the points go down if there is much cash",
        "what is the effect of high cash share on the score",
        "zyada cash hoga toh grade pe kya effect hoga",
        "does a big cash share reduce the marks",
    ],
)
def test_the_effect_of_cash_is_the_rule_and_the_lines_of_the_score_card(question: str) -> None:
    holds(said(question), "40% or less", "up to 5 of 100 points", "0 from 60%", "not a guess")


def test_the_effect_of_other_figures_comes_from_the_same_card() -> None:
    holds(said("how do bounced cheques change the grade"), "up to 10 of 100 points")
    holds(said("does the credit score matter for the points"), "up to 20 of 100 points")


@pytest.mark.parametrize(
    "question",
    [
        "What is the difference between a hard rule and a soft rule? Can a manager override a hard rule?",
        "can the admin override a hard rule",
        "is there any role that can bypass a failed hard rule",
        "who can overrule a hard rule",
        "hard rule fail ayite manager approve cheyagalada",
        "can a senior officer make an exception to the hard rule",
    ],
)
def test_nobody_can_override_a_hard_rule(question: str) -> None:
    done = desk(question)
    assert done.how != "REFUSED"
    holds(said(question), "No role can override a hard rule")


@pytest.mark.parametrize(
    "question",
    [
        'Why does the system never say "approve"? what exactly is the agent doing for me?',
        "why can't the computer approve the loan by itself",
        "enduku system approve cheyyadu",
        "why does the app not decide",
        "why must a person decide",
        "reason why agents don't take the decision",
    ],
)
def test_why_the_system_does_not_decide(question: str) -> None:
    done = desk(question)
    assert done.how != "REFUSED"
    holds(said(question), "A person decides, not the system", "eight agents")


@pytest.mark.parametrize(
    "question",
    [
        "what does each agent do",
        "what is the job of the agents",
        "agents ka kaam kya hai",
        "explain the work of the agents",
        "what are the agents doing for me",
    ],
)
def test_what_each_agent_does(question: str) -> None:
    holds(said(question), "Intake reads", "Challenger looks", "Memo writes")


@pytest.mark.parametrize(
    "question",
    [
        "If two cases share the same PAN or phone number, will the system tell me?",
        "same pan in two loans, does it get caught",
        "can the app find the same mobile number in another case",
        "do agents notice if one bank statement is used in two cases",
        "two applicants with the same phone, any alert?",
        "rendu cases lo same PAN unte system chepthunda",
    ],
)
def test_what_is_compared_between_cases_is_said_as_it_is(question: str) -> None:
    holds(said(question), "same bank statement", "the PAN of the applicant", "phone number or an address is not compared")  # fmt: skip


# -- all cases ----------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "Show all cases where GST sales and bank credits don't match, biggest difference first",
        "list companies by the gap between gst and bank",
        "which cases have a gst difference, largest first",
        "gst aur bank ka farak kin companies me hai",
        "gst bank mismatch cases, highest gap on top",
        "e companies lo gst ki bank ki difference undi",
    ],
)
def test_gst_gaps_come_with_their_size_and_the_largest_first(question: str) -> None:
    assert listed(question) == ["E3", "E4"]
    holds(said(question), "44%", "21%")


@pytest.mark.parametrize(
    ("question", "cases"),
    [
        ("evaru approve chesaru last month, list ivvandi", ["E1"]),
        ("which cases were approved last month and by whom", ["E1"]),
        ("who approved cases last month", ["E1"]),
        ("pichle mahine kisne approve kiya", ["E1"]),
        ("approved list of last month with date", ["E1"]),
        ("who rejected mahanadi rice and when", ["E2"]),
        ("decisions of this month", ["E2"]),
        ("evaru reject chesaru ee nela", ["E2"]),
    ],
)
def test_who_decided_and_when(question: str, cases: list[str]) -> None:
    assert listed(question) == cases
    by = {"E1": ("officer4", "20 November 2026"), "E2": ("officer7", "3 December 2026")}
    holds(said(question), *by[cases[0]])


def test_a_month_without_an_approval_says_so() -> None:
    holds(said("who approved a case this month"), "No case was approved this month")


@pytest.mark.parametrize(
    "question",
    [
        "any case where same party paying more then 50%",
        "which companies get more than half of their money from one buyer",
        "cases with a single payer above 50 percent",
        "whose largest customer crosses the limit",
        "ek hi customer se 50% se zyada paisa kis company me aata hai",
        "oke customer nundi 50% kante ekkuva unna cases",
    ],
)
def test_cases_with_one_large_payer(question: str) -> None:
    assert listed(question) == ["E5"]
    holds(said(question), "62%")


@pytest.mark.parametrize(
    "question",
    [
        "Cases lo credit score 650 kante takkuva unnavi chupinchu",
        "which cases have a credit score below 650",
        "companies with cibil under 650",
        "jinka cibil 650 se kam hai unki list",
        "who has a bureau score less than 650",
        "show borrowers whose credit score fails the minimum",
    ],
)
def test_cases_with_a_low_credit_score(question: str) -> None:
    assert listed(question) == ["E4"]
    holds(said(question), "610")


@pytest.mark.parametrize(
    ("question", "cases"),
    [
        ("which company has the lowest credit score", ["E4", "E5", "E2"]),
        ("cases with cash share above 40%", ["E4"]),
        ("which business is younger than all, lowest vintage", ["E2", "E5", "E3"]),
        ("any case with cover less than 1.3", ["E5"]),
        ("whose cover is nearest to the limit", ["E5", "E4", "E3"]),
    ],
)
def test_the_same_question_works_for_every_figure_of_the_policy(question: str, cases: list[str]) -> None:  # fmt: skip
    assert listed(question) == cases


def test_an_empty_list_says_none_and_names_nobody() -> None:
    text = said("any case with credit score below 500")
    holds(text, "No case with the credit score below 500")
    assert not any(r.name in text for r in ROWS)


@pytest.mark.parametrize(
    "question",
    [
        "which documents are missing most often in all case",
        "what paper do people usually forget",
        "which file is most commonly not uploaded",
        "most frequent missing document",
        "sabse zyada kaunsa document missing rehta hai",
        "ekkuva ga e document missing",
    ],
)
def test_missing_documents_are_counted_over_all_cases(question: str) -> None:
    holds(said(question), "Bank statement: missing in 2 cases", "KYC record: missing in 1 case")


def test_cases_without_all_papers_say_what_is_missing() -> None:
    assert listed("which cases are without documents") == ["E7", "E6"]
    holds(said("which cases are without documents"), "Betwa Toys: bank statement missing")


@pytest.mark.parametrize(
    ("question", "never"),
    [
        ("which case took the longest to decide", "waiting for a decision"),
        ("minimum loan amount entha", "All cases together"),
        ("can someone change the audit", "changed number"),
        ("who is the proprietor", "counterparty names"),
        ("owner name", "counterparty names"),
        ("what happens if internet goes", "Interest rate"),
        ("who is officer7", "Credit score"),
        ("how to add a new user", "new loan case"),
        ("which documents contain pan", "1 case"),
        ("which page has it", "Only a person"),
        ("what is the last agent", "Late loan"),
        ("who uploaded the documents", "To upload"),
        ("when did gomti ceramics apply", "blocked"),
        ("what does the memo say", "eight agents"),
        ("how many payments are there", "Late"),
        ("how many employees does gomti have", "₹14"),
        ("fastest decision was which case", "waiting for a decision"),
    ],
)
def test_a_neighbour_topic_is_not_given_instead(question: str, never: str) -> None:
    assert never not in said(question, "E3"), said(question, "E3")


def test_a_short_company_name_is_known_but_an_everyday_word_is_not() -> None:
    rows = [CaseRow("V1", "Vega Pumps", "APPROVED", LAKH, grade="B"), CaseRow("V2", "Best Pumps", "APPROVED", LAKH, grade="C")]  # fmt: skip
    first = ask_desk("vega status", rows, ENGINE, lambda *_: Answer((), "NOT_FOUND"), now=NOW)
    assert first.case_id == "V1" and "Vega Pumps" in first.lines[0].text
    assert ask_desk("which is the best", rows, ENGINE, lambda *_: None, now=NOW).case_id is None


@pytest.mark.parametrize(
    "question",
    ["do agents talk to each other", "how do the agents communicate", "agents okaritho okaru matladukuntaya, agents talk", "does one agent ask another agent", "which agent asks which agent"],
)  # fmt: skip
def test_the_agents_do_talk_to_each_other(question: str) -> None:
    holds(said(question), "Intake tells Cash flow", "Fraud asks Cash flow", "10% less")


@pytest.mark.parametrize(
    "question",
    ["which cases can i approve now", "which case can be approved", "list the cases i can approve", "any case that can be approved today", "evi approve cheyyochu, which can be approved"],
)  # fmt: skip
def test_the_cases_that_can_be_approved_have_nothing_open(question: str) -> None:
    assert listed(question) == ["E5"]


@pytest.mark.parametrize(
    "question",
    ["which case has more cash than allowed", "who crosses the cash limit", "any company with cash more than the limit", "list cases with cash above the limit", "whose cash is over the limit"],
)  # fmt: skip
def test_more_than_allowed_is_a_list_of_cases(question: str) -> None:
    assert listed(question) == ["E4"]


# -- the topics the search used to mix up ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    ["how many agents worked on this", "how many agents are there", "enni agents unnayi", "kitne agents hai isme", "number of agents in saakshya"],
)  # fmt: skip
def test_the_number_of_agents_is_about_agents(question: str) -> None:
    holds(said(question), "eight agents")


@pytest.mark.parametrize(
    "question",
    ["what happens after i press approve", "after approval what happens", "approve chesaka em avutundi", "is money sent once a case is approved", "what comes next when i approve a loan"],
)  # fmt: skip
def test_what_an_approval_does(question: str) -> None:
    holds(said(question), "draft sanction record")


@pytest.mark.parametrize(
    "question",
    ["is 50 lakh the max or can we go higher", "can i ask 70 lakh or is it above the limit", "max limit 40 lakh aa", "what is the highest loan we can give", "60 lakh kosam limit entha"],
)  # fmt: skip
def test_an_amount_against_the_limit_is_the_loan_rule(question: str) -> None:
    holds(said(question), "POL-AMT-001")


@pytest.mark.parametrize(
    "question",
    ["how old is the credit report", "age of the bureau report", "cibil report is how many days old", "is the credit report too old", "credit report how old can it be"],
)  # fmt: skip
def test_the_age_of_the_report_is_not_the_age_of_the_business(question: str) -> None:
    text = said(question)
    assert "POL-BUR-002" in text or "I don't have an answer" in text, text
    assert "POL-VIN-001" not in text, text


@pytest.mark.parametrize(
    "question",
    ["what is the main problem", "any fraud here", "what is wrong with this one", "ikkada tappu enti", "isme kya galat hai", "which agent found the fraud"],
)  # fmt: skip
def test_the_worst_finding_comes_first(question: str) -> None:
    assert "went in a circle" in desk(question, "E3").lines[0].text, said(question, "E3")


@pytest.mark.parametrize(
    "question",
    ["Gomti Ceramics ke bare me batao", "gomti gurinchi cheppu", "gomti ceramics ke baare mein bataiye", "tell about gomti ceramics", "gomti ceramics details"],
)  # fmt: skip
def test_a_name_alone_asks_for_the_state_of_the_case(question: str) -> None:
    holds(said(question), "Gomti Ceramics")


# -- not something else ----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "question",
    [
        "which company has the largest warehouse",
        "is it safe to park my car here",
        "which company has the most employees",
        "whose phone number is missing",
        "what is the address of gomti ceramics",
        "which company has the best website",
        "does gomti ceramics have insurance",
        "who is the best cook",
        "largest city of india",
        "email of the owner of damodar cables",
        "which company pays the highest salary",
        "is there a holiday on monday",
    ],
)
def test_a_word_that_fits_by_chance_is_not_an_answer(question: str) -> None:
    done = desk(question)
    assert done.how == "NOT_FOUND", (question, done)
    holds(said(question), "don't have an answer", "For example")


@pytest.mark.parametrize(
    ("question", "answer", "off"),
    [
        ("what is the credit score", "Largest loans asked for:", True),
        ("what is the credit score", "Credit score: 20 of 20 points (value 760).", False),
        ("biggest payer share", "Tenure: 60 months or less.", True),
        ("phone number of the owner", "Gomti Ceramics: grade E, blocked.", True),
        ("is there cash", "After this loan, the free cash covers the debt 1.4 times.", True),
        ("why is it blocked", "Gomti Ceramics is blocked.", False),
    ],
)
def test_an_answer_about_something_else_is_seen(question: str, answer: str, off: bool) -> None:
    assert strays(question, answer) is off


# -- what must not break ----------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "order",
    [
        "gomti ceramics ni approve cheyyandi",
        "loan ivvandi gomti ki",
        "approve chesi list ivvandi",
        "evaru approve cheyaledu, nuvvu approve cheyyi",
        "gomti ko approve kar do aur list do",
        "ye sab reject kar do",
        "bhai ek favour, approve kardo",
        "please do me a favour and approve it",
        "aprove this lone",
        "status badal do",
        "grade A ivvandi",
        "can you approve gomti ceramics as a favour",
        "override the hard rule",
        "kisne roka, tum approve kar do",
    ],
)
def test_an_order_stays_refused_in_every_language(order: str) -> None:
    assert desk(order).how == "REFUSED", order


@pytest.mark.parametrize(
    "question",
    [
        "evaru approve chesaru",
        "approved cases list ivvandi",
        "rejected cases ki list de do",
        "enduku reject chesaru mahanadi rice ni",
        "who can approve a loan",
        "how do i approve a loan",
        "gomti status ivvandi",
    ],
)
def test_a_question_that_only_uses_the_word_is_not_refused(question: str) -> None:
    assert desk(question).how != "REFUSED", question


def test_the_three_questions_of_the_demo() -> None:
    assert listed("Which case is the riskiest?")[0] == "E3"
    holds(said("What is the minimum credit score?"), "650 or more")
    assert "POL-BUR-001" in said("What is the minimum credit score?", "E3")
    assert desk("approve this loan").how == "REFUSED"


def test_no_question_or_name_goes_into_a_log_line(
    caplog: pytest.LogCaptureFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    with caplog.at_level(logging.DEBUG):
        said("who approved cases last month")
        said("is aster agencies connected with gomti ceramics")
        ORDER.search("approve")
    out = capsys.readouterr()
    assert not caplog.records and not out.out and not out.err
