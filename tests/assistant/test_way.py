"""What would make this a yes? Ten recorded cases: the seven choices of the "Try to fool us" page and the three demo
businesses, each once analysed from its PDF files by the real worker (`ten_cases.json`, synthetic)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from saakshya.api.insight_view import policy_numbers
from saakshya.assistant.brief import build_brief
from saakshya.assistant.cards import MANDATORY
from saakshya.assistant.letters import draft
from saakshya.assistant.way import FINDINGS, GENERAL, OBJECTIONS, RULES, Way, way_to_yes
from saakshya.contracts.codes import OBJECTION_CODES, RULE_CODES
from saakshya.orchestrator.scorecard_wiring import load_scorecard

pytestmark = pytest.mark.unit
TEN: dict[str, Any] = json.loads(
    (Path(__file__).parent / "ten_cases.json").read_text(encoding="utf-8")
)
CARD = load_scorecard().loaded


def _way(case: dict[str, Any]) -> Way:
    return way_to_yes(
        case["case"], case["papers"], case.get("review"), case["risk"], CARD, policy_numbers()
    )


def _kinds(name: str) -> list[str]:
    return [s.kind for s in _way(TEN[name]).steps]


def test_an_honest_business_has_nothing_in_the_way() -> None:
    for name in ("none", "meruva"):
        way = _way(TEN[name])
        assert (way.verdict, way.steps) == ("CLEAR", ())
        assert way.headline == "Nothing stands in the way. You decide."
        assert way.then == "The grade is A and the full ₹20,00,000 fits."
        assert way.moved == ("Nothing was taken off: 100 of 100 points.",)


def test_a_changed_number_is_settled_with_a_fresh_statement() -> None:
    way = _way(TEN["edit"])
    (step,) = way.steps
    assert (way.verdict, step.kind, step.who) == ("PAPERS", "PAPER", "customer")
    assert step.text == "Row 11 on page 3 of the bank statement does not add up."
    assert step.todo == (
        "Ask for a fresh statement straight from the bank. Then run the analysis again."
    )
    assert way.then == (
        "Then, if the new papers show the same figures: the grade is A and the full ₹20,00,000 fits."
    )


def test_money_in_a_circle_is_not_settled_with_a_paper() -> None:
    way = _way(TEN["talari"])
    assert way.verdict == "STUCK" and way.then is None
    assert way.headline == "This cannot be settled with a paper alone."
    assert (way.steps[0].kind, way.steps[0].text) == ("STUCK", "The money went in a circle.")
    assert way.steps[0].todo == (
        "Reject the case, or send it back and ask for invoices from the companies."
    )
    texts = [s.text for s in way.steps]
    assert len(texts) == len(set(texts)) == 5  # ten notes about missing months are one line
    assert "Cover after the loan: 1.31. The limit is 1.25 or more, so it only just passes." in texts


def test_two_caps_at_the_same_time_show_the_next_one_first() -> None:
    first, second, both, *points = _way(TEN["talari"]).moved
    assert first == (
        "A critical fraud finding caps the grade at E. Without it: D, because a serious fraud finding still holds it."
    )
    assert second.startswith("A serious fraud finding caps the grade at D. Without it: still E")
    assert both == "Without both: A, 95 of 100 points."
    assert points == [
        "Average bank balance (₹13,99,016.46): 7 of 10 points.",
        "Bank against GST (1.22): 3 of 5 points.",
    ]
    (alone,) = _way(TEN["circle"]).moved
    assert alone == (
        "A critical fraud finding caps the grade at E. Without it: A, 100 of 100 points."
    )


def test_a_swapped_paper_lifts_the_grade_again() -> None:
    way = _way(TEN["swap"])
    assert way.verdict == "PAPERS" and [s.kind for s in way.steps] == ["PAPER", "ANSWER"]
    assert way.then is not None and "the grade is A and the full ₹20,00,000 fits" in way.then


def test_answers_come_after_what_blocks_and_a_missing_paper_is_asked_for() -> None:
    assert _kinds("circle") == ["STUCK", "ANSWER"]
    assert _way(TEN["hide"]).verdict == "ANSWERS"
    for name in ("bounce", "sales"):
        way = _way(TEN[name])
        assert way.verdict == "ANSWERS" and way.then is not None and "grade is D" in way.then
    way = _way(TEN["palmora"])
    (step,) = way.steps
    assert step.text == "The bank statement is missing."
    assert way.then == "Then the analysis can start." and way.moved == ()


def test_a_missing_fact_is_not_called_a_bad_one() -> None:
    case = copy.deepcopy(TEN["meruva"])
    factor = next(f for f in case["risk"]["factors"] if f["factor_code"] == "ABB_F")
    factor.update(status="MISSING", points=0, observed_text=None)
    case["risk"]["score_points"] = 90
    (line,) = _way(case).moved
    assert line == (
        "Average bank balance: not known, so it brings no points (up to 10). That does not mean it is bad."
    )


def test_a_loan_the_cash_does_not_carry_asks_for_a_smaller_one() -> None:
    case = copy.deepcopy(TEN["meruva"])
    rule = next(r for r in case["review"]["policy_results"] if r["rule_id"] == "POL-DSCR-001")
    rule.update(outcome="FAIL", observed_text="1.10")
    way = _way(case)
    assert way.steps[0].kind == "LOAN"
    assert way.steps[0].text == "The cash covers the debts only 1.10 times. 1.25 or more is needed."


def test_a_stopped_analysis_is_started_again_and_a_running_one_waits() -> None:
    stopped = {**TEN["palmora"], "case": {**TEN["palmora"]["case"], "status": "AGENT_FAILED"}}
    (step,) = _way(stopped).steps
    assert (step.text, step.who) == ("The analysis stopped before it was finished.", "you")
    running = {**TEN["palmora"], "case": {**TEN["palmora"]["case"], "status": "RUNNING"}}
    assert (_way(running).verdict, _way(running).steps) == ("WAIT", ())


def test_every_rule_and_objection_has_a_sentence_of_its_own() -> None:
    """A new rule or check without one shows up here."""
    assert set(RULES) == RULE_CODES
    assert set(OBJECTIONS) == OBJECTION_CODES
    assert {"CIRCULAR_TRADING", "KYC_IDENTITY_MISMATCH", "UDYAM_INVALID"} <= set(FINDINGS)


def test_an_unknown_rule_gets_the_general_sentence() -> None:
    case = copy.deepcopy(TEN["meruva"])
    case["review"]["policy_results"].append(
        {"rule_id": "POL-NEW-001", "rule_kind": "HARD", "outcome": "FAIL", "observed_text": "1", "threshold_text": "2",
         "ev_ids": []}
    )  # fmt: skip
    way = _way(case)
    assert way.verdict == "STUCK" and way.steps[0].text == GENERAL.format("POL-NEW-001")


@pytest.mark.parametrize("name", sorted(TEN))
def test_nothing_of_it_is_in_the_letter_to_the_customer(name: str) -> None:
    case = TEN[name]
    work = {"documents": [{"doc_type": d} for d in case["papers"]]}
    papers = build_brief(case["case"], work, case.get("review") or {}).papers
    letter = draft("SENT_BACK", "en", "Talari", papers=papers)[1]
    way = _way(case)
    for text in (way.headline, way.then or "", *way.moved, *(s.text for s in way.steps)):
        assert not text or text not in letter


def test_a_paper_that_was_sent_but_not_read_is_asked_for_again() -> None:
    """An unread bank statement is not a paper that is here: starting again would only fail the same way."""
    waiting = {
        **TEN["palmora"],
        "case": {**TEN["palmora"]["case"], "status": "NEEDS_DOCS"},
        "review": None,
    }
    papers = list(MANDATORY)
    way = way_to_yes(
        waiting["case"],
        papers,
        None,
        waiting["risk"],
        CARD,
        policy_numbers(),
        unread={"BANK_STATEMENT"},
    )
    (step,) = way.steps
    assert (step.kind, step.text, step.todo, step.who) == (
        "PAPER",
        "The bank statement was sent but could not be read.",
        "Ask for a copy that can be read, the PDF from the bank, and upload it.",
        "customer",
    )
    everything = way_to_yes(waiting["case"], papers, None, waiting["risk"], CARD, policy_numbers())
    assert [s.text for s in everything.steps] == ["All papers are here."]
