"""K1: when returned cheques could not be checked, the officer and the customer are told to get 6 months of
bank statements. It is "could not be checked", never "failed", and never a talk about bounced cheques."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from saakshya.api.insight_view import policy_numbers
from saakshya.assistant.brief import build_brief
from saakshya.assistant.letters import LANGS, WARN, draft, main_reason
from saakshya.assistant.way import Way, way_to_yes
from saakshya.orchestrator.scorecard_wiring import load_scorecard

pytestmark = pytest.mark.unit
TEN: dict[str, Any] = json.loads(
    (Path(__file__).parent / "ten_cases.json").read_text(encoding="utf-8")
)
CARD = load_scorecard().loaded
LOAN = {"amount_paise": 20_00_000_00, "tenure_months": 36, "rate_bps": 1100, "emi_paise": 65_477_44}


def _with_bounces(outcome: str) -> dict[str, Any]:
    case = copy.deepcopy(TEN["meruva"])
    rules = case["review"]["policy_results"]
    (bounce,) = [r for r in rules if r["rule_id"] == "POL-BNC-001"]
    bounce["outcome"] = outcome
    bounce["rule_kind"] = "HARD"
    return case


def _way(case: dict[str, Any]) -> Way:
    return way_to_yes(
        case["case"], case["papers"], case.get("review"), case["risk"], CARD, policy_numbers()
    )


def test_the_officer_is_told_it_could_not_be_checked_and_to_ask_for_six_months() -> None:
    way = _way(_with_bounces("UNKNOWN"))
    (step,) = [s for s in way.steps if s.key == "bounces-unknown"]
    assert "could not be checked" in step.text and "6 full months" in step.text
    assert "failed" not in step.text and "came back unpaid" not in step.text
    assert "bank statements of the last 6 months" in step.todo
    assert step.kind == "PAPER" and step.who == "customer"


def test_a_real_fail_keeps_its_own_words() -> None:
    way = _way(_with_bounces("FAIL"))
    assert not [s for s in way.steps if s.key == "bounces-unknown"]
    assert any(s.key == "bounces" for s in way.steps)


def test_the_brief_asks_for_the_statements_not_for_the_bounced_cheques() -> None:
    case = _with_bounces("UNKNOWN")
    brief = build_brief(case["case"], {"documents": []}, case["review"])
    asks = [a for a in brief.asks if "6 months" in a.question]
    assert len(asks) == 1 and "bounced" not in asks[0].question
    assert "could not be checked" in asks[0].why
    assert "BANK_6_MONTHS" in brief.papers
    assert not [a for a in brief.asks if "bounced" in a.question]


@pytest.mark.parametrize("lang", list(LANGS))
def test_the_letter_asks_for_six_months_of_statements(lang: Any) -> None:
    case = _with_bounces("UNKNOWN")
    review = case["review"]
    assert main_reason(review) == "STATEMENTS"
    papers = build_brief(case["case"], {"documents": []}, review).papers
    _, text = draft(
        "SENT_BACK", lang, "Meruva Textiles", papers=papers, reason="STATEMENTS", loan=LOAN
    )
    assert "6" in text and not [w for w in WARN if w.casefold() in text.casefold()]
    _, rejected = draft(
        "REJECTED", lang, "Meruva Textiles", papers=papers, reason="STATEMENTS", loan=LOAN
    )
    assert "6" in rejected and "{" not in rejected
