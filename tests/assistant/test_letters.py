"""A message to a customer never warns a cheat, in no language, for no decision and no finding or rule."""

from __future__ import annotations

import re
from typing import Any

import pytest

from saakshya.assistant.brief import build_brief
from saakshya.assistant.letters import BY_FINDING, BY_RULE, LANGS, WARN, draft, main_reason
from saakshya.contracts.codes import FINDING_CODES
from saakshya.orchestrator.policy_wiring import load_active_bundle

pytestmark = pytest.mark.unit
KINDS = ("APPROVED", "SENT_BACK", "REJECTED")
FINDINGS = sorted(FINDING_CODES)
RULES = [r.rule_id for r in load_active_bundle().rules]
LOAN = {"amount_paise": 20_00_000_00, "tenure_months": 36, "rate_bps": 1100, "emi_paise": 65_477_44}
CIRCLE = {"amount_paise": 300_000_00, "elapsed_days": 22, "parties": [{"label": "TALARI", "is_applicant": True}, {"label": "KAVYA AGENCIES", "is_applicant": False}]}  # fmt: skip


def _finding(code: str, severity: str = "CRITICAL") -> dict[str, Any]:
    circle = CIRCLE if code == "CIRCULAR_TRADING" else None
    return {"code": code, "severity": severity, "agent": "fraud", "text": "Something.", "ev_ids": [], "money_circle": circle}  # fmt: skip


def _review(findings: list[str] = [], rules: list[str] = []) -> dict[str, Any]:  # noqa: B006
    return {
        "findings": [_finding(c) for c in findings],
        "policy_results": [{"rule_id": r, "rule_kind": "HARD", "outcome": "FAIL", "ev_ids": []} for r in rules],
        "objections": [],
    }  # fmt: skip


def _warns(text: str) -> list[str]:
    codes = re.findall(r"POL-|CHK_|\bev:|\b[A-Z]+_[A-Z]+\b", text)
    names = [n for n in ("kavya", "agencies") if n in text.casefold()]
    return [w for w in WARN if w.casefold() in text.casefold()] + codes + names


@pytest.mark.parametrize("lang", list(LANGS))
@pytest.mark.parametrize("kind", KINDS)
def test_no_draft_warns_a_cheat(lang: Any, kind: Any) -> None:
    reviews = [_review([c]) for c in FINDINGS] + [_review(rules=[r]) for r in RULES]
    reviews.append(_review(FINDINGS, RULES))
    assert len(FINDINGS) > 10 and len(RULES) == 15
    for review in reviews:
        papers = build_brief({}, {"documents": []}, review).papers
        subject, text = draft(kind, lang, "Meruva Textiles", papers=papers, reason=main_reason(review), loan=LOAN)  # fmt: skip
        assert "Meruva Textiles" in text and "{" not in subject + text
        assert not (found := _warns(subject + "\n" + text)), found


@pytest.mark.parametrize("lang", list(LANGS))
def test_every_language_has_every_sentence(lang: Any) -> None:
    from saakshya.assistant.letters import en

    words = LANGS[lang]
    assert words.REASONS.keys() == en.REASONS.keys() and words.PAPERS.keys() == en.PAPERS.keys()
    assert {*BY_FINDING.values(), *BY_RULE.values()} <= en.REASONS.keys()
    if lang != "en":
        script = {"te": r"[\u0c00-\u0c7f]", "hi": r"[\u0900-\u097f]"}[lang]
        for text in (
            words.SUBJECT,
            *words.PAPERS.values(),
            *(r[0] for r in words.REASONS.values()),
        ):
            assert re.search(script, text), text


@pytest.mark.parametrize("lang", list(LANGS))
def test_the_numbers_of_an_approval_are_the_same_in_each_language(lang: Any) -> None:
    text = draft("APPROVED", lang, "Meruva Textiles", loan=LOAN)[1]
    assert all(n in text for n in ("20,00,000", "36", "11%", "65,477.44")), text
    half = draft("APPROVED", lang, "M", loan={**LOAN, "rate_bps": 1125})[1]
    assert "11.25%" in half


def test_the_english_approval_says_that_nothing_was_paid() -> None:
    text = draft("APPROVED", "en", "Meruva Textiles", loan=LOAN)[1]
    assert "draft approval: the papers still have to be signed, and no money has been paid" in text


@pytest.mark.parametrize(
    ("review", "reason"),
    [
        (_review(["BALANCE_BREAK"]), "STATEMENT"),
        ({**_review(["CIRCULAR_TRADING"]), "objections": [{"code": "CHK_CONTRADICTION", "blocker_class": "HARD"}]}, "STATEMENT"),
        (_review(["CIRCULAR_TRADING"]), "MISMATCH"),
        (_review(["KYC_IDENTITY_MISMATCH"]), "PAPER"),
        (_review(rules=["POL-DSCR-001"]), "INCOME"),
        (_review(rules=["POL-VIN-001"]), "YOUNG"),
        (_review(), "OTHER"),
    ],
)  # fmt: skip
def test_the_main_reason_comes_from_what_blocked_the_case(
    review: dict[str, Any], reason: str
) -> None:
    assert main_reason(review) == reason


def test_a_rule_that_could_not_be_checked_means_missing_papers() -> None:
    review = _review(rules=["POL-DSCR-001"])
    review["policy_results"][0]["outcome"] = "UNKNOWN"
    assert main_reason(review) == "MISSING"
