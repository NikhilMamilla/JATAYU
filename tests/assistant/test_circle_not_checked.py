"""Without the statements of the other companies nobody looked for a money circle, so the assistant may not say that
none was found. The same when the search stopped at its limit."""

from __future__ import annotations

import pytest
from synthetic.scenarios import build_scenario_b

from saakshya.agents.fraud import agent
from saakshya.assistant import subjects

pytestmark = pytest.mark.unit
QUESTION = "is {} a related company of the applicant"


def _said(company: str, *codes: str) -> str:
    bundle, _ = build_scenario_b(1, include_related_statements=False)
    findings = [{"code": c, "money_circle": None, "ev_ids": []} for c in codes]
    lines = subjects.related(QUESTION.format(company), "Talari", findings, bundle.bank_statements)
    assert lines is not None
    return " ".join(text for text, _ in lines)


def _a_company_it_paid() -> str:
    bundle, _ = build_scenario_b(1, include_related_statements=False)
    rows = [t for s in bundle.bank_statements for t in s.transactions]
    return next(t.counterparty_raw for t in rows if t.counterparty_raw and t.direction == "DR")


def test_the_fraud_agent_writes_the_code_that_the_assistant_reads() -> None:
    bundle, _ = build_scenario_b(1, include_related_statements=False)
    built = agent.plan(agent.CaseInputs(bundle.bank_statements, (), frozenset()), "CASE-1", 1)
    assert "MULTIHOP_NOT_ASSESSABLE" in {f.code for f in built.findings}


@pytest.mark.parametrize("code", ["MULTIHOP_NOT_ASSESSABLE", "CYCLE_SEARCH_TRUNCATED"])
def test_a_circle_that_was_not_checked_is_not_called_not_found(code: str) -> None:
    for company in ("Nobody Known Limited", _a_company_it_paid()):
        text = _said(company, code)
        assert "could not check" in text and "do not say who owns" in text
        assert "No money circle was found" not in text


def test_the_reason_is_the_right_one() -> None:
    assert "one account holder" in _said("Nobody Known Limited", "MULTIHOP_NOT_ASSESSABLE")
    stopped = _said("Nobody Known Limited", "CYCLE_SEARCH_TRUNCATED")
    assert "one account holder" not in stopped and "stopped" in stopped


def test_after_a_full_search_it_still_says_that_none_was_found() -> None:
    assert "No money circle was found in this case." in _said("Nobody Known Limited")
    assert "No money circle was found with this company." in _said(_a_company_it_paid())
