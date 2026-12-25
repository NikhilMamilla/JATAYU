"""Questions for the owner say why; the letter to the customer never says that a check found something."""

from __future__ import annotations

import re
from typing import Any

from saakshya.assistant.brief import _BY_CODE, _BY_RULE, build_brief

ALL = ["BANK_STATEMENT", "FINANCIAL_STATEMENTS", "KYC", "UDYAM", "LOAN_APPLICATION", "GST_RETURN_3B"]  # fmt: skip
WORK = {"documents": [{"doc_type": t} for t in ALL]}
TIPS = re.compile(r"\b(fraud|circle|circular|suspicious|suspect|cheat|flag|hidden|tamper|came back|went out|edited|fake)", re.I)  # fmt: skip


def _finding(code: str, **more: Any) -> dict[str, Any]:
    return {"code": code, "severity": "HIGH", "agent": "fraud", "text": "Something.", "ev_ids": ["ev:1"], **more}  # fmt: skip


def test_a_circle_asks_about_the_other_companies_by_name() -> None:
    circle = {"amount_paise": 300_000_00, "elapsed_days": 22, "parties": [{"label": "TALARI", "is_applicant": True}, {"label": "KAVYA AGENCIES", "is_applicant": False}, {"label": "PRISM", "is_applicant": False}]}  # fmt: skip
    done = build_brief({"applicant_label": "Talari"}, WORK, {"findings": [_finding("CIRCULAR_TRADING", money_circle=circle)]})  # fmt: skip
    assert "Kavya Agencies and Prism" in done.asks[0].question and "3,00,000" in done.asks[0].why
    assert "Kavya Agencies" in done.letter and "came back" not in done.letter


def test_no_letter_warns_a_cheat() -> None:
    findings = [_finding(code) for code in _BY_CODE]
    rules = [{"rule_id": r, "outcome": "FAIL", "ev_ids": []} for r in _BY_RULE]
    done = build_brief({}, WORK, {"findings": findings, "policy_results": rules})
    found = TIPS.findall(done.letter)
    assert done.letter and not found, found


def test_missing_papers_are_listed_and_a_clean_case_gets_no_letter() -> None:
    assert build_brief({}, {"documents": []}, {}).papers[0] == "your bank statement"
    clean = build_brief({}, WORK, {"proposal": {"amount_paise": 1}, "findings": []})
    assert clean.letter == "" and len(clean.asks) == 2
